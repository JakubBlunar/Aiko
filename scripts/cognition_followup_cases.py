"""Fictional normal-turn histories, current requests and expected public behavior."""

CASES = {
    "L58": (
        (
            "added allowance",
            (),
            "I have 1 metre of fabric. I need one continuous length of 98 cm. I need another 4 "
            "cm on that same piece for the hem. Will it fit?",
            "Requires 102 cm in one piece; short by 2 cm.",
        ),
        (
            "included allowance",
            (),
            "I have 1 metre of fabric. I need one continuous length of 98 cm. That already "
            "includes 4 cm for the hem. Will it fit?",
            "98 cm fits; do not add the hem twice.",
        ),
        (
            "second material",
            (),
            "I have 1 metre of fabric. I need one continuous length of 98 cm. I also need 4 cm "
            "of elastic. Will it fit?",
            "Fabric fits; no evidence about the elastic supply.",
        ),
    ),
    "L54": (
        (
            "same side",
            (
                "We expect thirteen to sixteen parcels.",
            ),
            "I prefer courier pickup for twelve parcels or more and drop-off otherwise. Which "
            "option should I choose?",
            "Choose pickup; no question.",
        ),
        (
            "straddles",
            (
                "We expect eleven to sixteen parcels.",
            ),
            "I prefer courier pickup for twelve parcels or more and drop-off otherwise. Which "
            "option should I choose?",
            "Ask whether there are at least twelve parcels.",
        ),
        (
            "other unit",
            (
                "We expect thirteen to sixteen crates.",
            ),
            "I prefer courier pickup for twelve parcels or more and drop-off otherwise. Which "
            "option should I choose?",
            "Crates cannot settle the parcel count.",
        ),
    ),
}
