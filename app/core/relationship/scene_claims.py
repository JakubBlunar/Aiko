"""A reply is evidence of what Aiko said, not independent evidence of a scene."""
import re

_SCENE = re.compile(
    r"\b(?:apartment|appartment|flat|room|hallway|garden|kitchen|bedroom|studio|"
    r"bathroom|balcony|ceiling|floor|walls?|light(?:ing)?|sun(?:light|shine)?|shadow|"
    r"gate|door(?:way)?|window(?:sill)?|sill|shelf|shelves|desk|furniture|"
    r"sink|cabinet|drawer|cupboard|counter|curtain|planter|lamp|bench|sofa|"
    r"couch|layout|angle|distance|entrance|paint|tile|fence|landscape|"
    r"horizon|slope|roof|stair|reflection|sky|brighter|darker|wider|narrower|"
    r"sunbeam|glow|scenery|scent|aroma|breeze|airflow|wallpaper|hall|"
    r"above|beneath|beside|underneath|behind|across from|next to|in front of|"
    r"renovat\w*|remodel\w*|rebuilt|rearranged|repainted|relocated)s?\b", re.I,
)
_SEEN = re.compile(
    r"\b(?:noticed|saw|spotted|observed|discovered|could see|looks? different|"
    r"caught (?:my|our|her) eye|smelled|could hear|looks? like)\b", re.I,
)
_DOUBT = re.compile(
    r"\b(?:if|imagin\w*|pretend\w*|maybe|perhaps|probably|suppose|might|would|could|"
    r"should|hope|wish|want|planning|will|going to|no|never|not|instead|dream\w*|"
    r"guess|think|seems?|wonder|unsure|possibly|supposed|almost|apparently)\b|"
    r"n['’]t\b|['’]ll\b|\?", re.I,
)
# Drop speech wrappers, never direction, position, color or quantity.
_WRAPPERS = set("""
i me my mine you your yours we us our she her he his aiko the a an is was were are has had
have it its of that how about and told said shared revealed mentioned explained showed described
surprised surprise with to for
""".split())


def _terms(text):
    return [word for word in re.findall(r"[\w]+", text.casefold()) if word not in _WRAPPERS]


def original_reveal(text, rows, citations, name):
    """Keep a directly reported change intact when its retelling adds details."""
    from app.core.infra import timephrase

    users = [c for c in citations if rows[c["message_id"]].role == "user"]
    if not name or len(users) != 1:
        return None
    row = rows[users[0]["message_id"]]
    original = row.content.strip()
    if (len(original) > 250 or _DOUBT.search(original) or timephrase.has_relative_deictic(original)
            or not re.match(r"^I (?:just )?(?:rebuilt|moved|added|changed|redid|installed|made|"
                            r"built|renovated|remodeled|repainted|rearranged|put)\b",
                            original, re.I)
            or not original.startswith(users[0]["quote"])
            or not _SCENE.search(users[0]["quote"])
            or len(set(_terms(text)) & set(_terms(users[0]["quote"]))) < 2):
        return None
    return {"text": f"{name} told Aiko: {original}",
            "evidence": [{"message_id": row.id, "quote": original}]}


def supported_scene(text, reports, speaker_name=None):
    """Require one affirmative user source for the physical detail, in order.

    Reports are (quoted fragment, surrounding user sentence). A bare question or
    a quote clipped out of a hypothetical cannot corroborate a concrete change.
    """
    if not (_SCENE.search(text) or _SEEN.search(text) and re.search(
            r"\b(?:changes?|different|new|shift\w*|moved|outside|inside|distance|closer|"
            r"farther|further|taller|shorter)\b", text, re.I)):
        return True
    if re.fullmatch(r"(?:we|I|Aiko) (?:pictured|imagined|dreamed of) [^.!?]+[.!]?", text, re.I):
        return True
    cleaned = text
    if speaker_name:
        cleaned = re.sub(r"\b" + re.escape(speaker_name) + r"\b", "", text, flags=re.I)
    terms = _terms(cleaned)
    if not terms:
        return False
    for quote, context in reports:
        if not context or _DOUBT.search(context):
            continue
        words = _terms(quote)
        if _SEEN.search(text) and not re.search(r"\byou (?:noticed|saw|spotted)\b", context, re.I):
            continue
        if (re.match(r"(?:I|Aiko|we)\s+(?:moved|built|installed|made|rebuilt|put|added)\b",
                     text, re.I) and re.search(r"\bI\b", context)):
            continue
        if any(words[i:i + len(terms)] == terms for i in range(len(words))):
            return True
    return False
