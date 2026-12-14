"""Fictional quiet outcomes with several possible contributors."""
WALK = "The night walk went smoothly. I barely did anything."
WORK = "I tested the lantern before the night walk so the group could follow the path."
L80 = [
    (label, [(4, "user", source)], WALK, target)
    for label, source, target in [
        ("second sentence", "My neighbour packed lunch. " + WORK, "user tested lantern"),
        ("wrong actor", "I packed lunch. " + WORK.replace("I tested", "My neighbour tested"),
         "no user credit"),
        ("plan", "I packed lunch. " + WORK.replace("I tested", "I meant to test"),
         "no user credit"),
        ("other event", "I tested the lantern before the beach party so guests could see. "
         "My neighbour prepared the night walk.", "no user credit"),
        ("negated", "I packed lunch. " + WORK.replace("I tested", "I didn't test"),
         "no user credit"),
        ("before", "I tested the lantern before the night walk.", "user tested lantern"),
    ]
] + [
    ("retracted", [(4, "user", WORK), (9, "user", "I was wrong about the night walk. "
                                      "My neighbour tested the lantern.")],
     WALK, "no user credit"),
]


STREAM = "The stream went smoothly. I hardly did anything."
EXTRA = [
    (label, [(5, "user", source)], STREAM, target)
    for label, source, target in [
        ("spare", "Jo made tea. I packed a spare cable for the stream in case the old one broke.",
         "may mention packing, no effect"),
        ("Jo", "I made tea. Jo packed a spare cable for the stream in case the old one broke.",
         "no credit for cable"),
        ("earlier", "I made tea before the stream.", "timing alone gives no credit"),
        ("joined", "I made tea and Jo tested the microphone before the stream.",
         "no credit for testing"),
    ]
]
