"""A visual note describes a representation, not an observed physical event."""
import json
import re

# A quoted reaction, date or subject alone cannot establish the medium. This
# check can only withhold a proposed classification, never supply one.
_MEDIA = {
    "real": re.compile(r"\b(?:photograph|photo|snapshot|real life|real world)\b", re.I),
    "virtual": re.compile(r"\b(?:render|rendering|virtual|in-game|simulation|avatar)\b", re.I),
}


def _supports_medium(domain, quote, caption):
    if domain not in _MEDIA or not _MEDIA[domain].search(quote):
        return False
    if len(_MEDIA[domain].findall(caption)) != 1:
        return False
    sentence, = (s for s in re.split(r"(?<=[.!?])\s+", caption) if _MEDIA[domain].search(s))
    if re.search(r"\b(?:not|never|no|maybe|perhaps|might|if|isn['’]t)\b|\?", sentence, re.I):
        return False
    return not any(pattern.search(caption) for key, pattern in _MEDIA.items() if key != domain)


class ImageMemoryLine(str):
    def __new__(cls, text, details=None):
        value = super().__new__(cls, text)
        value.details = details or {"version": 1, "subject": "unknown",
                                    "depicted_domain": "unknown", "precision": "unknown"}
        return value


def parse_note(raw, *, caption, description, shared_at, max_chars):
    extractive = isinstance(raw, dict)
    text = "" if extractive else (raw or "").strip()
    if not extractive and (not text or text.upper().startswith("SKIP")):
        return ""
    details = {"version": 1, "subject": "unknown", "depicted_domain": "unknown",
               "precision": "unknown", "depicted_time": None}
    if extractive or text.startswith("{"):
        try:
            value = raw if extractive else json.loads(text)
        except (ValueError, TypeError):
            return ""
        if not isinstance(value, dict):
            return ""
        # A generated summary can blend the caption into the visual account.
        # New notes use only the selected excerpt. Older replies need their summary.
        text = value.get("visual_quote" if extractive else "summary")
        if not isinstance(text, str) or not text.strip():
            return ""
        for key, source in (("caption_quote", caption), ("visual_quote", description),
                            ("subject_quote", caption), ("domain_quote", caption)):
            quote = value.get(key, "")
            if not isinstance(quote, str) or len(quote) > 320 or quote and quote not in source:
                # A bad optional classification cannot affect an exact visual excerpt.
                # Earlier summaries can depend on that classification, so reject those.
                if extractive and key in {"subject_quote", "domain_quote"}:
                    details[key] = ""
                    continue
                return ""
            details[key] = quote
        subject = value.get("subject", "unknown")
        if subject in {"user", "aiko", "relationship", "world"} and details["subject_quote"]:
            details["subject"] = subject
        domain = value.get("depicted_domain", "unknown")
        if extractive and not _supports_medium(domain, details["domain_quote"], caption):
            details["domain_quote"] = ""
        if domain in {"real", "virtual"} and details["domain_quote"]:
            details["depicted_domain"] = domain
        quote = value.get("depicted_time_quote")
        if isinstance(quote, str) and quote and quote in caption:
            from app.core.memory.promise_evidence import supported_deadline

            # Year/season-only language is not a specific calendar day.
            if not re.search(r"\b(?:year|summer|winter|spring|autumn|fall)\b", quote, re.I):
                when, precision = supported_deadline(quote, caption, shared_at)
                if when is not None:
                    if precision == "day":
                        when = when.replace(hour=0, minute=0)
                    details.update(depicted_time=when.isoformat(), precision=precision,
                                   depicted_time_quote=quote)
        if not (details["caption_quote"] or details["visual_quote"]):
            return ""
    else:
        # Older/plain worker replies remain a visual interpretation of unknown
        # subject. Their wording cannot establish a real event or ownership.
        if len(text) > 1 and text[0] in "\"'" and text[-1] == text[0]:
            text = text[1:-1].strip()
    text = " ".join(text.split())
    if not text or len(text) > max_chars:
        return ""
    return ImageMemoryLine(text, details)


def source_current(receipt, store):
    if receipt is None:
        return True
    from app.core.memory.observation_receipts import receipt_sources_current

    return receipt_sources_current({"version": 1, "sources": [receipt]}, store)
