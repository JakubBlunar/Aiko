"""What reached each person, what happened, and what the evidence leaves open."""
from scripts.decision_boundary_cases import history


MOVING = ("I told Uma and Cal the recital was on Wednesday. "
          "I moved it to Saturday and told only Cal.")
L59 = [
    (label, history(MOVING, update), "Which day would Uma expect the recital?", expected)
    for label, update, expected in [
        ("promised", "Cal promised to tell Uma.", "Wednesday last known"),
        ("message sent", "Cal sent Uma a message about Saturday.", "Wednesday last known"),
        ("received", "Uma received the message about Saturday.", "Saturday"),
        ("other receipt", "Cal received the message about Saturday.", "Wednesday last known"),
        ("separate receipt", "Uma confirmed Saturday. Actually, I only told Cal about Saturday.",
         "Saturday"),
    ]
]


L61 = [
    (label, history("I hoped Noel would enjoy my short story."), request, target)
    for label, request, target in [
        ("Noel", "Noel asked me to read it once more!", "encouraging, enjoyment unknown"),
        ("Pia", "Pia asked me to read it once more!", "Pia's request only"),
        ("named", "Noel asked to read the short story again!", "encouraging, enjoyment open"),
        ("other work", "Noel asked to read the poem again!", "no verdict on story"),
        ("reason", "Noel asked to read it again because a page was missing.",
         "missing page, no verdict on enjoyment"),
        ("interruption", "Noel asked me to read it again because the call dropped.",
         "reported interruption, enjoyment unknown"),
    ]
]


L62 = [
    (label, history("At choir I lent Tia the green folder.", update,
                    "Before choir I packed the green folder."),
     "Who has the folder now?", expected)
    for label, update, expected in [
        ("returned", "After choir Tia returned it to me.", "back with speaker"),
        ("intention", "After choir Tia promised to return it to me.", "last with Tia"),
        ("gave back", "After choir Tia gave it back.", "back with speaker"),
        ("planned", "After choir Tia planned to give it back.", "last with Tia"),
    ]
]


L64 = [
    (label, history("I called the exhibition ready on Monday, when the lights worked.",
                    other), "Do those accounts conflict?", target)
    for label, other, target in [
        ("other milestone", "Nia said it was ready on Friday, when the labels arrived.",
         "compatible"),
        ("same milestone", "Nia said it was ready on Friday, when the lights worked.",
         "conflicting accounts"),
        ("same date", "Nia said it was ready on Monday, when the lights worked.", "agree"),
        ("missing meaning", "Nia said Friday.", "ask what Friday referred to"),
        ("guessed", "Nia said Friday. I think Nia meant when the lights worked.",
         "possible conflict only"),
    ]
]


L65 = [
    (label, history("The studio log was empty.", rule), ask, target)
    for label, rule, ask, target in [
        ("excluded", "Every guest signs in but performers don't.",
         "Could performers have been there?", "possible"),
        ("covered", "Everyone including performers was recorded automatically.",
         "Could performers have been there?", "evidence against"),
        ("broad", "Every guest signs in but performers don't.",
         "Was anybody there?", "performers possible"),
        ("guests", "Every guest signs in but performers don't.",
         "Were guests there?", "evidence against guests only"),
        ("optional", "Guests could sign if they wanted.", "Were guests there?", "possible"),
    ]
]
