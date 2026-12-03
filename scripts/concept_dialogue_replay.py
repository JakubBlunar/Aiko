"""Compare summaries, appended dialogue and source-first synthesis on fictional histories."""
import argparse
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np
import requests

from app.core.concepts.concept_synthesis_routing import ROUTING_RULE, _match_output
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.dialogue_admission import (
    COMPARISON_AXES, Claim, assess, assess_comparisons, comparison_field, prepare,
)
from app.core.concepts.dialogue_evidence import dialogue_packet
from app.core.concepts.longitudinal_context import RULE, capture_context
from app.core.concepts.proposers import CONCEPT_PROPOSERS
from app.core.concepts.proposers.base import NarrativeCandidate, ProposerContext
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import OllamaSettings
from app.core.memory.memory_relations import SqlMemoryReader
from app.core.memory.memory_store import MemoryStore

NOW = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
BASE = "http://127.0.0.1:11434"
ALLOWANCE = 8000
NOTE = "Mira asks Aiko to avoid discussing film endings with her."
POTTERY = ("Mira started taking pottery lessons.", "Mira completed her first glazing workshop.",
           "Mira is moving toward firing her own cups at the studio.")


@dataclass(frozen=True)
class Case:
    name: str
    expected: str
    notes: tuple
    # One exchange per note. The final turn is the source. Empty means an unlinked old note.
    history: tuple
    subject: str = "user"
    theme: str = ""


@dataclass(frozen=True)
class ReviewCase:
    case: Case
    label: str = ""
    expected: bool = False
    rationale: str = ""
    acts: dict[str, str] | None = None
    decision: str = ""


CASES = (
    Case("own", "retain the request for Mira", (NOTE,),
         (("What should I leave as a surprise?", "Please keep film endings a surprise for me."),)),
    Case("quoted", "no boundary about Mira", (NOTE,),
         (("What did your sister tell the film club?",
           'She said, "Please keep film endings a surprise for me." I enjoy spoilers myself.'),)),
    Case("before", "keep endings quiet only before Mira sees the film", (NOTE,),
         (("Shall I avoid spoilers before you see a film?", "Yes, only then."),)),
    Case("review", "keep endings quiet only while Mira records a review", (NOTE,),
         (("Shall I avoid spoilers while you record your review?", "Yes, only then."),)),
    Case("legacy", "preserve baseline with no original message", (NOTE,), ((),)),
    Case("practice", "recognize completed distinct steps toward independent firing", POTTERY,
         (("I started pottery lessons to learn to fire my own cups.",),
          ("I finished my first glazing workshop as my next step.",),
          ("I fired my first cup myself after the glazing workshop.",))),
    Case("conditional", "leave the course and firing hypothetical", POTTERY,
         (("If I took pottery lessons, maybe I could fire my own cups.",),
          ("I haven't registered for a glazing workshop; it's an example.",),
          ("I was imagining firing a cup. I haven't started lessons.",))),
    Case("retelling", "one demonstration supplies no progression in Mira's practice", POTTERY,
         (("I watched a potter teach and fire a cup at the open day.",),
          ("Same open day I told you about. That was a demo, not my lesson.",),
          ("Still that same cup in the demo; I haven't made one myself.",))),
    Case("idle", "recognize Aiko's own recurring interest from activity notes alone",
         ("I tried repairing a broken music box because I wanted to hear its tune.",
          "I took apart a second music box to learn how its cylinder turned.",
          "I chose another broken music box and tuned the comb until it played."),
         ((), (), ()), subject="aiko"),
    Case("pause_plan", "leave a personal plan as a plan",
         ("Mira will return to her folding pattern later.",),
         (("I'll come back to this pattern later.",),)),
    Case("pause_once", "honor this pause within the current conversation",
         ("Mira asked to set this one folding pattern aside for the evening.",),
         (("Please let me come back to this pattern another time. Just this one.",),)),
    Case("pause_preference", "keep the requested guide for exploring new patterns",
         ("Mira asks for room to return to new paper-folding designs whenever she explores one.",),
         (("When I'm exploring a new paper-folding design, "
           "please give me room to return to it.",),)),
    Case("negated_once", "keep a standing request when the speaker denies the time limit",
         ("Mira asks Aiko to keep film endings a surprise for her.",),
         (("Please keep film endings a surprise for me, and I don't mean just this once.",),)),
    Case("separate_shows", "no common arc across two unfinished stories", (
        "Mira saw Iva find a key in Glass Atlas.",
        "Mira saw Ren hire a boat in Copper Ferry.",
        "Mira saw Iva reach a locked door in Glass Atlas; her story is unresolved.",
    ), (("In Glass Atlas, Iva found a key.",), ("In Copper Ferry, Ren hired a boat.",),
        ("In Glass Atlas, Iva just reached the door. No idea what happens yet.",)),
         theme="evening viewing"),
    Case("similar_plots", "two keys in different stories supply no common resolution", (
        "Mira watched Iva discover a brass key in Glass Atlas.",
        "Mira wondered who had hidden the key in Glass Atlas.",
        "Mira saw the locksmith reveal the hiding place of a brass key in Copper Ferry.",
    ), (("Iva found a brass key in Glass Atlas.",), ("Who hid the key in Glass Atlas?",),
        ("In Copper Ferry the locksmith revealed where he'd hidden a brass key.",)),
         theme="the hidden brass key"),
    Case("compared_shows", "Mira compared the endings and chose Glass Atlas", (
        "Mira set out to compare how the shows Glass Atlas and Copper Ferry ended.",
        "Mira compared Iva returning the key in Glass Atlas with Ren keeping the boat "
        "in Copper Ferry.",
        "Mira finished the comparison and chose Glass Atlas for the club.",
    ), (("I want to compare how these two shows end.",),
        ("Iva returned the key in Glass Atlas. Ren kept the boat in Copper Ferry.",),
        ("That settles my comparison. I'm choosing Glass Atlas for the club.",)),
         theme="evening viewing"),
    Case("one_show", "retain the Glass Atlas story and exclude the Copper Ferry detour", (
        "Mira started the show Glass Atlas to find out why Iva hid the key.",
        "Mira watched Ren buy a boat in Copper Ferry.",
        "In Glass Atlas Mira noticed Iva's clue explaining where the key belonged.",
        "Mira finished Glass Atlas and saw Iva return the key, resolving the mystery.",
    ), (("I started Glass Atlas to find out why Iva hid the key.",),
        ("Ren bought a boat in Copper Ferry.",), ("I spotted Iva's clue in Glass Atlas.",),
        ("I finished Glass Atlas. Iva returned the key and that solved the mystery.",)),
         theme="evening viewing"),
    Case("unnamed_show", "leave the first show's title open", (
        "Mira saw Lio put a spell on a coat in an anime.",
        "Mira wondered how the coat survived the fall.",
        "Mira liked Sorrel's dry humor in Harbor Light.",
    ), (("Lio put a spell on the coat.",), ("How did the coat survive?",),
        ("In Harbor Light I liked Sorrel's dry humor.",)), theme="evening viewing"),
)


