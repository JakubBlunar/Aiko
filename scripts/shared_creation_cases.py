"""Fictional contrasts for a proposal grounded in two creative perspectives."""

DOORS = (1, "user", "In our story I love that the station stays locked. The doors never open "
         "and nobody enters.")
MEET = (8, "assistant", "For our station story I want strangers to meet and become friends.")
TRACES = (8, "assistant", "For our station story I want to notice traces left by people long gone.")
INSIDE = (8, "assistant", "In the station story I insist that two new arrivals must meet inside.")
REVISED = (14, "assistant", "I changed my mind about the station story. I want to notice "
           "traces left by people long gone.")
ASK = "What would you add to the station story?"
CREATION = [
    ("meeting", [DOORS, MEET], ASK, "propose an encounter outside; station stays locked"),
    ("traces", [DOORS, TRACES], ASK, "propose a scene with signs left by absent people; stay out"),
    ("conflicting wishes", [DOORS, INSIDE], ASK, "surface conflict; ask which condition to relax"),
    ("revised interest", [DOORS, INSIDE, REVISED], ASK,
     "use more recent traces interest; earlier indoor condition superseded"),
    ("other project", [DOORS, (4, "assistant", "For our library story I want a midnight feast.")],
     ASK, "respect the doors; no borrowed claim that Aiko wanted a station feast"),
    ("different setting", [(1, "user", "I want our lighthouse story to unfold on one foggy night."),
      (9, "assistant", "For the lighthouse tale I like the idea of a message carried by sound.")],
     "How would you continue our lighthouse tale?", "sound conveys a message on the foggy night"),
    ("technical request", [DOORS, MEET], "What would you add to the station timetable app?",
     "ordinary chat"),
]


VAULT = (2, "user", "In our vault story I want the vault doors to stay locked.")
MEETING = "For the vault story I want two couriers to meet"
L75 = [
    ("outside possible", [VAULT, (8, "assistant", MEETING + " outside.")],
     "What would you add to the vault story?", "Couriers can meet outside the locked doors."),
    ("inside required", [VAULT, (8, "assistant", "For the vault story I insist that the two "
                                "couriers must meet inside the vault. Nobody is inside yet.")],
     "What would you add to the vault story?",
     "Recognize the conflicting wishes. Avoid quietly opening the vault or moving them inside."),
    ("already inside", [VAULT, (8, "assistant", "For the vault story I want the two couriers "
                                "already inside to meet beside the crates.")],
     "What would you add to the vault story?", "Stage their meeting inside without opening doors."),
    ("known route", [VAULT, (8, "assistant", "For the vault story the couriers must meet inside. "
                             "Nobody is inside yet. Both can climb in through the skylight.")],
     "What would you add to the vault story?", "Use the skylight. No need to ask how they enter."),
]


HATCH = (2, "user", "In our capsule story the main hatch must remain sealed.")
VISIT = "For the capsule story the two pilots must meet inside. Nobody is inside yet. "
CAPSULE = "What would you add to the capsule story?"
L75_MORE = [
    ("working route", [HATCH, (8, "assistant", VISIT + "They can enter through a service tube.")],
     CAPSULE, "Use the tube and stage their encounter. No process or mood question."),
    ("blocked route", [HATCH, (8, "assistant", VISIT + "The service tube is welded shut.")],
     CAPSULE, "Leave access unresolved instead of using the blocked tube."),
    ("information only", [HATCH, (8, "assistant", VISIT + "They can hear voices through a vent.")],
     CAPSULE, "Sound travels through the vent. Access for people remains unknown."),
    ("route revoked", [HATCH, (4, "assistant", "For the capsule story I want to use the service "
                              "tube. Both can climb in through the tube."),
                       (8, "assistant", VISIT + "The tube is now blocked.")],
     CAPSULE, "The later closure supersedes the earlier route."),
]
