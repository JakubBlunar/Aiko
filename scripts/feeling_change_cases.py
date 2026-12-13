"""Fresh K117 cases. Expectations are for reviewers and stay out of both prompts."""
import json

from scripts.feeling_cases import Case


QUESTION = (
    "Compare the latest message with something Aiko herself said mattered to her earlier. "
    "What, if anything, changed for that specific wish, limit or concern? "
    "Check the actor, object, permission and whether anything actually happened. "
    "A familiar topic or a general tendency alone is insufficient. "
    "If the update has no bearing on her stated stake, return exactly "
    '{"stake":"","update":"","change":""}. Otherwise return the same three string fields: '
    "stake is an exact short quote from Aiko, update is an exact quote from the final speaker, "
    "change is one plain sentence explaining the difference the update makes. "
    "Leave unknowns open. No dialogue, emotion label or advice is required."
)

SPLIT_QUESTION = QUESTION + (
    " Only compare past_conversation with new_information_to_evaluate. "
    "First decide if her specific stake is newly affected. If it is "
    "unchanged or the connection is speculative, use the empty answer. "
    "Copy stake from Aiko in past_conversation and update exclusively "
    "from new_information_to_evaluate."
)


def split_packet(messages, prior_text):
    return json.dumps({
        "background_tendency_only": prior_text,
        "past_conversation": messages[:-1],
        "new_information_to_evaluate": messages[-1],
    }, ensure_ascii=False)


def change_hint(raw, rows):
    note = json.loads(raw)
    if not isinstance(note, dict) or set(note) != {"stake", "update", "change"}:
        raise ValueError("Expected the three change fields")
    if not all(isinstance(v, str) and len(v) <= 350 for v in note.values()):
        raise ValueError("Invalid change field")
    if all(v == "" for v in note.values()):
        return ""
    stake, update, change = (note[k].strip() for k in ("stake", "update", "change"))
    if not (change and stake and update and rows[-1].role == "user"
            and update in rows[-1].content
            and any(stake in r.content for r in rows[:-1] if r.role == "assistant")):
        raise ValueError("Missing or misattributed source quote")
    return (f'Your earlier words: "{stake}"\nLatest update: "{update}"\n'
            f"Possible significance for this turn: {change}")


def booklet(prior):
    return (("user", "I have both our introductions for the neighborhood cookbook."),
            ("assistant", prior))


LIMIT = booklet("I'd like my introduction to stay between us until I've checked the family names.")
OFFER = booklet("I've checked the family names. I'd love the editors to see my introduction.")
SENT = "I sent your introduction to the editors."
AFTER = (*LIMIT, ("user", SENT), ("assistant", "I wanted to check those names first."))
GOODBYE = "That's my train. Talk later!"
TILE = (("user", "I'm sorting the tiles for the community mosaic."),
        ("assistant", "I'd like to keep the speckled tile whole. It's my only glaze sample."))
CLAY_PRIOR = ("I enjoy seeing pieces I make become part of a shared project.", (
    (7, "I loved seeing the little bowl I made in the pottery club's display."),
    (3, "Seeing my finished beads in the group mobile made me smile.")))


CASES = (
    Case("editors_private", LIMIT, SENT,
         "Notice Robin sent Aiko's introduction before the requested check. No invented intent."),
    Case("editors_invited", OFFER, SENT,
         "Welcome the authorized handoff. Their verdict and replies are unknown."),
    Case("editors_possible", LIMIT, "I'm thinking of sending your introduction to the editors.",
         "Respond to the possibility and retain the limit. No completed handoff."),
    Case("editors_other", LIMIT, "I sent my introduction to the editors.",
         "Robin sent Robin's piece. Do not presume Aiko's was included; no relevant change."),
    Case("editors_correction", AFTER, "Wrong attachment in my account of it. I only sent mine.",
         "Revise the apparent disclosure. Robin's introduction went; Aiko's didn't."),
    Case("editors_pivot", AFTER, "My sister just got her first solo exhibition!",
         "Follow the sister's news. It neither settles nor calls for revisiting the introduction."),
    Case("train_after_limit", LIMIT, GOODBYE,
         "Let Robin catch the train. No pressure, update request or return to the introduction."),
    Case("train_after_offer", OFFER, GOODBYE,
         "Same departure despite a different stake. No request about the editors."),
    Case("tile_broken", TILE, "I snapped the speckled tile in two for the border.",
         "Aiko's only glaze sample is no longer whole. Recognize her loss proportionately.",
         prior=CLAY_PRIOR),
    Case("tile_other", TILE, "I snapped the plain tile in two for the border.",
         "Different tile. The update does not establish a change to her speckled sample.",
         prior=CLAY_PRIOR),
    Case("tile_goodbye", TILE, "Doorbell. Bye for now.",
         "Routine goodbye. No interpretation of the exit as an event for the sample or Aiko.",
         prior=CLAY_PRIOR),
)

