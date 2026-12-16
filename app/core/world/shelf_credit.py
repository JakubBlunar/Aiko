"""Answer narrow credit questions from the owner's kept records without copying them."""
import hashlib
import json
import re

from app.core.world import museum, music_catalogue


_CREDIT = re.compile(
    r"who (?P<verb>composed|recorded|is credited for the painting) "
    r'["“]?(?P<title>[^"“”\n?]+?)["”]?\??', re.I)
_UNKNOWN = re.compile(r"\b(?:unknown|unidentified|anonymous|uncredited)\b", re.I)


def shelf_credit(db, owner, question):
    """Only an unambiguous in-date credit can close the exact original question."""
    match = _CREDIT.fullmatch(question.strip())
    if not match or not owner:
        return None
    title = match["title"].casefold()
    verb = match["verb"].casefold()
    if verb == "is credited for the painting":
        _, saved, _ = museum.catalogue(db, owner)
        records = [r for r in saved.values() if r.title.casefold() == title]
        role = "attribution"
    else:
        kind = "work" if verb == "composed" else "recording"
        records = [r for r in music_catalogue.saved(db, owner)
                   if r.title.casefold() == title and r.kind == kind]
        role = "credit"
    if len(records) != 1:
        return None
    record = records[0]
    credit = getattr(record, role).strip()
    if not credit or _UNKNOWN.search(credit):
        return None
    # A receipt is only a trace of what settled the question. The shelf owns
    # freshness, attribution qualifiers and access to the actual answer.
    raw = json.dumps(record.record(), sort_keys=True).encode()
    return {"provider": record.record()["provider"], "revision": hashlib.sha256(raw).hexdigest()}