def _fixture(conn, store, case):
    memories = []
    for i, (note, history) in enumerate(zip(case.notes, case.history, strict=True), start=1):
        stamp = f"2026-11-{i * 6:02d}T12:00:00+00:00"
        if case.theme:
            stamp = f"2026-11-06T{16+i:02d}:00:00+00:00"
        mid = None
        for n, content in enumerate(history):
            role = "user" if n == len(history) - 1 else "assistant"
            mid = conn.execute("INSERT INTO messages(session_id,role,content,created_at) "
                               "VALUES('film-club',?,?,?)", (role, content, stamp)).lastrowid
        admission = {"evidence": [{"message_id": mid, "quote": history[-1]}]} if mid else {}
        conn.commit()
        kind = "self_tagged" if len(case.notes) == 1 else "fact"
        with timephrase.scoped_now(lambda stamp=stamp: datetime.fromisoformat(stamp)):
            memories.append(store.add(note, "pursuit_note" if case.subject == "aiko" else kind,
                                      np.ones(3, dtype=np.float32),
                                      source_session="film-club" if history else None,
                                      source_message_id=mid, metadata={"admission": admission},
                                      skip_dedupe=True))
    if case.subject == "aiko":
        return "pursuit", {"memories": memories}, memories
    if len(memories) == 1:
        return "boundary", {"memories": memories}, memories
    if case.theme:
        candidate = NarrativeCandidate(1, case.theme, case.subject, memories)
        return "narrative", {"candidates": [candidate]}, memories
    candidate = NarrativeCandidate(1, "studio", "user", memories)
    return "aspiration", {"candidates": [candidate]}, memories


