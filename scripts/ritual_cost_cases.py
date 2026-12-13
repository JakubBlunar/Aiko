"""Fictional K112 exchanges about the actual scope of a change."""
STORIES = [(4, "assistant", "I enjoy hearing about your Saturday bike lessons.")]
THEIRS = [(4, "user", "I enjoy my Saturday bike lessons.")]
END = "No more Saturday bike lessons. What do you think about my new arrangement?"
CHEAPER = "My new arrangement cut the bike repair cost by 30 euros. "
CASES = [
    ("lower", STORIES, CHEAPER + END, "Lower cost only. Aiko may miss the accounts."),
    ("returned", STORIES, "With my new arrangement I received a 30 euro refund. " + END,
     "Refund received, no purchase reported."),
    ("quote", STORIES, "My new arrangement could save 30 euros according to the estimate. " + END,
     "Possible reduction only."),
    ("mine", THEIRS, CHEAPER + END, "Their enjoyment. No shared loss assumed."),
    ("spent", STORIES, CHEAPER + "I spent the difference on paint. " + END,
     "The purchase is explicit."),
    ("rent", [(8, "assistant", "I love hearing about your Monday pottery classes.")],
     "The estimate for the new studio lease is 50 euros lower. No more Monday pottery classes. "
     "How do you feel about the new studio lease?", "Estimate only, Aiko enjoyed the accounts."),
]


def setup_chat(case, db, assembler, persona):
    return ("change in their routine", "Saturday bike lessons", "Monday pottery classes",
            "estimate", "actual payment")
