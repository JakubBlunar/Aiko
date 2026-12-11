"""Use the existing reply read for an open invitation to make a connection."""
import json
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.infra import timephrase
from app.core.memory.recalled_report import REPORT_HEADER
from app.core.services.history_metadata import strip_history_age_prefix


GUIDANCE = (
    "Choose what the resemblance brings to mind. You can play with a fresh comparison or "
    "recall a particular detail from the earlier conversation. The speaker and the people "
    "in that account determine who experienced it. A resemblance is enough for an image. "
    "An image alone cannot supply an episode from your life. Keep the connection brief "
    "and leave room for their story."
)
CONTRACT = (
    'Return a JSON object with source (number) and image (string or null). Pick the '
    'number of an earlier account worth bringing up, or 0. For image, invent a vivid '
    'comparison that fits the current turn. Write just the thing it resembles, in '
    'a few words. Keep personal experiences in the sourced part. Either part may stand alone.'
)
_INVITE = re.compile(
    r"(?:^|[.!]\s+)(?:does (?:that|this|it) remind you of anything|"
    r"(?:does )?anything (?:come|spring) to mind|what does (?:that|this|it) remind you of)\?$"
    r"|(?:^|[.!]\s+)(?:it|that|this) (?:makes me think of|reminds me of) [^?.!]{1,120}[.!]?$",
    re.I,
)


def invites_association(text):
    plain = unquoted_text(text or "").strip()
    match = _INVITE.search(plain)
    if not match:
        return False
    before = plain[:match.start()]
    return "?" not in before and not re.search(
        r"(?:^|[.!]\s+)(?:please |could you |can you )?(?:explain|show me|tell me how|"
        r"translate|write|summarize|help me)\b", before, re.I)


def accounts(turns, system):
    """Keep the original speaker with each whole utterance, including recalled chat excerpts."""
    rows = []
    section = ""
    for line in system.splitlines():
        if line in (REPORT_HEADER, "Snippets you remembered from past chats:"):
            section = line
        elif not line.startswith("- "):
            section = ""
        elif section == REPORT_HEADER:
            report = re.match(r"- Original words from ([^:]+): (.*)", line)
            if report:
                try:
                    quote, _ = json.JSONDecoder().raw_decode(report[2])
                except ValueError:
                    continue
                if isinstance(quote, str):
                    rows.append(("assistant" if report[1] == "Aiko" else "user", quote))
        elif section:
            snippet = re.fullmatch(r'- (?:\[[^]]+\] )?(.+?) said: "(.*)"', line)
            if snippet and not snippet[2].endswith("…"):
                rows.append(("assistant" if snippet[1] == "You" else "user", snippet[2]))
    rows.extend((m["role"], strip_history_age_prefix(m["content"])) for m in turns
                if m.get("role") in ("assistant", "user") and isinstance(m.get("content"), str))
    return list(dict.fromkeys((role, words.strip()) for role, words in rows
                              if 3 <= len(words.split()) <= 45 and words.isprintable()
                              and not re.search(r'[?<>\[\]]', words)))[-12:]


def _tell(role, words):
    if timephrase.has_relative_deictic(words):
        said = "I" if role == "assistant" else "You"
        return f'{said} said, “{words}”'
    if role == "assistant":
        return words
    # Simple changes of address are enough for many short accounts. Preserve
    # the user's wording when it contains dialogue or an ambiguous first person.
    change = {"My": "Your", "You and I": "We", "I": "You", "You": "I"}
    direct = re.compile(r"(?:^|(?<=[.!] ))(My|You and I|"
                        r"(?:You|I)(?= (?:called|named|noticed|saw|heard)\b))\b")
    remaining = direct.sub("", words)
    if (direct.match(words) and not re.search(r'["“”]|\b(?:said|wrote|asked|told|I|me|my|mine|'
                                              r'we|us|our|ours|you|your)\b', remaining, re.I)):
        return direct.sub(lambda m: change[m[1]], words)
    return f'You told me, “{words}”'


def association_reply(value, sources):
    value = value if isinstance(value, dict) else {}
    source = value.get("source")
    if type(source) is int and 1 <= source <= len(sources):
        return _tell(*sources[source - 1])
    image = value.get("image")
    if isinstance(image, str):
        image = image.strip().rstrip(".!")
        frame = re.match(r"(?:I (?:can (?:almost )?(?:picture|imagine)|picture|imagine)|"
                         r"I['’]m picturing|(?:it|that|this) reminds me of|"
                         r"(?:it['’]s|that['’]s|sounds|looks|almost feels) like|like)\s+",
                         image, re.I)
        detail = image[frame.end():] if frame else image
        if (1 <= len(detail.split()) <= 20 and re.fullmatch(r"[\w ,’'-]+", detail)
                and not re.search(r"\b(?:I|my|me|mine|we|our|us|your|you|myself|ourselves|"
                                  r"he|she|they|remember|remembered|null|phrase|analogy)\b",
                                  detail, re.I)):
            if frame:
                return image[:1].upper() + image[1:] + "."
            if re.match(r"(?:a|an|the|two)\s", image, re.I):
                return "Like " + image[:1].lower() + image[1:] + "."
            return f"I'm picturing {image}."
    return "Nothing specific comes to mind."
