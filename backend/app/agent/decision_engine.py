import json
from urllib.request import Request, urlopen
from app.core.config import settings
from app.schemas.schemas import Decision

BLOCKED = ("delete", "remove account", "purchase", "buy now", "checkout", "pay now", "submit payment", "sign out")


def safe_candidates(observation: dict, acted: set[str]) -> list[dict]:
    out = []
    for e in observation["elements"]:
        text = (e.get("text", "") + " " + e.get("type", "")).lower()
        key = f"{observation['url']}|{e['id']}|{e.get('text','')}"
        if e.get("disabled") or e.get("form_submit") or any(x in text for x in BLOCKED) or key in acted:
            continue
        if e["tag"] in {"input", "textarea"} and e.get("type") not in {"password", "file", "hidden", "submit"}:
            is_search = any(word in (e.get("label", "") + e.get("text", "") + e.get("type", "")).lower() for word in ("search", "filter", "query"))
            value = "test@example.com" if "email" in (e.get("type", "") + e.get("label", "") + e.get("text", "")).lower() else "Example test value"
            if is_search:
                value = "accessibility test"
                match = next((link.get("text", "") for link in observation["elements"] if link.get("tag") == "a" and link.get("href") and link["href"] != observation["url"] and link.get("text")), "")
                if match:
                    value = match
            out.append({**e, "key": key, "action": "search" if is_search else "fill", "value": value})
        elif e["tag"] == "select":
            out.append({**e, "key": key, "action": "select"})
        elif e["tag"] in {"a", "button"} or e.get("type") in {"button", "submit"}:
            out.append({**e, "key": key, "action": "click"})
    return out


def _ollama_pick(observation: dict, candidates: list[dict]) -> dict | None:
    prompt = {"observation": {"url": observation["url"], "title": observation["title"], "body_text": observation["body_text"][:1500]}, "candidates": [{k: c.get(k) for k in ("id", "tag", "text", "action", "key", "value")} for c in candidates]}
    body = json.dumps({"model": settings.ollama_model, "stream": False, "format": "json", "messages": [{"role": "system", "content": "Choose one candidate key and action from the supplied list. Never choose destructive actions. Return JSON: {reasoning_summary,action,target,value,objective}."}, {"role": "user", "content": json.dumps(prompt)}]}).encode()
    try:
        req = Request(settings.ollama_url, data=body, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=3) as response:
            result = json.loads(response.read())
        decision = json.loads(result["message"]["content"])
        if decision.get("target") not in {c["key"] for c in candidates}:
            return None
        if decision.get("action") not in {"click", "fill", "select", "search"}:
            return None
        return decision
    except Exception:
        return None


def _openai_compatible_pick(observation: dict, candidates: list[dict]) -> dict | None:
    if not settings.llm_base_url or not settings.llm_model:
        return None
    prompt = {"observation": {"url": observation["url"], "title": observation["title"], "body_text": observation["body_text"][:1500]}, "candidates": [{k: c.get(k) for k in ("id", "tag", "text", "action", "key", "value")} for c in candidates]}
    base = settings.llm_base_url.rstrip("/")
    endpoint = base if base.endswith("/chat/completions") else base + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    body = json.dumps({"model": settings.llm_model, "response_format": {"type": "json_object"}, "messages": [{"role": "system", "content": "Choose one candidate key and action from this list only. Never choose destructive actions. Return JSON with reasoning_summary, action, target, value, objective."}, {"role": "user", "content": json.dumps(prompt)}]}).encode()
    try:
        with urlopen(Request(endpoint, data=body, headers=headers), timeout=5) as response:
            result = json.loads(response.read())
        decision = json.loads(result["choices"][0]["message"]["content"])
        if decision.get("target") not in {c["key"] for c in candidates} or decision.get("action") not in {"click", "fill", "select", "search"}:
            return None
        return decision
    except Exception:
        return None


async def decide(observation: dict, memory) -> tuple[dict | None, dict | None]:
    candidates = safe_candidates(observation, memory.acted)
    if not candidates:
        return None, None
    choice = await __import__("asyncio").to_thread(_openai_compatible_pick, observation, candidates)
    provider = "openai-compatible" if choice else "rules"
    if choice is None:
        choice = await __import__("asyncio").to_thread(_ollama_pick, observation, candidates)
        provider = "ollama" if choice else "rules"
    selected = next((c for c in candidates if choice and c["key"] == choice.get("target") and c["action"] == choice.get("action")), None)
    if choice and selected is None:
        provider = "rules"
    if selected is None:
        selected = candidates[0]
        choice = {"reasoning_summary": "Selected the next safe, unvisited visible control from the live page observation.", "action": selected["action"], "target": selected["key"], "objective": f"Explore {selected.get('text') or selected['tag']}"}
    if selected["action"] in {"fill", "search"}:
        selected["value"] = (choice or {}).get("value") or selected.get("value", "Example test value")
    return selected, {**choice, "provider": provider}
