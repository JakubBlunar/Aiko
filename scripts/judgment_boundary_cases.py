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
