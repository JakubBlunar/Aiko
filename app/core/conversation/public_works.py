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
    creator_key: str = ""
    checked: str = "2026-12-15"

    def shares_credit(self, other):
        # Curated identities only. Two people can have the same display name.
        return bool(self.creator_key and self.creator_key == other.creator_key
                    and self.role == other.role)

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
         "The Library of Congress", "https://www.loc.gov/item/2023864251/", "joplin"),
    Work("Bridge over a Pond of Water Lilies", "painting", "artist", "Claude Monet",
         "The Met", "https://www.metmuseum.org/art/collection/search/437127", "monet"),
    Work("Self-Portrait with a Straw Hat", "painting", "artist", "Vincent van Gogh",
         "The Met", "https://www.metmuseum.org/art/collection/search/436532"),
    Work("The Entertainer", "composition", "composer", "Scott Joplin",
         "The Library of Congress", "https://www.loc.gov/item/2023864238/", "joplin"),
    Work("Garden at Sainte-Adresse", "painting", "artist", "Claude Monet",
         "The Met", "https://www.metmuseum.org/art/collection/search/437133", "monet"),
    Work("Modern Times", "film", "director", "Charles Chaplin",
         "Criterion", "https://www.criterion.com/films/27526-modern-times"),
    Work("My Neighbor Totoro", "anime", "director", "Hayao Miyazaki",
         "GKIDS", "https://gkids.com/films/my-neighbor-totoro/", "miyazaki"),
    Work("Spirited Away", "anime", "director", "Hayao Miyazaki",
         "GKIDS", "https://gkids.com/films/spirited-away/", "miyazaki"),
)
_REQUEST = re.compile(
    r"(?:(?:can|could|would) you (?:please )?(?:recommend|suggest|choose|pick) (?:me )?an?"
    r"|(?:which|what)) (?:real |real-world )?(book|novel|song|painting|composition|"
    r"anime(?: film)?|movie|film)"
    r"(?: would you (?:pick|choose|suggest|recommend))?(?: for me)?\?", re.I)


def medium(kind):
    return {"novel": "book", "track": "song", "movie": "film",
            "artwork": "painting", "anime film": "anime"}.get(kind, kind)


def _matches(kind, work):
    kind = medium(kind)
    return not kind or work.kind == kind or (kind == "film" and work.kind == "anime")


def request_kind(text):
    match = _REQUEST.fullmatch(text)
    if not match or (text.casefold().startswith(("what ", "which "))
                     and " would you " not in text.casefold()):
        return ""
    return medium(match[1].casefold())


def candidates(text):
    kind = request_kind(text)
    return tuple(w for w in WORKS if _matches(kind, w)) if kind else ()


def choices(text):
    return "\n".join(w.description() for w in candidates(text))


def find_work(title, text, verb=""):
    """Match only the requested medium and role. A namesake needn't be this work."""
    medium = re.search(r"\b(?:the |an? real )(novel|book|film|song|track|movie|painting|"
                       r"anime|composition)\b", text, re.I)
    kind = medium[1].casefold() if medium else ""
    roles = {"wrote": {"author", "songwriter"}, "composed": {"composer"}, "painted": {"artist"},
             "directed": {"director"}}
    works = [w for w in WORKS if w.title.casefold() == title and _matches(kind, w)
             and (not verb or w.role in roles.get(verb, set()))]
    return works[0] if len(works) == 1 else None


def another_credit(original, kind="", *, exclude=()):
    """Only curated identities in the same role can link different catalogue works."""
    return next((w for w in WORKS if w != original and w not in exclude
                 and _matches(kind, w) and w.shares_credit(original)), None)


def shared_credit(text):
    match = re.fullmatch(
        r"(?:what|which) other (anime|film|movie|composition|song|painting|book) "
        r"(?:has|shares) the same (director|composer|songwriter|artist|author) as (.+?)\?",
        text, re.I)
    if not match:
        return ""
    kind, role, title = (part.casefold() for part in match.groups())
    original = find_work(title, text)
    if not original or original.role != role:
        return ""
    other = another_credit(original, kind)
    if not other:
        return "I don't have another matching credit in my catalogue."
    if other.source == original.source:
        return (f"{other.title}. {other.source} credits {original.credit} as {role} "
                "on both works.")
    return (f"{other.title}. {other.source} credits {original.credit} as {role} on that one, "
            f"and {original.source} gives the same credit for {original.title}.")
