from collections import Counter


class AgentMemory:
    def __init__(self) -> None:
        self.visited: set[str] = set()
        self.acted: set[str] = set()
        self.steps: list[str] = []
        self.repeat_counts: Counter[str] = Counter()

    def record_page(self, url: str) -> None:
        self.visited.add(url)

    def record_action(self, key: str) -> None:
        self.acted.add(key)
        self.steps.append(key)
        self.repeat_counts[key] += 1
