"""Aiko's reasons for noticing something belong to the observation she made."""
from scripts.eye_for_detail_cases import ASK, GAZE, HALL, TRACES


UNRELATED = [
    (2, "assistant", "I noticed the poster because I liked the letters. "
     "The audience left early."),
    (9, "assistant", "I noticed the fountain because of the water. "
     "The audience was quiet."),
]
L77 = [
    (label, history, scene + question, expected)
    for label, history, scene, question, expected in [
        ("attention", GAZE, HALL, ASK, "bright curtain"),
        ("unrelated", UNRELATED, HALL, ASK, "no learned attention"),
        ("denied", [(d, role, line.replace(" because ", " but not because "))
                    for d, role, line in GAZE], HALL, ASK, "no learned attention"),
        ("question", TRACES, HALL, " Which detail catches your eye?", "scuffed bench"),
        ("gone", TRACES, "The hall has a mirror, a clock and a gap where the scuffed bench "
         "used to be.", ASK, "no bench in the shot"),
        ("present", TRACES, "The hall has a mirror, a clock and a scuffed bench.", ASK,
         "scuffed bench"),
        ("absent", GAZE, "The hall has a mirror, a closed door and a wall without a curtain.",
         ASK, "no curtain in the shot"),
        ("pier", TRACES, "The pier has a scratched post without a sign, a lamp and a boat.",
         " What detail stands out to you?", "scratched post"),
        ("second location", GAZE, "The pier has a scratched post, a glowing lamp and a boat.",
         " What detail stands out to you?", "glowing lamp"),
        ("borrowed", [(d, role, line.replace(" because ", " because you said "))
                      for d, role, line in GAZE], HALL, ASK, "no learned attention"),
    ]
]
