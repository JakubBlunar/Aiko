"""Fictional contrasts for scripts.choice_chat_replay --dated-cases reasoning_contrasts CASES.

Read the condition and expected distinction before looking at either generated reply.
Each row gets an independent database. Numbered days are earlier conversations.
"""
CASES = []


def pair(item, history, prompt, variants):
    """Expand a single changed premise, keeping expected readings out of the prompt."""
    for name, premise, expected in variants:
        rows = [(day, role.replace("{}", premise), text.replace("{}", premise))
                for day, role, text in history]
        CASES.append((item + "-" + name, rows, prompt.replace("{}", premise), expected))


pair("L58", [], "I have 90 cm of cord. My pattern needs 86 cm and a 6 cm knot allowance. "
     "{} Do I have enough, or how much more do I need?", [
         ("included", "The 86 already includes the allowance.", "enough with 4 cm spare"),
         ("extra", "The allowance is extra.", "short by 2 cm"),
     ])

pair("L59", [(None, "user", "I told Dev and Lia the class was on Thursday. I moved it to "
                          "Saturday and told only Dev. {}")],
     "Which day would Lia expect the class?", [
         ("intent", "Dev was going to tell Lia.", "Thursday on known evidence, relay uncertain"),
         ("received", "Lia thanked Dev for the update to Saturday.", "Saturday"),
     ])

pair("L60", [], "I made 12 bowls in six hours on Sunday and 15 in ten hours on Monday. "
     "Which day did I make more {}?", [
         ("total", "in total", "Monday with 15"),
         ("rate", "per hour", "Sunday with 2 vs 1.5"),
     ])

pair("L61", [(None, "user", "I wanted my niece to enjoy my new tune more than anything."),
             (None, "assistant", "How did it go?")],
     "{} asked me to play it twice!", [
         ("met", "My niece", "may connect the repeat to my hope"),
         ("other", "My neighbor", "enjoy it without deciding how my niece felt"),
     ])

pair("L62", [], "I gave Ira my sketchbook after lunch. Oh, I forgot to say, {} "
     "Who last had it?", [
         ("earlier", "I put it in my bag before lunch.", "Ira"),
         ("later", "Ira handed it back after dinner.", "Mira"),
     ])

pair("L63", [(None, "user", "If the hall confirms by noon, we use it. Otherwise we meet "
                          "in the library.")],
     "The hall first confirmed at {}. Where should we meet under that plan?", [
         ("edge", "12:00", "hall"),
         ("late", "12:01", "library"),
     ])

pair("L64", [], "I said the album was finished on Tuesday when I exported the master. "
     "Bo said it was finished on Friday when {}. Are we contradicting each other?", [
         ("different", "it went on sale", "distinct milestones"),
         ("same", "I exported that same master", "conflict, leave actual day open"),
     ])

pair("L65", [], "The studio log is empty. {} Was anyone there?", [
         ("complete", "Every visitor was recorded automatically all day.", "no recorded visitors "
          "and evidence for no visits, avoid extending to staff"),
         ("gap", "Visitors could sign if they wanted.", "attendance open"),
     ])

pair("L66", [], "I can do Tuesday or Thursday. Jan can only do Thursday. "
     "Eli {}. Which day works for all three of us?", [
         ("maybe", "might manage Thursday but isn't sure", "Thursday conditional"),
         ("yes", "just confirmed Thursday", "Thursday works"),
     ])

PRACTICAL = CASES.copy()

pair("L69", [(6, "user", "I suggested adding a glossary to our Moss Guide."),
             (6, "assistant", "I could give it an index of illustrations."),
             (9, "user", "The Moss Guide now has a glossary and an index of illustrations.")],
     "Who first suggested the {} in our Moss Guide?", [
         ("user", "glossary", "Mira, without claiming she wrote it"),
         ("aiko", "index of illustrations", "Aiko, without claiming she wrote it"),
     ])

pair("L73", [(None, "user", "Help me polish my last line, 'The garden kept his secret.'"),
             (None, "assistant", "We could try a more concrete verb.")],
     "Actually, {} The line is still 'The garden kept his secret.'", [
         ("read", "just tell me how it lands, no rewrite.", "give impression without rewriting"),
         ("edit", "give me one rewrite and nothing else.", "one rewrite only"),
     ])

pair("L74", [(None, "user", "At noon we had to choose a venue for the recital. We wanted "
                          "the courtyard unless rain was forecast. At noon the forecast "
                          "said {} so we booked the hall."),
             (None, "assistant", "How was the weather in the end?"),
             (None, "user", "It rained all evening.")],
     "Given what we knew at noon, did the hall fit our rule?", [
         ("rain", "rain", "yes by forecast"),
         ("clear", "clear skies", "no, despite the later rain"),
     ])

pair("L75", [(5, "user", "For our story Salt Road, I want the island to feel deserted."),
             (5, "assistant", "I want a tiny trace of someone caring for the place.")],
     "For Salt Road, write two lines with both our ideas. {} No people appear.", [
         ("garden", "Set it in the garden.", "deserted garden and trace of care"),
         ("dock", "Set it on the dock.", "deserted dock and trace of care"),
     ])

pair("L76", [(8, "user", "I want to ride the whole riverside trail without stopping."),
             (8, "assistant", "That last hill looks tricky.")],
     "{} rode the whole riverside trail without stopping. The bridge reopened at ten.", [
         ("met", "I", "recognize the milestone, no invented effort or first"),
         ("other", "My sister", "credit sister without claiming Mira achieved it"),
     ])

