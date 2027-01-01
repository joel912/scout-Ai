from collections import Counter
from hashlib import sha1
import json


class AgentMemory:
    def __init__(self) -> None:
        self.visited: set[str] = set()
        self.acted: set[str] = set()
        self.steps: list[str] = []
        self.repeat_counts: Counter[str] = Counter()
        self.nodes: dict[str, dict] = {}
        self.transitions: list[dict] = []
        self.current_state: str | None = None

    def record_page(self, url: str, title: str = "", controls: list[dict] | None = None) -> str:
        self.visited.add(url)
        fingerprint = json.dumps([url, title, [(c.get("tag"), c.get("text"), c.get("href")) for c in (controls or [])]], ensure_ascii=False)
        state_id = sha1(fingerprint.encode()).hexdigest()[:12]
        self.nodes.setdefault(state_id, {"id": state_id, "url": url, "title": title, "visits": 0})["visits"] += 1
        self.current_state = state_id
        return state_id

    def record_transition(self, source: str | None, destination: str, action: str, target: str) -> dict:
        edge = {"from": source, "to": destination, "action": action, "target": target}
        self.transitions.append(edge)
        return edge

    @property
    def coverage(self) -> dict:
        return {"unique_urls": len(self.visited), "unique_states": len(self.nodes), "transitions": len(self.transitions), "state_visits": sum(n["visits"] for n in self.nodes.values())}

    def record_action(self, key: str) -> None:
        self.acted.add(key)
        self.steps.append(key)
        self.repeat_counts[key] += 1
