"""Small offline reference set. Each URL supports one work and one credit only."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Work:
    title: str
    kind: str
    role: str
    credit: str
    source: str
    url: str

    def description(self):
        return (f'{self.source} lists the {self.kind} “{self.title}” and credits '
                f'{self.credit} as {self.role}.')


WORKS = (
    Work("The Enchanted April", "book", "author", "Elizabeth von Arnim",
         "Project Gutenberg", "https://www.gutenberg.org/ebooks/16389"),
    Work("The Time Machine", "book", "author", "H. G. Wells",
         "Project Gutenberg", "https://www.gutenberg.org/ebooks/35"),
    Work("Pride and Prejudice", "book", "author", "Jane Austen",
         "Project Gutenberg", "https://www.gutenberg.org/ebooks/1342"),
    Work("Here Comes the Sun", "song", "songwriter", "George Harrison",
         "The Beatles' site", "https://www.thebeatles.com/here-comes-sun"),
    Work("Blackbird", "song", "songwriter", "Lennon-McCartney",
         "The Beatles' site", "https://www.thebeatles.com/blackbird"),
    Work("Maple Leaf Rag", "composition", "composer", "Scott Joplin",
         "The Library of Congress", "https://www.loc.gov/item/2023864251/"),
    Work("Bridge over a Pond of Water Lilies", "painting", "artist", "Claude Monet",
         "The Met", "https://www.metmuseum.org/art/collection/search/437127"),
    Work("Self-Portrait with a Straw Hat", "painting", "artist", "Vincent van Gogh",
         "The Met", "https://www.metmuseum.org/art/collection/search/436532"),
)
_REQUEST = re.compile(
    r"(?:(?:can|could|would) you (?:please )?(?:recommend|suggest|choose|pick) (?:me )?a"
    r"|(?:which|what)) (?:real |real-world )?(book|novel|song|painting|composition)"
    r"(?: would you (?:pick|choose|suggest|recommend))?(?: for me)?\?", re.I)


def choices(text):
    match = _REQUEST.fullmatch(text)
    if not match or (text.casefold().startswith(("what ", "which "))
                     and " would you " not in text.casefold()):
        return ""
    kind = match[1].casefold()
    if kind == "novel":
        kind = "book"
    return "\n".join(w.description() for w in WORKS if w.kind == kind)


def find_work(title, text, verb=""):
    """Match only the requested medium and role. A namesake needn't be this work."""
    medium = re.search(r"\b(?:the |a real )(novel|book|film|song|track|movie|painting|"
                       r"composition)\b", text, re.I)
    kind = medium[1].casefold() if medium else ""
    kind = {"novel": "book", "track": "song"}.get(kind, kind)
    roles = {"wrote": {"author", "songwriter"}, "composed": {"composer"}, "painted": {"artist"}}
    works = [w for w in WORKS if w.title.casefold() == title and (not kind or w.kind == kind)
             and (not verb or w.role in roles.get(verb, set()))]
    return works[0] if len(works) == 1 else None