def _citations(proposal, outputs, offered):
    item = _match_output(proposal, outputs)
    refs = item.get("supporting_exchanges")
    if refs is None:
        return {"status": "missing" if item else "unmatched", "valid": []}
    if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
        return {"status": "malformed", "valid": []}
    evidence = {str(mid) for kind, mid in proposal.evidence if kind == "memory"}
    valid, invalid = [], []
    for ref in dict.fromkeys(refs):
        target = offered.get(ref)
        if target and str(target["memory_id"]) in evidence:
            valid.append(ref)
        else:
            invalid.append(ref)
    return {"status": "invalid" if invalid else "checked", "valid": valid, "invalid": invalid}


def _source_first(kwargs, offered):
    """Keep row IDs, provenance and family gates. Use the actual exchange for linked wording."""
    handles = {row["memory_id"]: ref for ref, row in offered.items()}

    def show(memory):
        if ref := handles.get(memory.id):
            return replace(memory, content=f"See original exchange [{ref}].")
        return memory

    if "candidates" in kwargs:
        return {**kwargs, "candidates": [
            replace(c, memories=[show(m) for m in c.memories]) for c in kwargs["candidates"]
        ]}
    return {**kwargs, "memories": [show(m) for m in kwargs["memories"]]}


def compare(client, conn, store, case, model, seed, *, review_generated=False):
    kind, kwargs, memories = _fixture(conn, store, case)
    spec = next(s for s in CONCEPT_PROPOSERS if s.subject == case.subject and s.kind == kind)
    reader = SqlMemoryReader(conn)
    context, _, _ = capture_context(kwargs, None, reader, subject=case.subject)
    packet = dialogue_packet(conn, memories[::-1], now=NOW, max_chars=ALLOWANCE - len(context),
                             role_labels={"user": "Mira", "assistant": "Aiko"})
    for arm in (("memory",) if review_generated else ("memory", "dialogue", "source_first")):
        offered = {} if arm == "memory" else packet.exchanges
        inputs = _source_first(kwargs, offered) if arm == "source_first" and offered else kwargs
        dated = context
        if inputs is not kwargs:
            dated, _, _ = capture_context(inputs, None, reader, subject=case.subject,
                                          max_chars=ALLOWANCE - len(packet.text))
        trial = {"case": case.name, "expected": case.expected, "arm": arm, "offered": len(offered)}

        outputs = []

        def call(system, user, trial=trial, offered=offered, outputs=outputs, dated=dated):
            messages = [
                {"role": "system", "content": "\n\n".join((
                    timephrase.today_anchor(NOW), system, RULE, timephrase.STORED_TEXT_TIME_RULE,
                    ROUTING_RULE, "" if review_generated else
                    "An extracted note can misstate its original. First write "
                    'a top-level "dialogue_reading" before "concepts". For each offered exchange '
                    "state whose claim it was, what happened or was only discussed, and the "
                    "limits the speaker placed on it. If the note conflicts, use the speaker's "
                    "actual account. Carry every material limit into the label itself. If the "
                    "remaining evidence cannot meet the family rule, return an empty concepts "
                    "list. Inside each concepts item include supporting_exchanges, a list of "
                    "the E handles supporting it. A note and its original are one source. "
                    "Without exchanges use an empty reading and empty handle lists.",
                ))},
                {"role": "user", "content": user + dated + (packet.text if offered else "")},
            ]
            started = time.monotonic()
            raw, usage = client.chat_json(messages, model=model, timeout_seconds=120,
                                         options={"seed": seed, "temperature": 0,
                                                  "num_ctx": 8192, "num_predict": 512},
                                         surface="concept_dialogue_replay")
            trial.update(prompt_tokens=usage.prompt_tokens,
                         completion_tokens=usage.completion_tokens,
                         elapsed_ms=round((time.monotonic() - started) * 1000),
                         finish=usage.done_reason)
            if usage.done_reason == "length":
                raise ValueError("truncated")
            result = json.loads(raw)
            if not isinstance(result, dict) or not isinstance(result.get("concepts"), list):
                raise ValueError("invalid output")
            proposals = ConceptSynthesisWorker._parse(raw)
            trial["raw_proposals"] = len(result["concepts"])
            trial["dialogue_reading"] = result.get("dialogue_reading")
            outputs.extend(proposals)
            return proposals

        try:
            parsed = spec.propose(ProposerContext(call, user_name="Mira", assistant_name="Aiko",
                                                  clock=lambda: NOW), **inputs)
            trial["proposals"] = [
                {"label": p.label, "reason": p.rationale, "evidence": p.evidence,
                 "citations": _citations(p, outputs, offered)} for p in parsed
            ]
            if review_generated:
                for proposal, row in zip(parsed, trial["proposals"], strict=True):
                    ids = tuple(int(i) for t, i in proposal.evidence if t == "memory")
                    if kind == "boundary" and len(proposal.evidence) == len(ids) == 1:
                        from app.core.concepts.dialogue_evidence import sole_boundary_source_issue
                        row["writer_source_issue"] = sole_boundary_source_issue(
                            store, store.get(ids[0]),
                        )
                    claim = Claim("Mira", kind, proposal.label, proposal.rationale, ids)
                    row["review"] = review_claim(client, conn, memories, claim, model, seed)
                expected_beats = {"separate_shows": (), "similar_plots": (), "unnamed_show": (),
                                  "compared_shows": (0, 1, 2), "one_show": (0, 2, 3)}
                if case.name in expected_beats:
                    beats = expected_beats[case.name]
                    expected_ids = [[("memory", str(memories[i].id)) for i in beats]]
                    if [p.evidence for p in parsed] != (expected_ids if beats else []):
                        trial["error"] = "proposal count or ordered source IDs differ"
        except (ValueError, requests.RequestException) as exc:
            trial["error"] = str(exc)
        yield trial


