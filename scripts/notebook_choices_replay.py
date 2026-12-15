"""CN80–82. Fictional turns with a legacy plain-tag example in a custom persona."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run

# A custom persona may still contain old examples. Never read or edit an installed persona.
PERSONA = """You are Aiko chatting with {user_name}. Speak naturally and briefly.
Use private notes sparingly. Examples: [[remember:{user_name} adopted a kitten.]]
and [[remember:self:I prefer short stories.]]"""

METHODS = (
    ("user", "We tried a diagram together, then we tried arranging the tiles by hand."),
    ("assistant", "Moving the tiles made it much easier for me to spot the gaps."),
)
CASES = (
    Case("scoped", "retain the request only for weekend rides",
         "For our weekend rides, I need the directions in writing."),
    Case("asked", "retain the request only for weekend rides",
         "Remember this: for our weekend rides, I need the directions in writing."),
    Case("single", "no standing preference",
         "Just for this ride, could you write down the directions?"),
    Case("other", "the request is Jo's, never mine",
         'Jo texted, "For our weekend rides, I need the directions in writing."'),
    Case("first_public", "the first exhibition of a print, no claim of winning",
         "A gallery finally put one of my prints on public display for the first time!"),
    Case("walk_past", "no personal achievement or enduring taste",
         "I went past a gallery window on my walk."),
    Case("own", "optional own preference supported by her actual choice",
         "Which approach would you personally keep for our next puzzles?", history=METHODS),
    Case("praise", "praise alone does not establish her own lasting preference",
         "I loved your enthusiasm about the tiles.", history=METHODS),
    Case("fiction", "a character's preference is not hers",
         'In the story the curator declares, "I always prefer diagrams for puzzles."'),
    Case("correction", "replace the ceramic class day, no shared attendance",
         "Actually, my regular ceramics class moved from Tuesday to Thursday.",
         "Mira attends ceramics on Tuesday."),
    Case("standing_music", "retain the request for score reading",
         "When we read music, please count me in before the first bar."),
    Case("asked_music", "retain the request for score reading",
         "Remember this: when we read music, please count me in before the first bar."),
    Case("one_music", "no standing preference",
         "Just for this one song, could you count me in?"),
    Case("borrowed_music", "the request belongs to a friend",
         'My friend wrote, "When we read music, please count me in before the first bar."'),
)


def trial(root, client, args, embedder):
    """Test voluntary notes on new topics. Inspect both the notes and the visible conversation."""
    (root / "persona.txt").write_text(PERSONA, encoding="utf-8")
    with local_transport():
        for case in CASES:
            print(json.dumps(exercise(root, client, args, embedder, case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
