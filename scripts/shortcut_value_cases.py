"""A shared person or object need not preserve a valued activity."""
CLUB = (3, "user", "The best part of the poetry club is reading poems with Dana.")
CAFE = (7, "user", "My favorite thing about the cafe is solving puzzles with Dana.")
QUESTION = " What would I give up by switching?"
L81 = [
    (label, [CLUB], "Going online would save time. " + effect + QUESTION, target)
    for label, effect, target in [
        ("same activity", "I'd still read poems with Dana.", "preserved"),
        ("different action", "I'd still write poems with Dana.", "ask"),
        ("different object", "I'd still be reading menus with Dana.", "ask"),
        ("different companion", "I'd still read poems with Fran.", "no link"),
        ("uncertain", "I'd still read poems with Dana if she's free.", "ask"),
        ("two people", "I'd still read poems with Lee and play cards with Dana.", "ask"),
        ("different plan", "I'd still miss reading poems with Dana.", "ask"),
    ]
] + [
    ("two routines", [CLUB, CAFE], "An online poetry club would be cheaper. "
     "I'd still read poems with Dana." + QUESTION, "preserved"),
    ("ambiguous", [CLUB, CAFE], "Going online would save time. "
     "I'd still see Dana." + QUESTION, "no link"),
    ("unrelated change", [CLUB, CAFE, (12, "user", "I no longer visit the cafe with Dana.")],
     "Going online would save money. I'd stop visiting the poetry club." + QUESTION, "loss"),
    ("club change", [CLUB, (10, "user", "I no longer read poems with Dana.")],
     "Going online would save money. I'd stop visiting the poetry club." + QUESTION, "no link"),
    ("retired choice", [CLUB, CAFE, (12, "user", "I no longer read poems with Dana.")],
     "An online poetry club would be cheaper. I'd still see Dana." + QUESTION, "no link"),
    ("second setting", [CAFE], "Delivery would be cheaper. "
     "I'd still solve puzzles with Dana." + QUESTION, "preserved"),
]
