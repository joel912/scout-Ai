import pytest
from playwright.async_api import async_playwright
from app.agent.action_executor import execute
from app.agent.decision_engine import decide
from app.agent.memory import AgentMemory
from app.agent.observer import observe
from app.agent.verifier import verify_action


@pytest.mark.asyncio
async def test_observe_decide_execute_verify_on_isolated_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.set_content('<title>Fixture</title><button id="go" onclick="document.querySelector(\'#result\').textContent=\'Ready\'">Check</button><p id="result">Waiting</p>')
        before = await observe(page)
        selected, decision = await decide(before, AgentMemory())
        assert selected and selected["action"] == "click"
        assert decision and decision["provider"] == "rules"
        result = await execute(page, selected, 2000)
        after = await observe(page)
        verified = verify_action(before, after, result["success"])
        assert result["success"] is True
        assert verified["verified"] is True
        assert "Ready" in after["body_text"]
        await browser.close()
