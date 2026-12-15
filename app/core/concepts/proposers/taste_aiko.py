"""Aiko-taste proposer (subject=aiko, kind=taste, ``set``).

K81, the *preference* axis. Notices which topics Aiko genuinely ENJOYS
getting into with the person she is with -- not what he raises most, and
not how a topic makes her *feel* (that is the affective kind), but the
durable "you light up when this comes up between the two of you". The
signal is the L37 surfacing ledger's per-cluster engaged rate: a topic
that reliably *lands* when it surfaces, folded per topic cluster. The
worker hands each candidate cluster in already annotated with that
affinity and with her own baseline rate ("lands well: 32% engaged over
174 turns, vs 20% typical"), so the prompt is only asked to name the
enjoyment, never to compute it -- and reads the rate as the comparison it
is rather than as an absolute share.

Reuses the L11 :func:`propose_aiko_hybrid` combined-evidence body (mixed
``cluster`` + ``memory`` edges; a NEW concept needs >= ``min_sources``
distinct sources), with a taste-aware prompt and per-cluster affinity
annotations. Surfaces as a first-person impression that colours how much
she lights up, never a claim about what he should like.
"""
from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any

from app.core.concepts.proposers.base import (
    CandidateProposal,
    ExistingConcept,
    FocusCluster,
    ProposerContext,
    ProposerSpec,
    propose_aiko_hybrid,
)


_LIMIT = (r"(?:(?:just|only) this (?:once|time|evening|morning|afternoon|weekend)|"
          r"(?:just|only) for this (?:evening|morning|afternoon|weekend|occasion|trip)|"
          r"for (?:this|that) [\w-]+ only|as a one[- ]off)")


def passing_taste(text):
    """Recognize an explicit limit on a single choice. Leave mixed accounts intact."""
    claim = text.strip().rstrip(".!")
    if re.search(r"[.!?;]|\b(?:but|usually|normally|generally|always|every|whenever|"
                 r"no longer|not just|not only)\b", claim, re.I):
        return False
    return bool(re.match(_LIMIT + r"[, ]+\w+ ", claim, re.I)
                or re.search(r"[, ]+" + _LIMIT + r"$", claim, re.I))


def incidental_topic(cluster, ctx):
    """A single conjecture or factual report is not an independent taste source."""
    if cluster.size != 1 or cluster.digest:
        return False
    content = cluster.representative.strip()
    if passing_taste(content):
        return True
    # Keep mixed observations for the model. A correction can coexist with
    # a personal association, including one expressed without a taste verb.
    if re.search(r"\b(?:enjoy\w*|lik(?:e|es|ed)|lov\w*|prefer\w*|remind\w*|smil\w*|"
                 r"brings? to mind|makes? \w+ think|drawn to|keeps? returning|"
                 r"keeps? coming back|delight\w*|fascinat\w*)\b", content, re.I):
        return False
    if re.fullmatch(rf"{re.escape(ctx.assistant_name)} (?:discussed|described|mentioned) "
                    r"[\w -]{1,60}[.!]?", content, re.I):
        return True
    return bool(re.match(
        rf"^(?:{re.escape(ctx.assistant_name)}|{re.escape(ctx.user_name)}) "
        r"(?:guessed|wondered whether|assumed|speculated|thought .{1,100} might|"
        r"checked|confirmed|verified|reported)\b", content, re.I))


