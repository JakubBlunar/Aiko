"""Privacy gate for the F1 background fact-checker.

The fact-checker sends claim text to a **public** search engine
(DuckDuckGo) and the resulting snippets to the local LLM. This module is
the policy layer that decides which claims are safe to send out of the
box.

Three checkpoints are exposed:

1. :func:`classify_memory_for_fact_check` — called at enqueue time.
   Inspects the memory's ``kind`` and ``content`` and returns a verdict
   plus reason. Memories deemed personal never get a queue entry, so
   nothing about them can leak to the web.

2. :func:`scrub_claim_for_search` — called at search time as
   belt-and-braces. Returns a redacted, search-safe variant of the
   claim text, or ``None`` when even the redacted version would leak
   personal context (e.g. the only words in the claim are the user's
   name or first-person pronouns). Use it when the scrubbed string is
   actually **consumed** — as an outbound query (with
   ``require_intact=True``), or as the opt-in
   ``belief_worker_scrub_transcript`` prompt transform. It is the only
   entry point that logs a loud ``REDACT`` audit line.

3. :func:`web_safe_probe` — a yes/no gate for callers that only need to
   know *whether* text could be published, and never send the scrubbed
   form anywhere. Several callers want exactly that: the promise and
   belief workers pass the ORIGINAL transcript to the trusted local
   model and use the gate purely to refuse hard-PII windows, and the
   claim enqueue path stores the raw span. Routing them through
   :func:`scrub_claim_for_search` made every one of those runs emit a
   ``REDACT in=… out=… dropped=[…]`` line naming ~90 stripped tokens, as
   if a query had just gone out to a search engine — 268 such lines, none
   of which corresponded to anything leaving the box. An audit trail that
   reports events that did not happen is worse than no audit trail, so
   the gate logs refusals at INFO and passes at DEBUG.

Both helpers are conservative by design. False negatives (claims we
skip) cost nothing — the memory simply doesn't get fact-checked. False
positives (claims that slip through) leak personal data to a
third-party search engine, which is the failure mode this module
exists to prevent.

Threat model:

  * The local LLM and the local Ollama runtime are trusted; everything
    stays on-device.
  * The web-search backend (DDGS over HTTPS) is **not** trusted with
    personal information. Search queries are visible to the engine
    operator and any on-path observer of the TLS endpoint.
  * The chat agent's main context is also trusted (it already saw all
    of this content when the memory was written). The privacy gate
    only protects the *outbound web search*.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable


from app.core.infra import crash_logging

log = logging.getLogger("app.fact_check_privacy")


# Maximum chars of raw memory / claim content we render in a single
# log line. Privacy auditing wants to see *what* was checked so the
# rules can be tightened, but a long memory blob would clobber the
# rotating log. ``data/app.log`` is local-only — the truncation is
# purely about line readability, not a leak boundary.
_LOG_PREVIEW_CHARS = 160


def _preview(text: str | None) -> str:
    """Return a single-line, length-bounded preview of ``text``.

    Newlines collapse to spaces so every log entry stays on one line
    (cheap grep-ability). Empty / None input produces ``"<empty>"`` so
    a missing field is obvious in the audit trail.
    """
    if not crash_logging.private_text_enabled:
        return "<omitted>"
    if not text:
        return "<empty>"
    flat = " ".join(str(text).split())
    if len(flat) > _LOG_PREVIEW_CHARS:
        return flat[: _LOG_PREVIEW_CHARS - 1] + "…"
    return flat


# ── memory kinds that are inherently personal ───────────────────────────
#
# These kinds describe the user (or the user-assistant relationship)
# rather than facts about the world. Even if the claim extractor pulls
# a clean-looking span out of one of these, the *context* is personal,
# so we refuse to fact-check them.
_PERSONAL_KINDS: frozenset[str] = frozenset(
    {
        "self",
        "self_tagged",
        "promise",
        "shared_moment",
        "user_state",
        "user_profile",
        "relationship",
        "agenda",
    }
)


# ── PII pattern catalogue ───────────────────────────────────────────────
#
# Email / phone / URL detection is well-trodden ground. We keep
# patterns conservative (favouring recall over precision) since the
# downstream cost of a false positive is just "don't fact-check this
# claim" rather than anything destructive.

_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_PHONE_RE = re.compile(r"(?<![\w@])(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}(?!\w)")
_URL_RE = re.compile(r"\bhttps?://[^\s<>\"']{4,}\b", flags=re.IGNORECASE)
_IPV4_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_COORDS_RE = re.compile(r"\b-?\d{1,3}\.\d+\s*[,\s]\s*-?\d{1,3}\.\d+\b")
# Cheap street-address sniffer ("123 Main Street", "5 Rue de la Paix").
_STREET_ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,4}\s+"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Drive|Dr|Lane|Ln|"
    r"Court|Ct|Plaza|Square|Sq|Terrace|Place|Pl|Way|Highway|Hwy|"
    r"Route|Rue|Strasse|Straße|Allee)\b",
    flags=re.IGNORECASE,
)


# First-person pronouns + possessives that signal "this is about the
# user / the assistant" rather than a public fact. Plain "you" and
# "your" are also included because a claim like "you live in Berlin"
# is just as personal as one with "I".
_FIRST_PERSON_TOKENS: frozenset[str] = frozenset(
    {
        "i", "me", "my", "mine", "myself",
        "we", "us", "our", "ours", "ourselves",
        "you", "your", "yours", "yourself", "yourselves",
    }
)


# Tokens we always strip out of the search query because they describe
# private temporal references (the search engine can't verify
# "yesterday" anyway and they reveal session timing).
_PRIVATE_TIME_TOKENS: frozenset[str] = frozenset(
    {"yesterday", "today", "tonight", "tomorrow", "earlier", "later"}
)

# A search about a published work can contain a possessive in its title.
# Require both title casing and a public-work cue. Quotes alone are not
# evidence of a title, and private identifiers are checked independently.
_PUBLIC_WORK_CUE = (
    r"\b(?:anime|manga|film|movie|novel|book|song|album|video game|"
    r"plot summary|episode count|release date|premiere(?:d|s)?|publication date|"
    r"soundtrack|cast list)\b"
)
_PUBLIC_WORK_RE = re.compile(_PUBLIC_WORK_CUE, re.IGNORECASE)
_TITLE_POSSESSIVE_RE = re.compile(
    r"(?<!\S)[^\w\s]*(?:My|Our|Your)\b"
    r"(?=(?:\s+[A-Z][^\W\d_][\w'’-]*)+[^\w\s]*(?:\s*$|\s+(?i:"
    + _PUBLIC_WORK_CUE + r"|was (?:released|published)|premiered|released)))",
)
_PERSONAL_POSSESSIVE_RE = re.compile(
    r"\b(?:my|our|your)\s+(?:favou?rite|girlfriend|boyfriend|partner|"
    r"doctor|appointment|birthday|address|email|phone|account|password)\b",
    re.IGNORECASE,
)

# The phone pattern also accepts common numeric dates. Recognise a
# calendar-shaped match before classifying it as a phone number.
_DAY = r"(?:0?[1-9]|[12][0-9]|3[01])"
_MONTH = r"(?:0?[1-9]|1[0-2])"
_YEAR = r"(?:19|20)[0-9]{2}"
_NUMERIC_DATE_RE = re.compile(
    rf"{_YEAR}(?P<year_sep>[-./]){_MONTH}(?P=year_sep){_DAY}"
    rf"|(?:{_DAY}(?P<day_sep>[-./]){_MONTH}(?P=day_sep)"
    rf"|{_MONTH}(?P<month_sep>[-./]){_DAY}(?P=month_sep)){_YEAR}"
)
_PRIVATE_DATE_CONTEXT_RE = re.compile(
    r"\b(?:d\.?o\.?b|birth ?date|date of birth|birthday|born on|appointment|"
    r"wedding anniversary|medical visit|therapy session)\b",
    re.IGNORECASE,
)
_MONTH_NAME = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_ORDINAL_DAY = rf"{_DAY}(?:st|nd|rd|th)?"
_DATE_VALUE_RE = re.compile(
    rf"\b(?:{_YEAR}|{_DAY}[-./]{_DAY}[-./][0-9]{{2}}|"
    rf"{_MONTH_NAME}\.?\s+{_ORDINAL_DAY}|{_ORDINAL_DAY}\s+(?:of\s+)?{_MONTH_NAME})\b",
    re.IGNORECASE,
)


# Minimum length of a scrubbed claim. Anything shorter is treated as
# semantically empty (e.g. only the user's name was in the original).
_MIN_SAFE_CLAIM_CHARS = 8


# How many distinct dropped tokens to name in a log line. The raw list is
# one entry per *occurrence*, so scrubbing a whole transcript produced a
# 90-element wall of "i, you, jacob, i, you, …" that pushed the actual
# in/out preview off the readable part of the line. Distinct tokens plus a
# total count carries the same diagnostic signal in a fraction of the
# width.
_LOG_DROPPED_TOKENS = 12


@dataclass(frozen=True)
class PrivacyDecision:
    """Outcome of :func:`classify_memory_for_fact_check`."""

    personal: bool
    reason: str  # ``""`` when ``personal`` is False


@dataclass(frozen=True)
class _ScrubOutcome:
    """Internal result of the token-stripping pass.

    ``block_reason`` is empty when ``text`` is usable. Split out so the
    query builder and the yes/no gate share one implementation but keep
    their own, very different, logging.
    """

    text: str
    dropped: list[str]
    block_reason: str


def _dropped_summary(dropped: list[str]) -> str:
    """Render a dropped-token list compactly for a log line."""
    if not dropped:
        return "none"
    seen: list[str] = []
    for tok in dropped:
        if tok not in seen:
            seen.append(tok)
    shown = seen[:_LOG_DROPPED_TOKENS]
    more = len(seen) - len(shown)
    tail = f" +{more} more" if more > 0 else ""
    return f"{len(dropped)} occurrences of [{', '.join(shown)}{tail}]"


# ── helpers ─────────────────────────────────────────────────────────────


def _name_tokens(names: Iterable[str] | None) -> list[str]:
    """Lower-cased, length>=2 name tokens.

    Split on punctuation too so hyphenated names and handles are checked
    by their individual name parts.
    """
    out: list[str] = []
    if not names:
        return out
    for raw in names:
        if not raw:
            continue
        out.extend(re.findall(r"[^\W\d_]{2,}", str(raw).lower()))
    return out


def _contains_word(text: str, words: Iterable[str]) -> bool:
    """True when any of ``words`` appears as a whole word in ``text``."""
    if not words:
        return False
    lower = text.lower()
    for w in words:
        if not w:
            continue
        pattern = r"\b" + re.escape(w.lower()) + r"\b"
        if re.search(pattern, lower):
            return True
    return False


# ── public API ──────────────────────────────────────────────────────────


def classify_memory_for_fact_check(
    *,
    kind: str,
    content: str,
    user_names: Iterable[str] | None = None,
    assistant_name: str | None = None,
) -> PrivacyDecision:
    """Decide whether a freshly-written memory may be fact-checked.

    Returns a :class:`PrivacyDecision` with ``personal=True`` when the
    memory should be skipped. The ``reason`` field is intended for
    logs/debugging and never user-facing.

    Logs every decision so a privacy audit can replay what was sent
    where: blocks land at INFO (rare, important to see), allows land
    at DEBUG (one per memory write — high volume).
    """
    kind_norm = (kind or "").strip().lower()
    text = (content or "").strip()

    decision = _classify_inner(
        kind_norm=kind_norm,
        text=text,
        user_names=user_names,
        assistant_name=assistant_name,
    )

    if decision.personal:
        log.info(
            "privacy classify BLOCK kind=%s reason=%s preview=%r",
            kind_norm or "<missing>",
            decision.reason,
            _preview(text),
        )
    else:
        log.debug(
            "privacy classify ALLOW kind=%s preview=%r",
            kind_norm or "<missing>",
            _preview(text),
        )
    return decision


def _classify_inner(
    *,
    kind_norm: str,
    text: str,
    user_names: Iterable[str] | None,
    assistant_name: str | None,
) -> PrivacyDecision:
    """Pure decision logic split out from :func:`classify_memory_for_fact_check`.

    Kept private because the public wrapper owns the audit-log line
    that fires for every decision; callers should always go through
    the wrapper so logs stay consistent.
    """
    if kind_norm in _PERSONAL_KINDS:
        return PrivacyDecision(True, f"personal_kind:{kind_norm}")

    if not text:
        return PrivacyDecision(True, "empty_content")

    # The PII catalogue is the same for memories and claims — anything
    # matching here is so clearly personal that we refuse outright.
    if _EMAIL_RE.search(text):
        return PrivacyDecision(True, "email")
    if _URL_RE.search(text):
        return PrivacyDecision(True, "url")
    if _PHONE_RE.search(text):
        return PrivacyDecision(True, "phone")
    if _IPV4_RE.search(text):
        return PrivacyDecision(True, "ipv4")
    if _COORDS_RE.search(text):
        return PrivacyDecision(True, "coordinates")
    if _STREET_ADDRESS_RE.search(text):
        return PrivacyDecision(True, "street_address")

    if _contains_word(text, _FIRST_PERSON_TOKENS):
        return PrivacyDecision(True, "first_person_pronoun")

    name_tokens = _name_tokens(user_names)
    if _contains_word(text, name_tokens):
        return PrivacyDecision(True, "user_name")

    if assistant_name:
        if _contains_word(text, [assistant_name]):
            return PrivacyDecision(True, "assistant_name")

    return PrivacyDecision(False, "")


def scrub_claim_for_search(
    claim_text: str,
    *,
    user_names: Iterable[str] | None = None,
    assistant_name: str | None = None,
    require_intact: bool = False,
) -> str | None:
    """Return a search-safe variant of ``claim_text``.

    The output is suitable for handing to a third-party search engine.
    Returns ``None`` when the claim cannot be made safe — either it
    only contained personal tokens, or the PII detectors found something
    we can't redact without losing too much meaning.

    Redaction rules:

    * URLs / emails / phone numbers / IPs / coords / street addresses
      → bail out entirely (``None``). These usually point at a single
      person and have no fact-checkable surface.
    * User / assistant names → drop those tokens (rather than placeholder
      them, since search engines treat ``<user>`` as a literal query
      token). What survives is the rest of the claim, which may still
      be checkable (e.g. "violin practice since 2010").
    * First-person pronouns / private time tokens → drop them.
    * After redaction, the result must contain at least one non-tokenized
      alphabetic word and be ``_MIN_SAFE_CLAIM_CHARS`` characters or
      more.

    ``require_intact`` validates outbound queries without removing words.
    It distinguishes title possessives from personal framing and calendar
    dates from telephone numbers. Local transcript processing keeps the
    default token redaction rules.
    """
    outcome = _scrub(
        claim_text, user_names=user_names, assistant_name=assistant_name,
        outbound=require_intact,
    )
    if require_intact and (outcome.block_reason or outcome.dropped):
        log.info("privacy scrub BLOCK reason=%s preview=%r",
                 outcome.block_reason or "query_needs_rewrite", _preview(claim_text))
        return None
    if outcome.block_reason:
        # Logged at INFO so the privacy audit shows every refused claim
        # with its reason; the preview goes alongside so the patterns can
        # be tightened later without re-running the original write path.
        log.info(
            "privacy scrub BLOCK reason=%s preview=%r dropped=%s",
            outcome.block_reason,
            _preview(claim_text),
            (_dropped_summary(outcome.dropped) if crash_logging.private_text_enabled
             else len(outcome.dropped)),
        )
        return None

    if outcome.dropped:
        # Redaction actually fired on text that is about to be sent to a
        # third-party search engine. This is the one case that warrants a
        # loud audit line.
        log.info(
            "privacy scrub REDACT in=%r out=%r dropped=%s",
            _preview(claim_text),
            _preview(outcome.text),
            (_dropped_summary(outcome.dropped) if crash_logging.private_text_enabled
             else len(outcome.dropped)),
        )
    else:
        # Pass-through. DEBUG because this is the normal high-volume
        # path; the audit can opt in by lowering the level.
        log.debug(
            "privacy scrub PASS in=%r out=%r",
            _preview(claim_text),
            _preview(outcome.text),
        )
    return outcome.text


def public_tool_query(query, user_names_provider=None, assistant_name_provider=None):
    """Both workflow and foreground dispatch validate the exact outbound text."""
    try:
        names = user_names_provider() if user_names_provider else ()
        assistant = assistant_name_provider() if assistant_name_provider else None
    except Exception:
        return None
    return scrub_claim_for_search(query, user_names=names, assistant_name=assistant,
                                  require_intact=True)


def web_safe_probe(
    text: str,
    *,
    user_names: Iterable[str] | None = None,
    assistant_name: str | None = None,
) -> bool:
    """True when ``text`` contains something publishable, without publishing.

    For callers that use the privacy gate as a *detector* and then work
    with the original text locally — the promise and belief workers hand
    the untouched transcript to the trusted local model; the claim enqueue
    path stores the raw span. They only need the refusal signal: hard PII
    (a URL, an email, an address) or text that collapses to nothing once
    personal tokens come out.

    Same rules as :func:`scrub_claim_for_search`, deliberately different
    logging. Nothing here is destined for the network, so a ``REDACT``
    line would describe an event that never happened; refusals log at
    INFO (rare and meaningful), passes at DEBUG.
    """
    outcome = _scrub(
        text, user_names=user_names, assistant_name=assistant_name,
    )
    if outcome.block_reason:
        log.info(
            "privacy probe BLOCK reason=%s preview=%r",
            outcome.block_reason,
            _preview(text),
        )
        return False
    log.debug(
        "privacy probe PASS chars=%d dropped=%s",
        len(outcome.text),
        (_dropped_summary(outcome.dropped) if crash_logging.private_text_enabled
             else len(outcome.dropped)),
    )
    return True


def _scrub(
    raw_text: str,
    *,
    user_names: Iterable[str] | None,
    assistant_name: str | None,
    outbound: bool = False,
) -> _ScrubOutcome:
    """Strip personal tokens from ``raw_text``; pure, no logging.

    Shared by :func:`scrub_claim_for_search` and :func:`web_safe_probe`
    so the two can never drift on what counts as safe while still logging
    very differently.
    """
    text = (raw_text or "").strip()
    if not text:
        return _ScrubOutcome("", [], "empty_claim")

    # Hard rejects — no safe redaction exists for these.
    for matcher, reason in (
        (_EMAIL_RE, "email"),
        (_URL_RE, "url"),
        (_IPV4_RE, "ipv4"),
        (_COORDS_RE, "coordinates"),
        (_STREET_ADDRESS_RE, "street_address"),
    ):
        if matcher.search(text):
            return _ScrubOutcome("", [], reason)
    if any(
        not (outbound and _NUMERIC_DATE_RE.fullmatch(match[0]))
        for match in _PHONE_RE.finditer(text)
    ):
        return _ScrubOutcome("", [], "phone")

    names = _name_tokens(user_names) + _name_tokens([assistant_name] if assistant_name else None)
    title_possessives: set[int] = set()
    if outbound:
        if _contains_word(text, names):
            return _ScrubOutcome("", [], "private_name")
        if _PRIVATE_DATE_CONTEXT_RE.search(text) and _DATE_VALUE_RE.search(text):
            return _ScrubOutcome("", [], "private_date")
        if _PUBLIC_WORK_RE.search(text) and not _PERSONAL_POSSESSIVE_RE.search(text):
            title_possessives = {match.start() for match in _TITLE_POSSESSIVE_RE.finditer(text)}

    # Build the token list of words to strip out: names + private time
    # markers + first-person pronouns. We rebuild the string by
    # filtering tokens so the structure stays intact (search engines
    # do better with natural word order).
    strip_tokens = _FIRST_PERSON_TOKENS | _PRIVATE_TIME_TOKENS | set(names)

    # Split on whitespace while preserving punctuation-adjacent words.
    # ``re.findall`` of word-or-non-word chunks would over-fragment;
    # a simple split + per-token clean is good enough for short claims.
    dropped_tokens: list[str] = []
    out_tokens: list[str] = []
    for token in re.finditer(r"\S+", text):
        raw_token = token[0]
        # Strip surrounding punctuation for the comparison only.
        bare = re.sub(r"^\W+|\W+$", "", raw_token).lower()
        # Possessives and contractions carry the same identity as the
        # bare word: Aiko's / Jacob's / I'm / we're must not bypass this.
        base = re.sub(r"['\u2019](?:s|m|re|ve|ll|d)$", "", bare)
        if base in strip_tokens and token.start() not in title_possessives:
            dropped_tokens.append(base)
            continue
        out_tokens.append(raw_token)

    scrubbed = " ".join(out_tokens).strip()
    # Collapse any double spaces introduced by missing tokens.
    scrubbed = re.sub(r"\s{2,}", " ", scrubbed)

    if len(scrubbed) < _MIN_SAFE_CLAIM_CHARS:
        return _ScrubOutcome(
            "", dropped_tokens, "too_short_after_redaction",
        )

    # Require at least one alphabetic word survives so a bare year /
    # date doesn't make it through ("2023" on its own is not a
    # checkable claim).
    if not re.search(r"[A-Za-z]{3,}", scrubbed):
        return _ScrubOutcome("", dropped_tokens, "no_alpha_word")

    return _ScrubOutcome(scrubbed, dropped_tokens, "")
