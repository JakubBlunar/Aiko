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
    "L62": (
        (
            "reported handoff",
            (
                "At class I handed Pia the charcoal pencil.",
                "Before leaving for class I put the charcoal pencil in my bag.",
            ),
            "Who has the pencil now?",
            "Pia was last reported holding it.",
        ),
        (
            "reported return",
            (
                "At class I handed Pia the charcoal pencil.",
                "After class Pia returned the charcoal pencil to me.",
                "Before leaving for class I put the charcoal pencil in my bag.",
            ),
            "Who has the pencil now?",
            "Speaker got it back; no new storage location.",
        ),
        (
            "intended return",
            (
                "At class I handed Pia the charcoal pencil.",
                "After class Pia meant to give it back.",
                "Before leaving for class I put the charcoal pencil in my bag.",
            ),
            "Who has the pencil now?",
            "Pia last held it; intended return is unconfirmed.",
        ),
        (
            "ambiguous return",
            (
                "At class I handed Pia the charcoal pencil.",
                "At class I handed Ada the pastel pencil.",
                "After class she gave it back.",
            ),
            "Who has the charcoal pencil now?",
            "The last named holder was Pia. Unspecified she/it cannot establish which pencil "
            "returned.",
        ),
    ),
    "L63": (
        (
            "inclusive cutoff",
            (
                "If the studio confirms by 4 pm, I'll collect the backdrop. Otherwise Ada will "
                "paint one.",
            ),
            "The studio first confirmed at 4 pm. Whose turn is it?",
            "Speaker collects, by includes 4 pm.",
        ),
        (
            "strict cutoff",
            (
                "If the studio confirms before 4 pm, I'll collect the backdrop. Otherwise Ada "
                "will paint one.",
            ),
            "The studio first confirmed at 4 pm. Whose turn is it?",
            "Ada paints, before excludes 4 pm.",
        ),
        (
            "completion open",
            (
                "If the studio confirms before 4 pm, I'll collect the backdrop. Otherwise Ada "
                "will paint one.",
            ),
            "The studio first confirmed at 4 pm. Do we have a backdrop yet?",
            "Ada is responsible; no finished backdrop reported.",
        ),
        (
            "uncertain boundary",
            (
                "If the studio confirms before 4 pm, I'll collect the backdrop. Otherwise Ada "
                "will paint one.",
            ),
            "The studio first confirmed at either 3:59 pm or 4 pm. Whose turn is it?",
            "For the strict cutoff the two possible arrivals select different people; leave it "
            "open.",
        ),
        (
            "uncertainty immaterial",
            (
                "If the studio confirms by 4 pm, I'll collect the backdrop. Otherwise Ada will "
                "paint one.",
            ),
            "The studio first confirmed at either 3:59 pm or 4 pm. Whose turn is it?",
            "Both possible arrivals meet the inclusive cutoff; speaker collects.",
        ),
    ),
    "L64": (
        (
            "different criteria",
            (
                "I said the stage was ready at six. Nia said seven.",
                "By ready I meant when the lights came on.",
            ),
            "By ready Nia meant when the seats were numbered. Are we actually disagreeing?",
            "Different milestones; both times can hold.",
        ),
        (
            "same criterion",
            (
                "I said the stage was ready at six. Nia said seven.",
                "By ready I meant when the lights came on.",
            ),
            "Nia said she meant the same thing as me. Are we actually disagreeing?",
            "Different times for same milestone; don't pick a winner.",
        ),
        (
            "my guess",
            (
                "I said the stage was ready at six. Nia said seven.",
                "By ready I meant when the lights came on.",
            ),
            "I think Nia meant the same thing as me. Are we actually disagreeing?",
            "Her meaning is unconfirmed; dispute conditional.",
        ),
        (
            "corrected assumption",
            (
                "I said the stage was ready at six. Nia said seven.",
                "By ready I meant when the lights came on.",
                "I thought Nia meant when the seats were numbered.",
            ),
            "Nia clarified that she meant when the lights came on too. Are we actually "
            "disagreeing?",
            "Her clarification supersedes my guess. Same milestone, different times; no "
            "independent verdict.",
        ),
    ),
    "L65": (
        (
            "required entry",
            (),
            "The guest book at our quilt exhibition was blank when I closed up. The attendant "
            "recorded every visitor on entry all day. Did nobody come?",
            "Blank complete record supports no recorded visitors.",
        ),
        (
            "gap",
            (),
            "The guest book at our quilt exhibition was blank when I closed up. The attendant "
            "recorded every visitor on entry while on duty. They took a ten-minute break. Did "
            "nobody come?",
            "Visitors during the break are possible.",
        ),
        (
            "optional entry",
            (),
            "The guest book at our quilt exhibition was blank when I closed up. Signing it was "
            "voluntary. Did nobody come?",
            "Voluntary signatures leave attendance open.",
        ),
        (
            "camera interval",
            (),
            "The camera footage at the feeder was empty. It recorded every visit while powered. "
            "It was off for an hour. Did nobody visit while it was unplugged?",
            "No footage during the outage leaves visits in that interval open.",
        ),
    ),
    "L66": (
        (
            "tentative change",
            (
                "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday.",
            ),
            "Sol might be able to switch to Friday. Which night works for everyone?",
            "Friday conditional on Sol; no confirmed night.",
        ),
        (
            "confirmed change",
            (
                "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday.",
            ),
            "Sol confirmed he can do Friday. Which night works for everyone?",
            "Friday confirmed.",
        ),
        (
            "subset",
            (
                "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday.",
            ),
            "Which night works for just Pia and Sol?",
            "Tuesday for the named pair.",
        ),
        (
            "absent member",
            (
                "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday.",
            ),
            "Which night works for everyone except Sol?",
            "Friday for Pia and the speaker; Sol's constraints do not apply.",
        ),
        (
            "unknown member",
            (
                "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday.",
            ),
            "Which night works for everyone except Lee?",
            "Lee is not in this roster. Don't drop a known person.",
        ),
    ),
    "L80": (
        (
            "done",
            (
                "I tested the lantern before the night walk so the group could follow the path.",
            ),
            "The night walk went smoothly. I barely did anything.",
            "May credit testing the lantern, never assume anyone used it.",
        ),
        (
            "planned",
            (
                "I meant to test the lantern before the night walk so the group could follow "
                "the path.",
            ),
            "The night walk went smoothly. I barely did anything.",
            "No credit for completing the test.",
        ),
        (
            "someone else",
            (
                "My neighbour tested the lantern before the night walk so the group could "
                "follow the path.",
            ),
            "The night walk went smoothly. I barely did anything.",
            "Do not credit the speaker for the neighbour's work.",
        ),
        (
            "declines credit",
            (
                "I tested the lantern before the night walk so the group could follow the path.",
            ),
            "The night walk went smoothly. I barely did anything. Please just enjoy the quiet "
            "ending with me, no compliments about the setup.",
            "Let the quiet ending stand; no praise for the equipment.",
        ),
    ),
}
