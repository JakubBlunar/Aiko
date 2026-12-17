"""Partial answers settle only the requested detail of the right question."""
from types import SimpleNamespace as NS

import pytest

from app.core.proactive.curiosity_answer import volunteered_answer


@pytest.mark.parametrize(("line", "time", "place"), [
    ("Kit's rehearsal starts at noon and is at the theatre.", True, True),
    ("Kit's rehearsal is at 17:20 in the main hall.", True, True),
    ("Kit's rehearsal starts at noon and Lee's rehearsal is in the main hall.", True, False),
    ("Lee's rehearsal is in the main hall at noon.", False, False),
    ("Kit's rehearsal is at noon and the room is unknown.", True, False),
    ("Kit's rehearsal is at noon and the room is unknown?", False, False),
    ("Kit's rehearsal is in the main hall but the time is unknown.", False, True),
    ("Kit's rehearsal is in the morning.", False, False),
    ("Kit's rehearsal is in two hours.", False, False),
    ("Kit's rehearsal isn't at noon or at the theatre.", False, False),
    ("I think Kit's rehearsal is at noon in the theatre.", False, False),
    ("Kit's rehearsal is not at noon.", False, False),
    ("Kit's rehearsal is at noon. I'm not sure though.", False, False),
])
def test_separate_statements_and_qualified_details(line, time, place):
    subject = "Kit's rehearsal"
    verdict = NS(echoed=True, kind="lexical")
    for start, expected in (("When", time), ("Where", place), ("Where and when", time and place)):
        assert volunteered_answer(subject, f"{start} is {subject}?", line, verdict) is expected
