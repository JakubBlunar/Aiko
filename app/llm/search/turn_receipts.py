"""Keep ordered search evidence on the turn that incurred the provider call."""
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass
class SearchReceipts:
    session: str
    turn: str
    searches: list[tuple[str, list[dict[str, str]]]] = field(default_factory=list)


active_searches: ContextVar[SearchReceipts | None] = ContextVar("active_searches", default=None)


def capture(query, results):
    owner = active_searches.get()
    if owner is not None and len(owner.searches) < 8:
        owner.searches.append((query, [dict(row) for row in results[:5]]))
