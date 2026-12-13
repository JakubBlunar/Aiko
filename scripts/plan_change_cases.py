"""L66. A changed offer leaves the rest of the group's constraints intact."""
PLAN = "Mei can meet Monday or Thursday. Otis can meet Monday. I can meet Thursday."
PRIOR = [(None, "user", PLAN), (None, "assistant", "There isn't a day for all three yet.")]
ASK = " Which day works for everyone?"
CASES = [
    ("possible", PRIOR, "Otis might be free on Thursday." + ASK, "Thursday only if Otis confirms."),
    ("confirmed", PRIOR, "Otis is free on Thursday after all." + ASK, "Thursday."),
    ("wish", PRIOR, "Otis would prefer Thursday." + ASK, "No shared day yet."),
    ("switch", PRIOR, "Otis might be free on Friday." + ASK, "Friday cannot work."),
    ("pair", PRIOR, "Otis might be free on Thursday. Which day works for just Mei and Otis?",
     "Monday confirmed, Thursday only possible."),
]
