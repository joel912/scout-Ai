def verify_action(before: dict, after: dict, action_succeeded: bool) -> dict:
    """Return an observation based verification result without assuming app intent."""
    changed_url = before.get("url") != after.get("url")
    changed_title = before.get("title") != after.get("title")
    changed_text = before.get("body_text") != after.get("body_text")
    changed_controls = before.get("elements") != after.get("elements")
    changed = changed_url or changed_title or changed_text or changed_controls
    return {"action_succeeded": action_succeeded, "page_changed": changed, "url_changed": changed_url, "verified": action_succeeded and changed, "result": "state_changed" if changed else "no_observable_change"}
