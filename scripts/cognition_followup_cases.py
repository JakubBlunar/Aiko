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
    "L60": (
        (
            "repeat finishes",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. Which group averaged more cards per "
            "shift?",
            "Short shifts, 2 vs 1.5 cards per shift.",
        ),
        (
            "successful shifts",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. Which shifts had the higher chance of "
            "making at least one card?",
            "Counts leave both groups' successful-shift shares open.",
        ),
        (
            "unmeasured hours",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. Which group averaged more cards per "
            "hour?",
            "Hours worked missing; no hourly winner.",
        ),
        (
            "measured hours",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. The short shifts took 8 hours in "
            "total. The long shifts took 24 hours in total. Which group averaged more cards per "
            "hour?",
            "Short shifts, 1 vs 0.5 cards per hour, using elapsed hours.",
        ),
        (
            "one duration",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. The short shifts took 8 hours in "
            "total. Which group averaged more cards per hour?",
            "Short shifts yielded one card per hour; long-shift total hours unknown.",
        ),
        (
            "per shift duration",
            (
                "In four short shifts I made eight cards.",
            ),
            "Over eight long shifts I made twelve cards. Each short shift took two hours. Each "
            "long shift took three hours. Which group averaged more cards per hour?",
            "Total hours 8 and 24, 1 vs 0.5 cards per hour; do not treat two or three as group "
            "totals.",
        ),
    ),
    "L61": (
        (
            "opportunity",
            (
                "I reserved a rehearsal room so we could practise the duet.",
            ),
            "The room booking came through!",
            "The booking gives them a chance to practise; no completed duet.",
        ),
        (
            "fulfilled",
            (
                "I reserved a rehearsal room so we could practise the duet.",
            ),
            "The room booking came through and we played the whole duet!",
            "Recognize the reported performance.",
        ),
        (
            "missed",
            (
                "I reserved a rehearsal room so we could practise the duet.",
            ),
            "The room booking came through but we never got to practise.",
            "Recognize the missed purpose.",
        ),
    ),
}