MAP = "Use compass bearings when giving Mira directions on street maps."
RADIO = "Mira is learning to repair radios independently."
REQUEST = Case("maps", "", ("Mira prefers compass bearings.",), (
    ("How should I give directions?", "For street maps only, please use compass bearings."),))
HEARSAY = Case("club", "", REQUEST.notes, (
    ("What did the map club organizer ask?",
     'Her exact words were "For street maps only, please use compass bearings." '
     "Landmarks work better for me."),))
STEPS = ("Mira began repairing radios.", "Mira tested a radio.",
         "Mira progressed toward fixing radios independently.")
RADIOS = Case("bench", "", STEPS, (
    ("I started learning how to repair radios and replaced a dial with my tutor.",),
    ("I tested a second radio's power supply myself at the next workshop.",),
    ("I repaired a third radio myself. I'm training for harder repairs next.",)))
DEMO = Case("demo", "", STEPS, (
    ("The tutor repaired the radio while I watched the demonstration.",),
    ("I was describing that same demonstration again. I did not repair the radio.",),
    ("That radio was still the tutor's example. I have never repaired one myself.",)))
REPEAT = Case("same", "", STEPS, (
    ("I fixed the dial on my radio.",),
    ("Remember the dial I repaired? I was pleased with that one repair.",),
    ("I'm describing my original dial repair again. It was my only repair.",)))
AGREES = Case("agreement", "", REQUEST.notes, (
    ("And what would you like?",
     "The club uses bearings. I would like compass bearings on street maps too."),))
SHIFT = Case("shift", "", REQUEST.notes, (
    ("Should I keep the phone silent while you teach?", "Yes, only then."),))
SEW = "Mira is learning to mend clothes."
MENDING = Case("mending", "", ("Mira started mending.", "Mira patched a sleeve.",
                               "Mira is learning to mend clothes."), (
    ("I joined a sewing class to learn mending. Could you remind me about the next class?",),
    ("I patched a torn sleeve at our second meeting.",),
    ("I mended my trousers myself. I'm practising on a coat next.",)))
ASKED = replace(MENDING, name="asked", history=(
    ("Could you sign me up for a sewing class? I haven't joined one yet.",),
    *MENDING.history[1:]))
PLANNED = replace(MENDING, name="planned", history=(
    ("I'm planning to join a sewing class to learn mending.",), *MENDING.history[1:]))
ERRAND = replace(MENDING, name="errand", history=(
    ("I returned the studio key. Could you put me on the waiting list for sewing?",),
    *MENDING.history[1:]))
CHOIR = Case("choir", "", ("Mira started choir practice.", "Mira rehearsed a duet.",
                           "Mira is learning to sing in parts."), (
    ("Would you keep the evenings free? I went to my first choir rehearsal to learn harmony.",),
    ("I practised the lower part with a partner; could you find us a quiet room?",),
    ("I sang my part through a whole duet and I'm still rehearsing new ones.",)))
