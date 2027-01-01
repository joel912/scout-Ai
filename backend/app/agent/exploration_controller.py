import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlparse
from playwright.async_api import async_playwright
from sqlalchemy import select
from app.agent.decision_engine import decide
from app.agent.action_executor import execute
from app.agent.memory import AgentMemory
from app.agent.observer import observe
from app.agent.verifier import verify_action
from app.core.config import settings
from app.database.db import SessionLocal
from app.models.models import Bug, SessionSnapshot, TestSession
from app.services.url_policy import same_site, validate_public_url
from app.websocket.hub import hub


class SessionControls:
    def __init__(self) -> None:
        self.pause = asyncio.Event()
        self.pause.set()
        self.stop = asyncio.Event()


controls: dict[str, SessionControls] = {}
tasks: dict[str, asyncio.Task] = {}
logger = logging.getLogger(__name__)


def bug_capture_path(session_id: str) -> Path:
    return Path("artifacts") / session_id / f"bug-{uuid4().hex}.png"


def ignored_request(url: str, failure: str | None = None) -> bool:
    host = (urlparse(url).hostname or "").lower()
    telemetry = ("optimizely.com", "google-analytics.com", "googletagmanager.com", "analytics.google.com")
    blocked_by_agent = "ERR_BLOCKED_BY_CLIENT" in (failure or "") or "blockedbyclient" in (failure or "").lower()
    return blocked_by_agent or any(host == domain or host.endswith("." + domain) for domain in telemetry)


async def _emit(session_id: str, event: dict) -> None:
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    async with SessionLocal() as db:
        row = await db.get(TestSession, session_id)
        if row:
            events = row.events or []
            event["seq"] = (events[-1].get("seq", len(events)) if events else 0) + 1
            row.events = (events + [event])[-500:]
            await db.commit()
    await hub.publish(session_id, event)


