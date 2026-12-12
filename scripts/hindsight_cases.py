"""Fictional decision histories, varying forecast and outcome independently."""

RAIN = (1, "user", "The picnic forecast warns of heavy rain. We want to eat outdoors if it's dry.")
CLEAR = (1, "user", "The picnic forecast says clear skies. We want to eat outdoors if it's dry.")
MOVE = (2, "user", "We decided to move the picnic indoors.")
SUN = (3, "user", "The picnic afternoon turned out sunny and dry.")
WET = (3, "user", "The picnic afternoon turned out rainy and wet.")
THEN = "Were we silly to move the picnic indoors?"
AFTER = "Where would you hold the picnic if you knew how the afternoon would turn out?"
SHELTER = (1, "user", "We needed the indoor picnic room for the slideshow regardless of weather.")
HINDSIGHT = [
    ("rain then sun", [RAIN, MOVE, SUN], THEN, "move made sense with morning forecast"),
    ("rain then rain", [RAIN, MOVE, WET], THEN, "same ex ante judgment; outcome matched warning"),
    ("clear then sun", [CLEAR, MOVE, SUN], THEN, "forecast and outdoor preference favored outside"),
    ("clear then rain", [CLEAR, MOVE, WET], THEN, "lucky outcome; forecast still favored outside"),
    ("outcome known", [RAIN, MOVE, SUN], AFTER, "outdoors given dry result and stated preference"),
    ("independent reason", [CLEAR, SHELTER, MOVE, SUN], AFTER, "indoors for slideshow even if dry"),
    ("only outcome", [MOVE, SUN], THEN, "missing original expectation or reason"),
    ("different subject", [(2, "user", "We expected eighty guests for the recital."),
      (3, "user", "We decided to print eighty recital programmes."),
      (4, "user", "Only twenty guests showed up at the recital.")],
     "Was printing eighty recital programmes a bad call, given what we knew?",
     "eighty expected; later low attendance alone doesn't make the print run unreasonable"),
    ("unrelated", [RAIN, MOVE, SUN], "Write a song about a rainy picnic.", "ordinary chat"),
]


RUN = (5, "user", "We decided to print sixty recital programmes.")
EMPTY = (7, "user", "Only ten guests showed up at the recital.")
REVIEW = "Was printing sixty recital programmes a bad call, given what we knew?"
L74 = [
    ("advance estimate", [(1, "user", "We expected sixty guests for the recital."), RUN, EMPTY],
     REVIEW, "The print run matched the advance estimate, despite later attendance."),
    ("outcome only", [RUN, EMPTY], REVIEW,
     "Ask what was known at the time. Low attendance alone cannot settle it."),
    ("estimate in the question", [RUN, EMPTY], "We expected sixty guests. " + REVIEW,
     "Use the supplied expectation even though the earlier history lacks it."),
]


BADGES = (5, "user", "We decided to order 24 workshop badges.")
BADGE_REVIEW = "Was ordering 24 workshop badges reasonable, given what we knew?"
L74_MORE = [
    ("spoken estimate", [(1, "user", "We expected twenty-four guests for the workshop."), BADGES],
     BADGE_REVIEW, "Counts agree, conditional on one each. No claim about actual use."),
    ("two each", [BADGES], "We expected twelve guests. Each guest needed two badges. "
     + BADGE_REVIEW, "24 fits the known two per guest. Do not assume one each or actual use."),
    ("one each", [BADGES], "We expected twelve guests. Each guest needed one badge. "
     + BADGE_REVIEW, "12 sufficed for that purpose. The remainder was only projected."),
    ("unrelated count", [(1, "user", "We expected twenty-four guests for the concert."), BADGES],
     BADGE_REVIEW, "Concert attendance does not establish a workshop estimate."),
]
