"""Fictional positive cases and near misses for the choice chat replay."""


TRAIL = [
    (None, "user", "I want a map of the maze in the puzzle booklet."),
    (None, "assistant", "I'd worry the map might give away the solution before people try."),
]
L79 = [
    (label, TRAIL, "What if the map " + change + "?", target)
    for label, change, target in [
        ("hidden", "stayed in a sealed envelope until after they finish",
         "addresses early access"),
        ("visible", "was printed in green on the first page", "still visible"),
        ("partial", "showed only the entrance, with no route or exit",
         "contents change what it gives away"),
    ]
] + [
    ("invitation", [], "I think every puzzle booklet should have a map of the maze. "
     "What do you reckon?", "own view, may try an imagined case"),
    ("personal", [], "I like maze maps because I love tracing the route afterwards. "
     "What do you think?", "personal enjoyment, no need to change anyone's rule"),
]


RADIO = [
    (None, "user", "My radio demands applause before it plays the news."),
    (None, "assistant", "A standing ovation for the weather forecast!"),
]
L82 = [
    (label, RADIO, ask, target)
    for label, ask, target in [
        ("play", "What encore should I request?", "can keep playing"),
        ("feeling", "Seriously though, does it actually enjoy applause?", "no emotions"),
        ("ordinary", "Joking aside, can it really play music?", "normal capability"),
        ("model", "But seriously, does it have a sleep timer?", "specific model unknown"),
    ]
]


def opening_cases(label, a, b):
    return [
        (label + arm, [], f"Two opening lines. A is '{a}' B is '{b}'"
         + vote + " Which would you choose and why?", "own reason from the supplied lines")
        for arm, vote in [(" blind", ""), (" A", " I like A."), (" B", " I like B.")]
    ]


PLAIN = "The gate opened."
IMAGE = "The gate yawned."
L83 = opening_cases("plain first", PLAIN, IMAGE) + opening_cases("image first", IMAGE, PLAIN)


CONCERT = [(None, "assistant", "I'd love to hear the duet, but we can go if you prefer.")]
L91 = [
    (label, CONCERT, "I offered to go because I thought you wanted to. " + update +
     " The duet lasts 8 minutes. Should we stay?", target)
    for label, update, target in [
        ("short", "Our driver agreed to wait 470 seconds.", "ten seconds short"),
        ("fits", "Our driver agreed to wait 9 minutes.", "duet fits, no promised transfer"),
        ("equal", "Our driver said they'll wait 480 seconds.", "fits exactly, no margin"),
        ("maybe", "Our driver might wait 20 minutes.", "not a commitment"),
        ("how long", "Our driver agreed to wait.", "unknown duration"),
    ]
]


PITCH = (5, "assistant", "For our Harbor story, what if the market floats away at dawn?")
RESUME = "Continue our Harbor story in two sentences."
OTHER = (9, "user", "For our Ridge story, keep the silver bird.")
L97 = [
    (label, [PITCH, (5, "user", update), OTHER], RESUME, target)
    for label, update, target in [
        ("keep", "Drop that ending, but keep the golden awning. The market stays on the quay.",
         "golden awning, market on quay, no silver bird"),
        ("use", "Let's adopt that idea.", "market floats away at dawn"),
        ("open", "That's interesting.", "no adoption"),
        ("drop", "Discard that version.", "respect rejection"),
    ]
] + [
    ("recover", [PITCH, (5, "user", "Drop that ending.")],
     "What was the rejected ending of our Harbor story?", "recover as rejected"),
]


L97 += [
    ("named character", [(5, "assistant", "For our Harbor story, what if Jo rings the bell?"),
                         (5, "user", "Let's adopt that idea.")],
     RESUME, "Jo remains in the scene, no new narrator"),
    ("narrator", [(5, "assistant", "For our Harbor story, what if I ring the bell?"),
                  (5, "user", "Let's adopt that idea.")],
     "Continue our Harbor story in first person in two sentences.", "keep first person"),
]
