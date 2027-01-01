from app.schemas.schemas import Decision


def build_context(observation: dict, memory) -> dict:
    """Keep model context structured and small; omit raw DOM and secrets."""
    return {
        "page": {"url": observation["url"], "title": observation["title"], "text": observation["body_text"][:2500]},
        "controls": [{k: e.get(k) for k in ("id", "tag", "type", "text", "href", "disabled")} for e in observation["elements"][:80]],
        "visited_pages": sorted(memory.visited)[:100],
        "recent_actions": memory.steps[-12:],
    }
