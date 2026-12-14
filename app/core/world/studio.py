"""Bounded working copies refer to exact creative revisions. Originals never move."""
from app.core.world.home_drinks import HomeAction, _version
from app.core.world.home_sketches import sketchbook_state

DESTINATIONS = {
    "leave_draft": ("board", 2, "left a working copy of {} on my drawing board"),
    "pin_draft": ("pinboard", 4, "pinned a copy of {} to my pinboard"),
    "file_draft": ("portfolio", 8, "filed a copy of {} in my portfolio"),
    "discard_draft": ("basket", 3, "put the working copy of {} in the wastebasket"),
}
VERBS = set(DESTINATIONS) | {"recover_draft", "clear_copy"}


def current(source):
    book = sketchbook_state(source)
    if book:
        for page in book["pages"][-3:]:
            revision = page["revisions"][-1]
            yield {"page": page["id"], "title": revision["title"],
                   "revision": revision["revision"], "digest": revision["sha256"]}
    state = source["state"]
    if state.get("creation_schema") == 1 and state.get("revisions"):
        revision = state["revisions"][-1]
        if revision.get("text_sha256") and revision.get("author") == "aiko":
            yield {"title": revision["title"], "revision": revision["revision"],
                   "digest": revision["text_sha256"]}


def offers(items):
    for board in items:
        if "studio_papers" not in board["state"]:
            continue
        papers = board["state"]["studio_papers"]
        versions = (_version(board),)

        def options(paper, targets, existing=papers, anchor=board):
            title = f"{paper['title']} (revision {paper['revision']})"
            here = paper.get("place")
            for verb, (dest, cap, template) in DESTINATIONS.items():
                if dest == here or (not here and dest == "basket"):
                    continue
                if sum(p["place"] == dest for p in existing) >= cap:
                    continue
                if here == "basket":
                    if dest != "board":
                        continue
                    verb, template = "recover_draft", "recovered the working copy of {}"
                yield HomeAction(verb, anchor["id"], anchor["location_id"],
                                 template.format(title), targets,
                                 parameters={"paper": paper, "to": dest,
                                             "last_observed": paper.get("at")})
            if here:
                yield HomeAction("clear_copy", anchor["id"], anchor["location_id"],
                                 f"cleared the copy of {title} and kept the original", targets,
                                 parameters={"paper": paper, "last_observed": paper.get("at")})

        for paper in papers:
            yield from options(paper, versions)
        for source in items:
            if source["location_id"] != board["location_id"]:
                continue
            for ref in current(source):
                if not any(p["source"] == source["id"] and p["digest"] == ref["digest"]
                           for p in papers):
                    yield from options({"source": source["id"], **ref},
                                       (*versions, _version(source)))


def apply(action, board, at):
    papers = board["state"]["studio_papers"]
    ref = action.parameters["paper"]
    if ref in papers:
        papers.remove(ref)
    if dest := action.parameters.get("to"):
        papers.append({**ref, "place": dest, "at": at.isoformat()})
    return [board], {"working_copy": action.parameters}