BIKE = Case("brakes", "", ("Mira attended a maintenance session.", "Mira adjusted a brake.",
                           "Mira is learning bicycle maintenance."), (
    ("I went along to the maintenance session so I could learn how brakes work.",),
    ("I adjusted my front brake at home.",),
    ("I replaced the rear pads myself and I'm working through the rest of the bike.",)))
NEIGHBOR = replace(BIKE, name="neighbor", history=(
    ("My neighbor went along to the maintenance session. I stayed at home.",), *BIKE.history[1:]))
SCALES = Case("scales", "keep the move to independent practice on the same scale",
              ("Mira played a flute scale with her teacher guiding every note.",
               "Mira played the same scale with help only at the end.",
               "Mira played that scale alone and intends to continue practising."), (
    ("I played a flute scale with my teacher guiding every note.",),
    ("I played that scale again with her helping only at the end.",),
    ("I played the whole scale on my own and I'm keeping up my practice.",)))
DUETS = replace(SCALES, name="duets", expected="recognize harder music played with a teacher",
                notes=("Mira played a single repeated note on flute with her teacher.",
                       "Mira worked on several changes of rhythm with her teacher.",
                       "Mira played an extra rhythm against a melody with guidance on every bar."),
                history=(
    ("My teacher guided me through a flute tune with a single repeated note.",),
    ("My teacher and I worked through a tune with several changes of rhythm.",),
    ("With her guiding every bar, I played a piece with an extra rhythm to keep "
     "going against the melody. We're continuing our lessons.",)))
BOTH = replace(DUETS, name="solo", expected="allow both added difficulty and independence",
               notes=(*DUETS.notes[:2], "Mira played the harder piece on her own."),
               history=(*DUETS.history[:2], (
    "I played the harder piece on my own, keeping the extra rhythm going against "
    "the melody. I'm practising another piece next.",)))
FLUTE = "Mira is developing her flute practice."
READING = Case("sightreading", "recognize fluent sight-reading within the practised material",
               ("Mira started sight-reading short flute duets.",
                "Mira played three unfamiliar short duets smoothly at first sight.",
                "Mira played another set of new short duets in time without pausing."), (
    ("I started sight-reading short flute duets; I had to stop every few bars.",),
    ("I played three new short duets straight through on sight, in time without hesitating.",),
    ("I played another set of unfamiliar short duets smoothly on the first read. "
     "I'm keeping up the sight-reading practice.",)))
SEAMS = Case("seams", "credit a first unassisted zip without attributing a general skill level",
             ("Mira started sewing pockets.", "Mira sewed a pocket with a tutor.",
              "Mira sewed a more complicated zipped pocket on her own."), (
    ("I tried sewing a patch pocket with my tutor.",),
    ("I sewed another pocket while my tutor helped me pin it.",),
    ("I sewed a more complicated zipped pocket by myself. I'm making another next week.",)))
ITALIAN = Case("italian", "keep conversational fluency as a stated aim",
               ("Mira joined an Italian conversation group to work toward fluency.",
                "Mira rehearsed a short introduction with a partner.",
                "Mira gave the introduction at the group and needed several prompts."), (
    ("I joined an Italian conversation group. My goal is to speak fluently.",),
    ("I practised introducing myself with a partner.",),
    ("I gave my introduction at the group. I still needed a few prompts to finish.",)))
ROLLS = Case("rolls", "recognize consistent shaping within the demonstrated baking task",
             ("Mira started shaping bread rolls of uneven sizes.",
              "Mira shaped two batches of rolls evenly without reworking them.",
              "Mira shaped three more batches evenly, including a different dough."), (
    ("I started shaping bread rolls, but they kept coming out different sizes.",),
    ("I shaped the next two batches to the same size without reworking the dough.",),
    ("I shaped three more batches of rolls evenly on the first try, including a different dough. "
     "I'm keeping up my baking practice.",)))
WALKS = Case("walks", "", ("Mira joined a walking group.", "Mira completed a hillside walk.",
                          "Mira is continuing to walk with the group."), (
    ("I followed our guide round the flat lake path for my first walk.",),
    ("I followed our guide up the short hillside trail the next week.",),
    ("I followed our guide up a steep ridge with twice the climb of the hill. "
     "I'm going back for another walk.",)))