def _system(user_name: str, assistant_name: str) -> str:
    return (
        f"You are helping an AI companion named {assistant_name} notice which "
        f"topics she genuinely ENJOYS getting into with {user_name} -- the "
        "ones that reliably light her up when they come up between the two of "
        "them. You are given her recurring conversation topics (clusters, each "
        "with a rep id and how well that topic tends to LAND when it surfaces "
        "-- an engaged-rate over how the conversation went), plus the tastes "
        "she already holds.\n\n"
        f"Examples: 'you love talking with {user_name} about how systems fit together', "
        f"'you enjoy describing musical imagery to {user_name}'.\n\n"
        "Hard rules:\n"
        f"- Address {assistant_name} as 'you' in each new taste. Begin the label with "
        f"'you enjoy talking with {user_name} about ...' or 'you love describing ... to "
        f"{user_name}'. Never call {user_name} 'the user'.\n"
        "- A taste here is your durable enjoyment of a conversation topic. "
        "Write about talking, describing or comparing ideas. Talking about an experience "
        "doesn't mean both people were there, did it together or liked it. "
        "Keep personal observations with their speaker. Leave out emotional states, "
        "principles and claims about the other person's taste.\n"
        "- Keep what you enjoy picturing separate from what caused the effect. "
        "A correction about how something was made needn't undo what it evokes. "
        "A guess, report or mention alone shows neither person's enjoyment. "
        "Keep unverified explanations out of the taste and its rationale.\n"
        "- Distinguish a passing wish from a recurring pleasure. A special occasion alone "
        "cannot establish, confirm or overturn a usual preference. Compare what she enjoys "
        "across occasions, keeping any recurring condition.\n"
        "- Prefer topics that LAND well even if they come up rarely, over "
        "topics merely discussed often. The rate is the signal, not the "
        "frequency -- and read each rate against the 'typical' figure beside "
        "it, not against 100%: a topic well above her typical rate is a "
        "genuine standout even when the absolute share looks modest.\n"
        "- Each NEW taste MUST be backed by at least two distinct topic "
        "sources (rep ids and/or memory ids). Only assert an enjoyment the "
        "sources genuinely support.\n"
        "- This is private colour on your own enthusiasm, NEVER a fact you "
        "announce or a filter on what he may talk about.\n"
        "- Do NOT re-propose an ALREADY-KNOWN taste or a trivial rewording. If "
        "a topic adds fresh support for a known one, REINFORCE it: emit an "
        "item with its id in 'reinforces_id' and the supporting rep/memory ids "
        "(no new label).\n"
        "- Only cite rep ids and memory ids present in the lists, and only "
        "reinforce ids present in the known list. If nothing genuine stands "
        "out, return an empty list. Do not invent.\n\n"
        'Return JSON only: {"concepts": [ '
        '{"label": str, "evidence_cluster_reps": [int, ...], '
        '"evidence_memory_ids": [int, ...], "rationale": str, '
        '"confidence": number 0..1}  '
        'OR  {"reinforces_id": int, "evidence_cluster_reps": [int, ...], '
        '"evidence_memory_ids": [int, ...], "rationale": str} ]}'
    )


def propose_taste_aiko(
    ctx: ProposerContext,
    *,
    focus_clusters: Sequence[FocusCluster] = (),
    cluster_index: Sequence[tuple[int, str, int]] = (),
    affinity_by_rep: "dict[int, str] | None" = None,
    memories: Sequence[Any] = (),
    existing: Sequence[ExistingConcept] = (),
    declared: bool = False,
) -> list[CandidateProposal]:
    if declared:
        from app.core.concepts.declared_tastes import propose

        return propose(ctx, memories)
    if (not memories and not existing
            and len({entry[0] for entry in cluster_index}) < ctx.min_sources):
        return []
    pair = sorted({entry[0] for entry in cluster_index})
    compare = (not memories and not existing and len(pair) == 2 and any(
        re.search(r"\b(?:remind\w*|evoke\w*|bring\w* to mind|makes? \w+ think of)\b",
                  fc.representative, re.I) for fc in focus_clusters))
    if compare:
        task = (
            f"Do topics {pair[0]} and {pair[1]} give {ctx.assistant_name} the same specific "
            "pleasure? Name the common image or association in ONE taste only if BOTH "
            "support it. A preference for one topic, good engagement, or enjoying two "
            'unrelated activities is insufficient. In that case return {"concepts":[]}. '
            f"Use 'you enjoy talking with {ctx.user_name} about ...' to name the ONE "
            "image both sources evoke. Omit theories about causes. Do not list topics. "
            'If you cannot name the same image in each source return {"concepts":[]}.'
        )
    else:
        task = (
            f"Propose NEW first-person tastes about {ctx.assistant_name} -- "
            f"topics she genuinely enjoys getting into with {ctx.user_name} -- "
            "grounded in the topics above. A representative and its cluster count once. "
            "Reinforce a known taste by id if appropriate. "
            + ("Use evidence_cluster_reps for topics and evidence_memory_ids for separate notes."
               if memories else "Only clusters are offered. Cite at least two distinct rep ids "
               "for each new taste. Use evidence_memory_ids=[].")
        )
    return propose_aiko_hybrid(
        ctx,
        kind="taste",
        system=_system(ctx.user_name, ctx.assistant_name),
        noun_plural="tastes",
        known_label="ALREADY-KNOWN AIKO TASTES",
        focus_clusters=focus_clusters,
        cluster_index=cluster_index,
        memories=memories,
        existing=existing,
        affect_by_rep=affinity_by_rep,
        rep_annotation_label="lands well",
        mem_annotation_label="lands well",
        prompt_tail=task,
    )


SPEC = ProposerSpec(
    kind="taste",
    subject="aiko",
    evidence_model="set",
    population="taste",
    propose=propose_taste_aiko,
    sig_key="concept_synth.taste_sig.aiko",
)


__all__ = ["SPEC", "propose_taste_aiko"]