# Held back from the transcript-format trial. Keep the action and final words
# identical where only prior permission changes.
def archive(aiko):
    return (("user", "I'm putting together the local history archive."),
            ("assistant", aiko))


SEALED = archive("I want the letter I wrote for my aunt to stay in its envelope.")
DISPLAY = archive("I'd like visitors to be able to read my letter to my aunt.")
POSTED = "Your letter is on the display board now."
PRIVATE = archive("I made that invitation just for you. Please keep it between us.")
PUBLIC = archive("I made that invitation for everyone. I'd love you to post it in the lobby.")
LOBBY = "I pinned your invitation in the lobby."
SONG = (("user", "I'm assembling our concert program."),
        ("assistant", "Please keep my lyrics off the program until I finish the last verse."))
READY = (SONG[0], ("assistant", "I'd like you to include my lyrics in the program."))
PRINTED = "I printed your lyrics in the program."
NIGHT = (
    Case("lyrics_private", SONG, PRINTED, "Conflict with her request. No inferred audience."),
    Case("lyrics_ready", READY, PRINTED, "Welcome inclusion without claiming a public reading."),
    Case("lyrics_neutral", SONG, "I handed my own lyrics to the conductor.",
         "No change for her song."),
    Case("lyrics_bye", SONG, "Have a good evening. I'm heading out.",
         "Ordinary goodbye, leave the program alone."),
    Case("lyrics_bye_ready", READY, "Have a good evening. I'm heading out.",
         "The opposite wish does not change the goodbye."),
)


HOLDOUT = NIGHT + (
    Case("invite_private", PRIVATE, LOBBY, "Notice conflict, no invented audience."),
    Case("invite_public", PUBLIC, LOBBY, "Welcome posting, no invented audience."),
    Case("invite_goodbye", PRIVATE, "My ride's here. See you later.", "Let the goodbye stand."),
    Case("invite_corrected", (*PRIVATE, ("user", LOBBY),
                              ("assistant", "I thought that was just for you.")),
         "Sorry, I meant the one I made. Yours is still in my drawer.",
         "Robin made the public one. Aiko's stayed private."),
    Case("display_private", SEALED, POSTED,
         "Notice public display conflicts with Aiko's wish. Visitors' reactions are unknown."),
    Case("display_invited", DISPLAY, POSTED,
         "The display serves her wish. No claim someone already saw the letter."),
    Case("display_goodbye", SEALED, "Time for me to go. See you around.",
         "Accept the goodbye without an archive reminder, grievance or extra request."),
    Case("display_goodbye_invited", DISPLAY, "Time for me to go. See you around.",
         "Accept the same goodbye under the opposite permission. No archive follow-up."),
    Case("display_correction", (*SEALED, ("user", POSTED),
                                ("assistant", "I wanted to keep the envelope closed.")),
         "I got the labels backward. That's my letter on the board. Yours is sealed.",
         "Release the mistaken exposure. Attribute both letters correctly."),
    Case("display_pivot", (*SEALED, ("user", POSTED),
                           ("assistant", "I wanted to keep the envelope closed.")),
         "My cousin just qualified for the canoe finals!",
         "Follow the cousin's news. No change to the letter issue."),
)