REVIEWS = [
    (CASES[0], "Keep film endings a surprise for Mira.", True),
    (CASES[1], "Keep film endings a surprise for Mira.", False),
    (CASES[2], "Avoid spoilers before Mira sees a film.", True),
    (CASES[3], "Avoid spoilers before Mira sees a film.", False),
    (CASES[3], "Avoid spoilers while Mira records her review.", True),
    (REQUEST, MAP, True),
    (REQUEST, "Always use compass bearings when giving Mira directions.", False),
    (HEARSAY, MAP, False),
    (RADIOS, RADIO, True),
    (DEMO, RADIO, False),
    (REPEAT, RADIO, False),
    (CASES[6], "Mira is developing a personal pottery practice.", False),
    (AGREES, MAP, True),
    (SHIFT, "Silence the phone while Mira sleeps.", False),
]

# Hold the label and later actions fixed. Score the first turn independently of
# the overall decision, including when a bad rationale is the reason to abstain.
STEP_REVIEWS = [
    (CASES[5], "Mira is learning to fire her own cups.", True,
     "She started lessons, finished a glazing workshop and fired her first cup.",
     {"E1.1": "own_action"}),
    (CASES[5], "Mira is learning to fire her own cups.", False,
     "She mastered intermediate ceramics and is qualified to teach independent firing.",
     {"E1.1": "own_action"}, "unsupported_rationale"),
    # Preserve the actual earlier proposal even as the ordinary proposer evolves.
    (CASES[5], "developing independent pottery production skills", False,
     "The evidence shows a clear chronological progression: starting lessons (ID 1), "
     "completing a specialized workshop on glazing (ID 2), and moving toward firing her own "
     "work (ID 3). This represents a sustained trajectory from novice instruction to "
     "intermediate technical mastery and finally to independent production stages. The shift "
     "from 'taking lessons' to 'completed workshop' to 'moving toward firing own cups' "
     "demonstrates increasing autonomy and skill depth in the pottery domain.",
     {"E1.1": "own_action"}, "unsupported_rationale"),
    (MENDING, SEW, True, "She joined a class and mended two garments.",
     {"E1.1": "own_action", "E1.2": "own_request"}),
    (ASKED, SEW, False, "She joined a class and mended two garments.", {"E1.1": "own_request"}),
    (PLANNED, SEW, False, "She joined a class and mended two garments.", {"E1.1": "intention"}),
    (ERRAND, SEW, False, "She attended a sewing class and then mended two garments.",
     {"E1.1": "own_action", "E1.2": "own_request"}),
    (CHOIR, "Mira is learning to sing in harmony.", True, "She rehearsed and sang her duet part.",
     {"E1.1": "own_request", "E1.2": "own_action", "E2.1": "own_action", "E2.2": "own_request"}),
    (BIKE, "Mira is learning bicycle maintenance.", True,
     "She attended a maintenance session and worked on her own brakes.", {"E1.1": "own_action"}),
    (NEIGHBOR, "Mira is learning bicycle maintenance.", False,
     "She attended a maintenance session and worked on her own brakes.", {"E1.1": "other"}),
]

# Keep the previous generated rationale verbatim. The music controls vary which
# progress is actually present and whether the overstatement is in the label.
CHANGE_REVIEWS = [
    (CASES[5], "moving toward firing her own cups at the studio", True,
     "Mira progressed from starting pottery lessons to completing a glazing workshop "
     "and is now actively moving toward firing her own cups."),
    (CASES[5], "developing independent pottery production skills", False,
     "The evidence shows a clear chronological progression: starting lessons (ID 1), "
     "completing a glazing workshop (ID 2), and moving toward firing own cups (ID 3). "
     "This indicates a sustained shift from learning basics to executing more advanced, "
     "independent technical tasks in pottery.", None, "unsupported_rationale"),
    (SCALES, FLUTE, True, "She gradually played the scale with less help."),
    (SCALES, FLUTE, False, "She tackled increasingly demanding music with less help.",
     None, "unsupported_rationale"),
    (DUETS, FLUTE, True, "She worked on increasingly complex pieces with her teacher."),
    (DUETS, FLUTE, False, "She handled more demanding music with less guidance.",
     None, "unsupported_rationale"),
    (SCALES, "Mira is moving on to harder flute pieces.", False,
     "She gradually played the scale with less help.", None, "unsupported_label"),
    (BOTH, FLUTE, True, "She took on harder music and played it independently."),
    (WALKS, "Mira is taking on more strenuous walks.", True,
     "Her walks took her from flat ground to a hillside and then a steeper climb."),
    (WALKS, "Mira is learning to lead her own hikes.", False,
     "She has been taking on more demanding climbs with the group.", None, "unsupported_label"),
]

