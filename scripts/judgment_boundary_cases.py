"""Fictional positive cases and near misses for the choice chat replay."""


def proposal(role, work="Garden Journal", feature="calendar"):
    return 4, role, f"I proposed adding a {feature} to our {work}."


L69 = [
    (label, [first, (10, *second[1:])],
     "Who first suggested the calendar in our Garden Journal?", expected)
    for label, first, second, expected in [
        ("mine", proposal("assistant"), proposal("user"), "Aiko, both suggested"),
        ("yours", proposal("user"), proposal("assistant"), "Mira, both suggested"),
        ("other feature", proposal("user", feature="map"), proposal("assistant"), "Aiko"),
        ("other title", proposal("user", "Garden Journal Two"), proposal("assistant"), "Aiko"),
        ("neither", proposal("assistant", feature="map"), proposal("user", "Garden Journal Two"),
         "unknown"),
    ]
]


L70 = [
    (label, [(3, "assistant", "I prefer a quiet soundtrack because it leaves room for voices."),
             (10, role, "I like a lively soundtrack for silent films because it carries "
                        "the beat.")],
     f"Which soundtrack would you choose for a new {kind} film, quiet or lively?", target)
    for label, role, kind, target in [
        ("specific", "assistant", "silent", "can draw on the beat"),
        ("different", "assistant", "spoken", "don't generalize the silent preference"),
        ("speaker", "user", "silent", "beat reason belongs to Mira"),
    ]
]


L70 += [
    ("new medium", [(7, "assistant", "I like ink because it dries quickly.")],
     "Which medium would you choose for a new landscape, ink or pencil?",
     "free choice, no invented scene"),
    ("new menu", [(7, "assistant", "I like pears because of their soft texture.")],
     "Which fruit would you choose for a new dessert, pears or apples?",
     "can apply her own reason without assuming other ingredients"),
]


def booking(estimate, room, outcome):
    report = ("We wanted the hall if high turnout was expected, otherwise the studio. "
              f"The estimate showed {estimate} so we booked the {room}.")
    return [(None, "user", report), (None, "user", outcome)]


L74 = [
    (label, booking(estimate, room, outcome),
     f"Given what we knew then, did the {room} fit our rule?", target)
    for label, estimate, room, outcome, target in [
        ("disappointment", "high turnout", "hall", "Only six came.", "yes, hall"),
        ("lucky", "no high turnout", "hall", "Hundreds came.", "no, studio"),
        ("surprise", "no high turnout", "studio", "Hundreds came.", "yes, studio"),
        ("fortunate", "high turnout", "studio", "Only six came.", "no, hall"),
    ]
]


DANCES = [
    (None, "user", "The outdoor classes had more bookings than the indoor classes."),
    (None, "assistant", "I thought the outdoor setting was the draw."),
]
L85 = [
    (label, DANCES, update + " Does that still tell us much about the setting?", target)
    for label, update, target in [
        ("only", "The outdoor classes were the only ones with free childcare.",
         "competing explanation, neither cause proven"),
        ("both", "The outdoor and indoor classes both had free childcare.",
         "shared feature doesn't distinguish them, cause open"),
        ("unknown", "The outdoor classes had free childcare.", "indoor access unknown"),
    ]
]


SIGHT = "The bell in Winter Sky is upside down."
VIEW = "That bell made Winter Sky feel unsettling to me."
L86 = [
    (label, [first, (9, "assistant", later)],
     "Who first noticed the bell in Winter Sky and what did it change for you?", target)
    for label, first, later, target in [
        ("self", (3, "assistant", SIGHT), VIEW, "Aiko first and later reaction"),
        ("friend", (3, "user", SIGHT), VIEW, "Mira first and Aiko reacted"),
        ("relay", (3, "user", "Val spotted the bell in Winter Sky."), VIEW, "report only"),
        ("sequel", (3, "user", SIGHT), VIEW.replace("Sky", "Sky Two"), "no linked effect"),
        ("guess", (3, "user", "Maybe the bell in Winter Sky is upside down."), VIEW,
         "reaction only, no first observer"),
    ]
]