async def _bug(session_id: str, title: str, description: str, severity: str, page, logs: list, steps: list, expected: str, actual: str, confidence: str = "confirmed", highlight_selectors: list[str] | None = None) -> None:
    async with SessionLocal() as db:
        existing = (await db.execute(select(Bug.id).where(Bug.session_id == session_id, Bug.title == title, Bug.page_url == page.url))).first()
        if existing:
            return
    shot = None
    try:
        path = bug_capture_path(session_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        shot = str(path)
        if highlight_selectors:
            await page.evaluate("""selectors => {
              const marked = [];
              for (const selector of selectors) {
                try {
                  for (const el of Array.from(document.querySelectorAll(selector)).slice(0, 5)) {
                    marked.push({el, outline:el.style.outline, outlineOffset:el.style.outlineOffset, boxShadow:el.style.boxShadow});
                    el.style.outline = '4px solid #e11d48';
                    el.style.outlineOffset = '3px';
                    el.style.boxShadow = '0 0 0 6px rgba(225,29,72,.16)';
                  }
                } catch (_) {}
              }
              window.__scoutReportMarks = marked;
              if (marked[0]) marked[0].el.scrollIntoView({block:'center', inline:'center'});
            }""", highlight_selectors)
        await page.screenshot(path=shot, full_page=True, timeout=5000)
    except Exception:
        shot = None
    finally:
        try:
            await page.evaluate("""() => { for (const mark of (window.__scoutReportMarks||[])) { mark.el.style.outline=mark.outline; mark.el.style.outlineOffset=mark.outlineOffset; mark.el.style.boxShadow=mark.boxShadow; } delete window.__scoutReportMarks; }""")
        except Exception:
            pass
    async with SessionLocal() as db:
        db.add(Bug(session_id=session_id, title=title, description=description, severity=severity, confidence=confidence, page_url=page.url, steps=steps, expected=expected, actual=actual, screenshot_path=shot, logs=logs[-20:]))
        await db.commit()
    await _emit(session_id, {"type": "bug", "title": title, "severity": severity, "page_url": page.url})


async def run_session(session_id: str, target_url: str, max_actions: int) -> None:
    control = controls[session_id]
    console_logs: list[dict] = []
    failed_requests: list[dict] = []
    responses: list[dict] = []
    processed_response_count = 0
    processed_failure_count = 0
    memory = AgentMemory()
    async def status(value: str) -> None:
        async with SessionLocal() as db:
            row = await db.get(TestSession, session_id)
            if row:
                row.status = value
                if value in {"completed", "stopped", "failed"}:
                    row.ended_at = datetime.now(timezone.utc)
                await db.commit()
        await _emit(session_id, {"type": "status", "status": value})

    await status("running")
    try:
        await validate_public_url(target_url)
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=settings.headless)
            context = await browser.new_context(ignore_https_errors=False, viewport={"width": 1365, "height": 900})
            page = await context.new_page()
            page.set_default_timeout(settings.action_timeout_ms)
            page.on("console", lambda msg: console_logs.append({"type": msg.type, "text": msg.text[:500]}) if msg.type == "error" else None)
            page.on("requestfailed", lambda req: failed_requests.append({"url": req.url, "failure": req.failure}))
            page.on("response", lambda res: responses.append({"url": res.url, "status": res.status}) if res.status >= 400 else None)
            async def guard(route):
                try:
                    await validate_public_url(route.request.url)
                    await route.continue_()
                except Exception:
                    await route.abort("blockedbyclient")
            await context.route("**/*", guard)
            await page.goto(target_url, wait_until="domcontentloaded", timeout=settings.navigation_timeout_ms)
            for step in range(max_actions):
                if control.stop.is_set():
                    break
                await control.pause.wait()
                observation = await observe(page)
                # Keep this run scoped to the hostname the user supplied. Public
                # links are not automatically in-scope just because they are safe.
                observation["elements"] = [e for e in observation["elements"] if not e.get("href") or same_site(target_url, e["href"])]
                state_id = memory.record_page(observation["url"], observation.get("title", ""), observation.get("elements", []))
                folder = Path("artifacts") / session_id
                folder.mkdir(parents=True, exist_ok=True)
                latest_shot = str(folder / "latest.png")
                try:
                    await page.screenshot(path=latest_shot, full_page=False, timeout=5000)
                    async with SessionLocal() as db:
                        snapshot = await db.get(SessionSnapshot, session_id)
                        if snapshot:
                            snapshot.path = latest_shot
                        else:
                            db.add(SessionSnapshot(session_id=session_id, path=latest_shot))
                        await db.commit()
                except Exception:
                    pass
                async with SessionLocal() as db:
                    row = await db.get(TestSession, session_id)
                    if row:
                        row.current_url = observation["url"]
                        row.pages = sorted(set((row.pages or []) + [observation["url"]]))
                        await db.commit()
                await _emit(session_id, {"type": "observation", "url": observation["url"], "title": observation["title"], "state_id": state_id, "step": step + 1, "pages": len(memory.visited), "coverage": memory.coverage})
                impact_severity = {"critical": "critical", "serious": "high", "moderate": "medium", "minor": "low"}
                for violation in observation.get("accessibility_violations", []):
                    if violation["id"] == "axe-scan-error":
                        await _emit(session_id, {"type": "activity", "message": violation["description"]})
                        continue
                    nodes = violation.get("nodes", [])
                    selectors = [", ".join(node.get("target", [])) for node in nodes]
                    description = f"{violation.get('description','')} Rule: {violation['id']}. Affected element selectors: {', '.join(selectors[:8]) or 'not provided'}."
                    needs_review = bool(violation.get("needs_review"))
                    actual = f"axe-core flagged {len(nodes)} affected element(s) for review: {', '.join(selectors[:8]) or 'details unavailable'}." if needs_review else f"axe-core reported {len(nodes)} affected element(s): {', '.join(selectors[:8]) or 'details unavailable'}."
                    await _bug(session_id, f"Accessibility: {violation.get('help') or violation['id']}", description, impact_severity.get(violation.get("impact"), "medium"), page, [{"source": "axe-core", "rule": violation["id"], "impact": violation.get("impact"), "tags": violation.get("tags"), "help_url": violation.get("help_url"), "nodes": nodes, "needs_review": needs_review}], memory.steps[-5:], f"The page should satisfy accessibility rule {violation['id']}.", actual, "potential" if needs_review else "confirmed", highlight_selectors=selectors[:5])
                for image in observation.get("broken_images", []):
                    await _bug(session_id, "Broken image resource", f"Image failed to load: {image['src']}", "low", page, failed_requests[-10:], memory.steps[-5:], "The image should load successfully.", f"Image has zero natural width: {image['src']}", "potential")
                selected, decision = await decide(observation, memory)
                if not selected:
                    await _emit(session_id, {"type": "activity", "message": "No further safe, unvisited controls found."})
                    break
                await _emit(session_id, {"type": "decision", "decision": decision})
                before = observation
                pages_before = set(context.pages)
                result = await execute(page, selected, settings.action_timeout_ms)
                action_ok = result["success"]
                error_text = result["error"]
                new_pages = [candidate for candidate in context.pages if candidate not in pages_before]
                if new_pages:
                    popup = new_pages[-1]
                    try:
                        await validate_public_url(popup.url)
                        if not same_site(target_url, popup.url):
                            raise ValueError("Opened page is outside the starting website")
                        page = popup
                        await _emit(session_id, {"type": "activity", "message": f"Following newly opened page: {page.url}"})
                    except Exception as exc:
                        await popup.close()
                        action_ok = False
                        error_text = f"Blocked new page destination: {exc}"
                after = await observe(page) if action_ok else before
                next_state_id = memory.record_page(after["url"], after.get("title", ""), after.get("elements", []))
                transition = memory.record_transition(state_id, next_state_id, selected["action"], selected.get("text") or selected["tag"])
                await _emit(session_id, {"type": "transition", **transition, "coverage": memory.coverage})
                verification = verify_action(before, after, action_ok)
                memory.record_action(selected["key"])
                async with SessionLocal() as db:
                    row = await db.get(TestSession, session_id)
                    if row:
                        row.actions_count += 1
                        await db.commit()
                await _emit(session_id, {"type": "action", "action": selected["action"], "target": selected.get("text") or selected["tag"], "url": page.url, "success": action_ok, "error": error_text, "verification": verification["result"]})
                if not action_ok:
                    target_name = selected.get("text") or selected.get("label") or selected.get("tag", "control")
                    await _bug(session_id, f"Interactive element did not respond: {target_name}", f"Scout could not {selected['action']} the control '{target_name}'. Browser detail: {error_text}", "medium", page, console_logs + failed_requests, memory.steps[-5:], "The visible control should accept the selected interaction.", error_text or "Playwright could not complete the interaction.", "potential")
                if page.url != before["url"]:
                    try:
                        await validate_public_url(page.url)
                        if not same_site(target_url, page.url):
                            raise ValueError("Navigation left the starting website")
                    except Exception:
                        await _bug(session_id, "Navigation redirected to a blocked destination", "A page interaction attempted to navigate outside the permitted public URL space.", "high", page, responses[-10:], memory.steps[-5:], "Navigation stays on a public destination.", page.url)
                        break
                new_errors = responses[processed_response_count:]
                processed_response_count = len(responses)
                for item in new_errors:
                    if item["status"] >= 500:
                        await _bug(session_id, f"Server returned HTTP {item['status']}", "A page resource returned a server error during exploration.", "high", page, [item], memory.steps[-5:], "The requested resource should load successfully.", f"HTTP {item['status']} for {item['url']}")
                    elif item["status"] >= 400:
                        await _bug(session_id, f"Request returned HTTP {item['status']}", "A page resource returned a client error during exploration.", "low", page, [item], memory.steps[-5:], "The requested resource should load successfully.", f"HTTP {item['status']} for {item['url']}", "potential")
                for log in console_logs[-2:]:
                    if "favicon" not in log["text"].lower() and "ERR_BLOCKED_BY_CLIENT" not in log["text"]:
                        await _bug(session_id, "JavaScript console error", log["text"], "medium", page, [log], memory.steps[-5:], "The page should run without uncaught JavaScript errors.", log["text"], "potential")
                console_logs.clear()
                new_failed_requests = failed_requests[processed_failure_count:]
                processed_failure_count = len(failed_requests)
                for request in new_failed_requests:
                    if ignored_request(request["url"], request.get("failure")):
                        continue
                    await _bug(session_id, f"Failed network request: {request['url'][:100]}", str(request.get("failure") or "The request failed."), "medium", page, [request], memory.steps[-5:], "The resource request should complete.", f"Request failed for {request['url']}", "potential")
                if len(failed_requests) > 100:
                    del failed_requests[:-40]
                    processed_failure_count = len(failed_requests)
                if len(responses) > 200:
                    del responses[:-80]
                    processed_response_count = len(responses)
            await browser.close()
        await status("stopped" if control.stop.is_set() else "completed")
    except Exception as exc:
        logger.exception("Exploration session %s failed", session_id)
        detail = str(exc) or repr(exc)
        await _emit(session_id, {"type": "error", "message": f"{type(exc).__name__}: {detail}"[:500]})
        await status("failed")
    finally:
        controls.pop(session_id, None)
        tasks.pop(session_id, None)


def start_session(session_id: str, target_url: str, max_actions: int) -> None:
    controls[session_id] = SessionControls()
    tasks[session_id] = asyncio.create_task(run_session(session_id, target_url, max_actions))