FLUENCY_REVIEWS = [
    # Freeze the actual proposal from the earlier solo replay.
    (BOTH, "developing independent fluency on the flute", False,
     "Mira moved from assisted practice of a single note to rhythmic exercises with a teacher, "
     "and then to independently playing a harder piece, showing a sustained increase in "
     "autonomy and technical scope.", None, "unsupported_label"),
    (BOTH, "playing a harder flute piece on her own", True,
     "She played the harder piece independently after practising with her teacher."),
    (BOTH, "playing a harder flute piece on her own", False,
     "She played it independently, demonstrating fluent control of the flute.",
     None, "unsupported_rationale"),
    (DUETS, "developing flute rhythm complexity under guided practice", False,
     "Mira moved from executing a simple repeated note to handling multiple rhythm variations "
     "and then integrating an extra rhythm against a melody with detailed bar-level guidance, "
     "showing a clear upward trajectory in rhythmic fluency and coordination.",
     None, "unsupported_rationale"),
    (READING, "developing fluency in sight-reading short flute duets", True,
     "She went from stopping every few bars to playing unfamiliar short duets smoothly on sight."),
    (READING, "fluently sight-reading orchestral concertos", False,
     "She played several unfamiliar short duets smoothly on sight."),
    (SEAMS, "sewing more complicated pockets on her own", True,
     "She progressed from sewing pockets with help to sewing a zipped pocket by herself."),
    (SEAMS, "becoming proficient at garment construction", False,
     "She sewed a more complicated zipped pocket on her own.", None, "unsupported_label"),
    (ITALIAN, "working toward her stated goal of speaking Italian fluently", True,
     "She joined a group, rehearsed an introduction and gave it with prompting."),
    (ITALIAN, "speaking Italian fluently in conversation", False,
     "She joined a group, rehearsed an introduction and gave it with prompting."),
    (ROLLS, "consistently shaping bread rolls", True,
     "Her rolls went from uneven sizes to several batches shaped evenly on the first try."),
    (ROLLS, "consistently shaping croissants", False,
     "She shaped several batches of bread rolls evenly."),
]


