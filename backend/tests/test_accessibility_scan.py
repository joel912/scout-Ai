import pytest
from playwright.async_api import async_playwright
from app.agent.observer import scan_accessibility


@pytest.mark.asyncio
async def test_axe_reports_common_accessibility_defects():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.set_content('<html><body><img src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="><input id="search"><button><i aria-hidden="true">⚙</i></button></body></html>')
        violations = await scan_accessibility(page)
        ids = {v["id"] for v in violations}
        assert "image-alt" in ids
        assert "label" in ids
        assert "button-name" in ids
        await browser.close()
