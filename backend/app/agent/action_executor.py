from app.services.url_policy import validate_public_url


async def execute(page, selected: dict, timeout_ms: int) -> dict:
    """Execute only the action types emitted by the policy, using a fresh locator."""
    locator = page.locator(f'[data-agent-id="{selected["id"]}"]').first
    before_url = page.url
    try:
        if selected["action"] == "click":
            if selected.get("href"):
                await validate_public_url(selected["href"])
            await locator.click(timeout=timeout_ms)
        elif selected["action"] == "fill":
            marker = (selected.get("type", "") + selected.get("text", "")).lower()
            value = selected.get("value") or ("test@example.com" if "email" in marker else "Example test value")
            await locator.fill(value, timeout=timeout_ms)
        elif selected["action"] == "search":
            await locator.fill(selected.get("value") or "accessibility test", timeout=timeout_ms)
            await locator.press("Enter", timeout=timeout_ms)
        elif selected["action"] == "select":
            options = await locator.locator("option").evaluate_all("os => os.map(o=>o.value).filter(Boolean)")
            if options:
                await locator.select_option(options[0], timeout=timeout_ms)
            else:
                return {"success": False, "error": "No enabled option was available"}
        else:
            return {"success": False, "error": "Action is not allowlisted"}
        await page.wait_for_timeout(200)
        return {"success": True, "error": "", "before_url": before_url, "after_url": page.url}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:400], "before_url": before_url, "after_url": page.url}