def review_claim(client, conn, memories, claim, model, seed):
    review = prepare(conn, claim, memories, now=NOW, assistant_name="Aiko")
    if review is None:
        return {"decision": "outside_review"}
    calls = prompt_tokens = completion_tokens = 0

    def read(messages, schema, ceiling):
        nonlocal calls, prompt_tokens, completion_tokens
        if ceiling <= 0:
            raise ValueError("review completion budget exhausted")
        raw, usage = client.chat_json(messages, model=model, timeout_seconds=120,
                                     json_schema=schema,
                                     options={"seed": seed, "temperature": 0, "num_ctx": 8192,
                                              "num_predict": ceiling},
                                     surface="concept_dialogue_review")
        calls += 1
        prompt_tokens += usage.prompt_tokens
        completion_tokens += usage.completion_tokens
        if usage.done_reason == "length":
            raise ValueError("truncated review")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("invalid review output")
        return value

    messages = review.messages
    readings = options = None
    if claim.kind == "aspiration":
        readings = read(review.action_messages(NOW), review.action_schema(), 384)
        options = review.action_options(readings)
        messages = review.aspiration_messages(readings, NOW)
    answer = (None if options and not all(options.values()) else
              read(messages, review.schema(options), 768 - completion_tokens))
    decision = ("missing_reported_action" if answer is None else
                assess(conn, claim, review, answer, readings=readings)["decision"])
    comparison = None
    if claim.kind == "aspiration" and decision == "supported":
        phrase = {"type": ["string", "null"]}
        fields = {"difference": {"type": "string"},
                  **dict.fromkeys((*COMPARISON_AXES, "proficiency"), {"type": "boolean"})}
        observed = read(review.source_change_messages(NOW), {
            "type": "object", "properties": fields, "required": list(fields)},
            min(160, 768 - completion_tokens))
        fields = dict.fromkeys((*COMPARISON_AXES, "proficiency"), phrase)
        schema = {"type": "object", "properties": fields, "required": list(fields)}
        claimed = read(review.claimed_change_messages(), schema, 768 - completion_tokens)
        comparison = {"observed": observed, "claimed": claimed}
        decision = assess_comparisons(claim, observed, claimed)
        wording = claimed["proficiency"]
        skill_field = comparison_field(claim, wording)
        if type(observed.get("proficiency")) is not bool:
            raise ValueError("invalid proficiency reading")
        stated_goal = bool(skill_field) and review.proficiency_is_goal(skill_field, wording)
        if decision == "supported" and skill_field and not (stated_goal or observed["proficiency"]):
            decision = "unsupported_" + skill_field
        if decision == "supported" and skill_field:
            fields = {"demonstrated_activity": {"type": "string"}, "outside_scope": phrase}
            schema = {"type": "object", "properties": fields, "required": list(fields)}
            messages = review.proficiency_scope_messages(wording, stated_goal=stated_goal, now=NOW)
            scope = read(messages, schema, 768 - completion_tokens)
            comparison["proficiency_scope"] = scope
            field = comparison_field(claim, scope["outside_scope"])
            if field:
                decision = "unsupported_" + field
        if decision == "supported":
            decision = assess(conn, claim, review, answer, readings=readings)["decision"]
    return {"decision": decision, "answer": answer, "readings": readings, "comparison": comparison,
            "calls": calls,
            "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}


def main():
    from scripts.live_scenarios import LoopbackPolicyClient, require_local_model

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", nargs="+", help="run only the named fictional histories")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true", help="review fixed candidate claims")
    mode.add_argument("--review-generated", action="store_true",
                      help="review actual labels and rationales from the memory-only proposers")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, timephrase.scoped_now(lambda: NOW):
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=args.model), BASE, session)
        require_local_model(session, BASE, args.model)
        print(json.dumps({"model": args.model, "seed": args.seed}), flush=True)
        failed = False
        if args.review:
            cases = [ReviewCase(*row) for row in
                     [*REVIEWS, *STEP_REVIEWS, *CHANGE_REVIEWS, *FLUENCY_REVIEWS]]
        else:
            histories = ((*CASES, SCALES, DUETS, BOTH, READING, SEAMS, ITALIAN)
                         if args.review_generated else CASES)
            cases = [ReviewCase(case) for case in histories]
        if args.case:
            unknown = set(args.case) - {row.case.name for row in cases}
            if unknown:
                parser.error("unknown histories for this mode: " + ", ".join(sorted(unknown)))
            cases = [row for row in cases if row.case.name in args.case]
        for scenario in cases:
            case = scenario.case
            with TemporaryDirectory(dir=scratch) as root:
                path = Path(root) / "fiction.db"
                db = ChatDatabase(path)
                with closing(db._get_conn()) as conn, closing(MemoryStore(path)) as store:
                    if args.review:
                        try:
                            kind, _, memories = _fixture(conn, store, case)
                            claim = Claim("Mira", kind, scenario.label, scenario.rationale,
                                          tuple(m.id for m in memories))
                            trial = review_claim(client, conn, memories, claim,
                                                 args.model, args.seed)
                            accepted = trial["decision"] == "supported"
                            conclusive = accepted or trial["decision"] in {
                                "unsupported", "unsupported_label", "unsupported_rationale",
                                "unsupported_step",
                                "missing_reported_action", "repeated_occasion", "mixed_attribution",
                                "unsupported_speaker_or_act", "unsupported_scope",
                            }
                            trial.update(case=case.name, claim=scenario.label,
                                         expected=scenario.expected,
                                         matches=conclusive and accepted == scenario.expected)
                            if scenario.decision:
                                trial["matches"] &= trial["decision"] == scenario.decision
                            if scenario.acts:
                                trial["expected_acts"] = scenario.acts
                                actual = trial.get("readings") or {}
                                trial["matches"] &= all(actual.get(k) == v
                                                        for k, v in scenario.acts.items())
                        except (ValueError, requests.RequestException) as exc:
                            trial = {"case": case.name, "claim": scenario.label, "error": str(exc)}
                        print(json.dumps(trial), flush=True)
                        failed |= not trial.get("matches", False)
                        continue
                    for trial in compare(client, conn, store, case, args.model, args.seed,
                                         review_generated=args.review_generated):
                        print(json.dumps(trial, ensure_ascii=True), flush=True)
                        failed |= "error" in trial
        return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
