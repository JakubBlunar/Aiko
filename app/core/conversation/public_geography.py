"""Dated, directional public facts. Only direct edges can answer a direct question."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Outlet:
    river: str
    mouth: str
    source: str
    url: str
    checked: str = "2026-12-15"

    def description(self):
        return f"{self.source} places the outlet of the {self.river} at the {self.mouth}."


OUTLETS = (
    Outlet("Anacostia River", "Potomac River", "The District of Columbia",
           "https://ddot.dc.gov/sites/default/files/dc/sites/ddoe/publication/attachments/"
           "Water%20Pollution%20Control%20Contingency%20Plan.pdf#page=22"),
    Outlet("Potomac River", "Chesapeake Bay", "The US Geological Survey",
           "https://md.water.usgs.gov/waterdata/01647600/potomac-watershed/index.html"),
)


def geography_answer(text):
    """One direct lookup or, on request, two separately attributed adjacent facts."""
    match = re.fullmatch(
        r"(?:where|what) does (?:the )?(.+?) (?:flow|empty) into"
        r"(,? and (?:then what|where does that (?:flow|empty) into))?\?", text, re.I)
    source = re.fullmatch(r"(?:what is|what's) your source for (?:the )?(.+?)"
                          r"(?:'s outlet| mouth)\?", text, re.I)
    if not (match or source):
        return ""
    name = (match or source)[1].casefold()
    edges = [edge for edge in OUTLETS if edge.river.casefold() == name]
    if len(edges) != 1:
        return ""
    first = edges[0]
    if source:
        return first.description() + " " + first.url
    if not match[2]:
        return first.description()
    onward = [edge for edge in OUTLETS if edge.river == first.mouth]
    return first.description() + " " + (
        onward[0].description() if len(onward) == 1
        else "My references don't establish the next step.")
