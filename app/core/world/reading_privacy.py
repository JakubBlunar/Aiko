"""Last check before public search, including rewritten and fallback queries."""
import re
import unicodedata

# Keep the same phrase boundary for shelf selections and the full-book FTS index.
PRIVATE_PHRASE_WORDS = 3


def _words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def _private(query, item):
    state = item.state
    if not state.get("private_reading"):
        return False
    phrase = " " + " ".join(query) + " "
    for label in (item.name, state.get("title"), state.get("author"), state.get("edition")):
        words = _words(label or "")
        if words and (" " + " ".join(words) + " " in phrase
                      or any(w in query for w in words if len(w) >= 5)):
            return True
    # Cover copied phrases even when punctuation, case or whitespace changed.
    text = " " + " ".join(_words(" ".join(state.get("chapters", ())))) + " "
    width = min(PRIVATE_PHRASE_WORDS, len(query))
    return any(" " + " ".join(query[i:i + width]) + " " in text
               for i in range(len(query) - width + 1))


class ReadingPrivacy:
    """Wrap the actual provider so hot reconfiguration cannot bypass the check."""

    def __init__(self, provider, session):
        self.provider = provider
        self.session = session

    def __getattr__(self, name):
        return getattr(self.provider, name)

    def _check(self, query):
        store = getattr(self.session, "_world_store", None)
        if store is None and hasattr(self.session, "_world_store"):
            raise ValueError("Private reading checks are unavailable. Search paused.")
        if store is not None:
            try:
                words = _words(query)
                if (getattr(type(store), "private_book_match", None)
                        and store.private_book_match(words)):
                    raise ValueError("Private passage")
                blocked = any(_private(words, item)
                              for item in store.list_items(include_inactive=True))
            except Exception:
                blocked = True
            if blocked:
                raise ValueError("The local privacy filter blocked this query. "
                                 "Keep private reading material off the web.")

    def search(self, query, max_results):
        self._check(query)
        return self.provider.search(query, max_results)

    def search_public(self, query, max_results, *, brain=False):
        """Only for standalone public queries already cleared by the tool privacy gate."""
        self._check(query)
        settings = getattr(getattr(self.session, "_settings", None), "search", None)
        if getattr(settings, "wikidata_enabled", False) is True:
            from app.llm.search.wikidata import Wikidata, intent

            request = intent(query)
            if request:
                self._check(request[1])
                client = self.session.__dict__.setdefault("_wikidata", Wikidata())
                timeout = "brain_timeout_seconds" if brain else "timeout_seconds"
                result = client.lookup(query, min(4, getattr(settings, timeout, 4)))
                if result:
                    return [result]
        return self.provider.search(query, max_results)


def protect_reading(provider, session):
    return ReadingPrivacy(provider, session) if provider is not None else None
