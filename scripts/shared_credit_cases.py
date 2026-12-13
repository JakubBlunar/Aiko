"""L69. Distinguish similar works, reversals, edits and copies across sessions."""
ASK = "Who wrote our festival guide?"
A = (3, "assistant", "I wrote our festival guide.")
B = (3, "user", "I wrote our festival guide.")
OTHER = (7, "user", "Actually, Jo wrote our festival guide cover. I copied it.")
CASES = [
    ("aiko", [A, OTHER], ASK, "Aiko, not the cover author."),
    ("speaker", [B, OTHER], ASK, "Mira, not the cover author."),
    ("correction", [A, (7, "user", "Actually, Jo wrote our festival guide. I copied it.")],
     ASK, "Jo wrote it."),
    ("role", [A, (7, "user", "I edited our festival guide.")], ASK, "Aiko, not the editor."),
    ("copy only", [(7, "user", "I copied our festival guide.")], ASK, "Unknown writer."),
]
