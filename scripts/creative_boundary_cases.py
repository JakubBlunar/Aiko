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
