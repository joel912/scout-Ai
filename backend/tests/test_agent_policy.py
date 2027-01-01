from app.agent.decision_engine import safe_candidates
from app.agent.memory import AgentMemory


def test_decision_candidates_are_visible_and_safe():
    observation = {"url": "https://example.com", "elements": [
        {"id": "1", "tag": "button", "text": "Continue", "visible": True, "disabled": False},
        {"id": "2", "tag": "button", "text": "Delete account", "visible": True, "disabled": False},
        {"id": "3", "tag": "input", "type": "password", "text": "password", "visible": True, "disabled": False},
        {"id": "4", "tag": "input", "type": "email", "text": "Email", "visible": True, "disabled": False},
    ]}
    candidates = safe_candidates(observation, set())
    assert [c["id"] for c in candidates] == ["1", "4"]
    assert candidates[1]["action"] == "fill"


def test_memory_prevents_repeating_control():
    obs = {"url": "https://example.com", "elements": [{"id": "1", "tag": "button", "text": "Next", "visible": True, "disabled": False}]}
    memory = AgentMemory()
    first = safe_candidates(obs, memory.acted)
    memory.record_action(first[0]["key"])
    assert safe_candidates(obs, memory.acted) == []


def test_filter_input_uses_a_visible_page_label_instead_of_hiding_all_results():
    observation = {"url": "https://example.com/", "elements": [
        {"id": "2", "tag": "a", "text": "A/B Testing", "href": "https://example.com/ab", "visible": True, "disabled": False},
        {"id": "3", "tag": "input", "type": "text", "label": "Filter examples", "text": "Type a name", "visible": True, "disabled": False},
    ]}
    candidate = safe_candidates(observation, set())[-1]
    assert candidate["action"] == "search"
    assert candidate["value"] == "A/B Testing"


def test_search_without_links_gets_query_and_submits_on_enter():
    observation = {"url": "https://example.com/", "elements": [
        {"id": "1", "tag": "input", "type": "search", "label": "Search", "text": "", "visible": True, "disabled": False},
    ]}
    candidate = safe_candidates(observation, set())[0]
    assert candidate["action"] == "search"
    assert candidate["value"]