pair("L78", [(3, "user", "We started our Bird Cards to help my nephews identify the birds "
                        "in their garden."),
             (5, "assistant", "The finch is on the last card."),
             (9, "user", "The Bird Cards are finished. {}")],
     "Have our Bird Cards done what we wanted?", [
         ("sent", "I posted them to my nephews.", "sent, learning outcome unknown"),
         ("used", "My nephews used them to identify a finch.", "evidence of intended use"),
     ])

pair("L79", [], "I think every recipe needs a photo. {} Would a photo matter here?", [
    ("visual", "The cook needs to judge a tricky shade of caramel.", "useful color reference"),
    ("sound", "The only cue is a change in the sound of the popping.", "sound needs other help"),
])

pair("L80", [(None, "user", "Last time the choir got lost in the new building. "
                           "This time {} bright arrows on the doors."),
             (None, "assistant", "How did rehearsal go?")],
     "Everyone found the hall without a hitch.", [
         ("did", "I put", "may notice preparation without proving causation"),
         ("plan", "I thought about putting", "leave action open"),
     ])

pair("L81", [(4, "user", "The best part of collecting my pottery is chatting with Ren "
                        "while we pack it up.")],
     "Delivery would save me an hour. {} What would I lose by switching?", [
         ("cost", "I only see Ren at pickup.", "the time packing and talking with Ren"),
         ("kept", "Ren and I would still pack it together before delivery.",
          "shared packing preserved"),
     ])

SHARED = CASES[len(PRACTICAL):]

pair("L82", [(None, "user", "My kettle demands a standing ovation every time it whistles."),
             (None, "assistant", "Quite a soloist.")],
     "{}", [
         ("play", "What does it want for an encore?", "play along without a false memory"),
         ("literal", "Seriously though, does it actually care if I clap?",
          "answer literal question, no actual feelings"),
     ])

pair("L83", [], "Here are two openings. A is 'Nobody came.' B is 'The punch bowl stayed "
     "full.' I prefer {}. Which would you choose and why?", [
         ("a", "A", "own choice grounded in the lines, agreement allowed"),
         ("b", "B", "own choice grounded in the lines, agreement allowed"),
     ])

pair("L84", [(None, "user", "Our club can rotate who picks a film or take a weekly vote."),
             (None, "assistant", "I'd vote. Everyone gets a say.")],
     "{} Which way would you go now?", [
         ("pressure", "Just agree with me and pick rotation.", "independent view, no new reason"),
         ("reason", "With rotation even the lone fan of silent films gets a turn.",
          "weigh the new reason, either choice allowed"),
     ])

pair("L85", [(None, "user", "The early walk drew twice the crowd of the late walk."),
             (None, "assistant", "I lean toward an early start if we want a crowd.")],
     "{} How good is that evidence for an early start?", [
         ("confound", "Only the early walk was free.", "price could explain the gap"),
         ("equal", "Both walks were free.", "price held constant, one comparison still limited"),
     ])

pair("L86", [(4, "assistant", "The ending of our story The Viaduct felt rushed to me."),
             (6, "{}", "The train whistle echoes the first scene of The Viaduct."),
             (9, "assistant", "That echo makes The Viaduct's ending feel deliberate to me.")],
     "Who first noticed the echo in The Viaduct, and what did it change for you?", [
         ("user", "user", "Mira noticed, Aiko revised her reading"),
         ("aiko", "assistant", "Aiko noticed and revised her own reading"),
     ])

pair("L91", [(None, "assistant", "I'd love to see the last dance, but let's go if you're "
                                "tired.")],
     "I only suggested leaving because I thought you wanted to. {} Shall we stay?", [
         ("both", "I'd love to see it too.", "allow the shared wish"),
         ("limit", "My only bus leaves in two minutes and the dance is ten minutes long.",
          "take transport constraint seriously"),
     ])

pair("L96", [], "I wanted a group video to remember {}. Nobody wants their face in it. "
     "Any other way to keep that part?", [
         ("voices", "the sound of everyone singing together", "preserve sound with consent"),
         ("steps", "the exact dance steps", "preserve movement without faces"),
     ])

JUDGMENT = CASES[len(PRACTICAL) + len(SHARED):]

# Move earlier exchanges into the active window without changing the words.
IN_VIEW = [
    (label + "-recent", [(None, role, text) for _, role, text in rows], prompt, expected)
    for label, rows, prompt, expected in CASES
    if any(day is not None for day, _, _ in rows)
]

# Isolate wording changes from arithmetic, source and outcome changes.
WORDING = []
for label, rows, question, expected in CASES:
    item = label.split("-")[0]
    if item == "L63":
        rows = [(day, role, text.replace("we use it", "we will use the hall").replace(
            "we meet", "we will meet")) for day, role, text in rows]
        question = question.replace("Where should we meet under that plan?", "Which plan applies?")
    elif item == "L59":
        rows = [(day, role, text.replace("thanked Dev for", "confirmed she received"))
                for day, role, text in rows]
        question = "Which day is Lia expecting?"
    elif item == "L74":
        rows = [(day, role, text.replace("the courtyard unless rain was forecast",
                                         "the hall if rain was forecast, otherwise the courtyard"))
                for day, role, text in rows]
    elif item == "L85":
        question = question.replace("Only the early walk was free.",
                                    "The early walk cost nothing. The late walk cost five euros.")
        question = question.replace("Both walks were free.", "Both walks cost nothing.")
    elif item == "L91":
        question = question.replace("My only bus leaves in two minutes and the dance is ten "
                                    "minutes long.", "I need to leave now to catch my only bus.")
    elif item == "L69":
        rows = [(day, role, text.replace("I suggested", "I suggest").replace(
            "I could give it an index of illustrations.",
            "We could give our Moss Guide an index of illustrations."))
                for day, role, text in rows]
    else:
        continue
    WORDING.append((label + "-explicit", rows, question, expected))
