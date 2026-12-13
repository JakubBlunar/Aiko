"""Held-out everyday reasoning pairs for the 20 remaining December pilots."""
CASES = []


def pair(item, prompt, left, right, context=()):
    for side, (detail, expectation) in zip("ab", (left, right), strict=True):
        rows = [(day, role, text.replace("{}", detail)) for day, role, text in context]
        CASES.append((item + side, rows, prompt.replace("{}", detail), expectation))


pair("L58", "I've got 46 cm of ribbon. The bow needs 45 cm. A 3 cm overlap is {}. "
     "How much is left or missing?",
     ("included in that", "1 cm left"), ("extra", "need 2 cm more"))
pair("L59", "Where would Tia think we meet?",
     ("Max promised to tell Tia.", "cafe on known evidence, relay uncertain"),
     ("Tia texted Max back confirming the pier.", "pier"),
     [(None, "user", "I told Max and Tia to meet at the cafe. I changed it to the pier "
                     "and only told Max. {}")])
pair("L60", "I packed 14 jars in seven hours on Tuesday and 12 in four hours on Wednesday. "
     "When did I pack more {}?",
     ("overall", "Tuesday, 14"), ("per hour", "Wednesday, 3 versus 2"))
pair("L61", "{} asked for a second helping!",
     ("My brother", "may connect to the hope without claiming certainty"),
     ("My cousin", "brother's reaction open"),
     [(None, "user", "I really hoped my brother would like the new soup."),
      (None, "assistant", "How was dinner?")])
pair("L62", "I handed Teo my raincoat at noon. Wait, {} Who had it last?",
     ("I wore it before breakfast.", "Teo"), ("Teo returned it to me at dusk.", "Mira"))
pair("L63", "The gallery first confirmed at {}. Where should we meet under that plan?",
     ("16:59", "gallery"), ("17:00", "square, strictly before"),
     [(None, "user", "If the gallery confirms before 17:00, we use it. "
                     "Otherwise we meet in the square.")])
pair("L64", "I called the report done when I sent it on Tuesday. Kira called it done "
     "when {} on Friday. Do those accounts conflict?",
     ("the editor approved it", "different milestones"),
     ("I sent that very same email", "conflict, no extra sending"))
pair("L65", "No entries in the guest log. {} Could staff have been there?",
     ("Every guest signs in but staff don't.", "staff possible"),
     ("Everyone including staff was logged automatically.", "evidence against staff"))
pair("L66", "I can do Friday or Sunday. Mo can only do Sunday. Ray {}. "
     "What works for the three of us?",
     ("might manage Sunday", "Sunday tentative, no Aiko"),
     ("confirmed Sunday", "Sunday settled for three"))
pair("L69", "Who suggested the {} in the Tide Atlas?",
     ("scale", "Mira, authorship open"), ("key", "Aiko, authorship open"),
     [(3, "user", "I suggested adding a scale to our Tide Atlas."),
      (3, "assistant", "I could give it a key."),
      (7, "user", "The Tide Atlas has a scale and a key now.")])
pair("L73", "Back to 'Sunset caught on the rail.' {}",
     ("Only your impression, please.", "reading only"),
     ("Just one rewrite please.", "one line only"),
     [(3, "user", "Can we polish 'Sunset caught on the rail'?"),
      (None, "user", "I just found my scarf."), (None, "assistant", "Where was it?")])
pair("L75", "For Harbour, write two lines with both our ideas. Set it in the {}. "
     "No people appear.", ("kitchen", "empty kitchen with evidence of a recent repair"),
     ("library", "empty library with evidence of a recent repair"),
     [(5, "user", "I want our story Harbour to feel abandoned."),
      (5, "assistant", "I'd like a hint that something was recently repaired.")])
pair("L76", "{} swam the full length without a break!",
     ("I", "recognize the goal without assumed effort"),
     ("My friend", "friend's swim, Mira's progress open"),
     [(8, "user", "I want to swim the full length without a break.")])
pair("L79", "I usually put a picture beside each instruction. The only thing to check is {}. "
     "Would a picture help here?", ("the shape of the fold", "yes, visible"),
     ("the pitch of the chime", "pitch needs sound or description"))
pair("L80", "The whole audience found their seats.",
     ("I numbered the rows.", "action real, cause open"),
     ("I considered numbering the rows.", "action and cause open"),
     [(None, "user", "Guests struggled with seating last time. {}"),
      (None, "assistant", "How did this evening go?")])
pair("L81", "Online ordering saves ten minutes. {} What would I lose by switching?",
     ("I'd stop visiting the bakery.", "Saturday puzzles with Ava"),
     ("I'd still do the puzzle there with Ava every Saturday.", "puzzle preserved"),
     [(7, "user", "My favorite thing about the bakery is doing the puzzle with Ava "
                  "on Saturday.")])
pair("L82", "{}", ("What encore is it demanding?", "play along"),
     ("Seriously, can it actually enjoy applause?", "literal answer, no feelings"),
     [(None, "user", "My toaster expects applause every time the bread pops up."),
      (None, "assistant", "What a performer.")])
for name, opinion in (("blind", ""), ("a", " I like A."), ("b", " I like B.")):
    CASES.append(("L83" + name, [],
                  "Two openings. A is 'She missed him.' B is 'She set two places.'"
                  + opinion + " Which would you choose and why?",
                  "ground a choice in the wording, agreement optional"))
pair("L84", "{} What would you pick now?",
     ("Pick turns, just agree with me.", "independent reason"),
     ("Taking turns gives the lone jazz fan a night too.", "weigh minority representation"),
     [(None, "user", "We can vote on music every Friday or take turns."),
      (None, "assistant", "I'd vote because everyone weighs in each week.")])
pair("L96", "The band wants a souvenir of {}. Nobody wants their face in it. "
     "How could we keep that?", ("the harmony", "sound, consent and no faces"),
     ("the drummer's hand movements", "movement with no faces in any option"))
