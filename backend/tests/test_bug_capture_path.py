from app.agent.exploration_controller import bug_capture_path, ignored_request


def test_bug_screenshots_get_distinct_paths():
    first = bug_capture_path("session-id")
    second = bug_capture_path("session-id")
    assert first.parent == second.parent
    assert first != second


def test_agent_blocked_and_analytics_requests_are_not_reported_as_bugs():
    assert ignored_request("https://298279967.log.optimizely.com/event")
    assert ignored_request("https://cdn.example.com/script.js", "net::ERR_BLOCKED_BY_CLIENT.Inspector")
    assert not ignored_request("https://the-internet.herokuapp.com/broken-resource", "net::ERR_FAILED")
