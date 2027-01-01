import asyncio
import csv
import io
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from app.agent.exploration_controller import controls, start_session
from app.core.config import settings
from app.database.db import SessionLocal
from app.models.models import Bug, SessionSnapshot, TestSession
from app.reporting.pdf_report import generate_pdf
from app.reporting.plain_language import beginner_details
from app.schemas.schemas import BugOut, SessionCreate, SessionOut
from app.services.url_policy import validate_public_url
from app.websocket.hub import hub

router = APIRouter(prefix="/api")


@router.post("/sessions", response_model=SessionOut, status_code=201)
async def create_session(payload: SessionCreate):
    try:
        url = await validate_public_url(str(payload.url))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    async with SessionLocal() as db:
        row = TestSession(target_url=url)
        db.add(row)
        await db.commit()
        await db.refresh(row)
    start_session(row.id, row.target_url, payload.max_actions)
    return row


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions():
    async with SessionLocal() as db:
        rows = (await db.execute(select(TestSession).order_by(TestSession.started_at.desc()).limit(100))).scalars().all()
        return list(rows)


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(session_id: str):
    async with SessionLocal() as db:
        row = await db.get(TestSession, session_id)
        if not row:
            raise HTTPException(404, "Session not found")
        return row


@router.get("/sessions/{session_id}/screenshot")
async def session_screenshot(session_id: str):
    async with SessionLocal() as db:
        snapshot = await db.get(SessionSnapshot, session_id)
        if not snapshot:
            raise HTTPException(404, "Screenshot not available")
        root = Path("artifacts").resolve()
        path = Path(snapshot.path).resolve()
        if root not in path.parents or not path.is_file():
            raise HTTPException(404, "Screenshot not available")
        return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/sessions/{session_id}/{command}")
async def control_session(session_id: str, command: str):
    if command not in {"pause", "resume", "stop"}:
        raise HTTPException(404, "Unknown command")
    async with SessionLocal() as db:
        row = await db.get(TestSession, session_id)
        if not row:
            raise HTTPException(404, "Session not found")
        ctl = controls.get(session_id)
        if ctl:
            if command == "pause":
                ctl.pause.clear(); row.status = "paused"
            elif command == "resume":
                ctl.pause.set(); row.status = "running"
            else:
                ctl.stop.set(); ctl.pause.set(); row.status = "stopping"
        await db.commit()
    await hub.publish(session_id, {"type": "status", "status": "stopping" if command == "stop" else command + "d"})
    return {"status": "ok", "command": command}


@router.get("/sessions/{session_id}/bugs", response_model=list[BugOut])
async def get_bugs(session_id: str):
    async with SessionLocal() as db:
        rows = (await db.execute(select(Bug).where(Bug.session_id == session_id).order_by(Bug.created_at.desc()))).scalars().all()
        result = []
        for bug in rows:
            data = BugOut.model_validate(bug).model_dump()
            details = beginner_details(bug)
            data.update({"plain_title": details["title"], "plain_explanation": details["explanation"], "suggested_fix": details["fix"], "priority_label": details["priority"]})
            result.append(data)
        return result


def _bug_signature(bug: Bug) -> tuple[str, str]:
    from urllib.parse import urlsplit
    parsed = urlsplit(bug.page_url)
    return (bug.title.casefold().strip(), (parsed.netloc + parsed.path).casefold().rstrip("/"))


@router.post("/sessions/{session_id}/rerun", response_model=SessionOut, status_code=201)
async def rerun_session(session_id: str):
    async with SessionLocal() as db:
        prior = await db.get(TestSession, session_id)
        if not prior:
            raise HTTPException(404, "Session not found")
        row = TestSession(target_url=prior.target_url)
        db.add(row)
        await db.commit()
        await db.refresh(row)
    start_session(row.id, row.target_url, settings.max_actions)
    return row


@router.get("/sessions/{session_id}/compare/{baseline_id}")
async def compare_sessions(session_id: str, baseline_id: str):
    async with SessionLocal() as db:
        current = await db.get(TestSession, session_id)
        baseline = await db.get(TestSession, baseline_id)
        if not current or not baseline:
            raise HTTPException(404, "Session not found")
        if current.target_url != baseline.target_url:
            raise HTTPException(400, "Sessions must test the same starting URL")
        current_bugs = (await db.execute(select(Bug).where(Bug.session_id == session_id))).scalars().all()
        baseline_bugs = (await db.execute(select(Bug).where(Bug.session_id == baseline_id))).scalars().all()
    current_by_sig = {_bug_signature(b): b for b in current_bugs}
    baseline_by_sig = {_bug_signature(b): b for b in baseline_bugs}
    fixed = [b.title for sig, b in baseline_by_sig.items() if sig not in current_by_sig]
    new = [b.title for sig, b in current_by_sig.items() if sig not in baseline_by_sig]
    unchanged = [b.title for sig, b in current_by_sig.items() if sig in baseline_by_sig]
    return {"baseline_session_id": baseline_id, "current_session_id": session_id, "fixed": fixed, "new": new, "unchanged": unchanged, "summary": f"{len(fixed)} fixed, {len(new)} new, {len(unchanged)} unchanged"}


@router.get("/bugs/{bug_id}/screenshot")
async def bug_screenshot(bug_id: str):
    async with SessionLocal() as db:
        bug = await db.get(Bug, bug_id)
        if not bug or not bug.screenshot_path:
            raise HTTPException(404, "Screenshot not found")
        root = Path("artifacts").resolve()
        path = Path(bug.screenshot_path).resolve()
        if root not in path.parents or not path.is_file():
            raise HTTPException(404, "Screenshot not found")
        return FileResponse(path, media_type="image/png", filename=f"{bug.id}.png")


@router.get("/sessions/{session_id}/report")
async def export_report(session_id: str, format: str = "json"):
    async with SessionLocal() as db:
        row = await db.get(TestSession, session_id)
        if not row:
            raise HTTPException(404, "Session not found")
        bugs = (await db.execute(select(Bug).where(Bug.session_id == session_id))).scalars().all()
        payload = {"session": {"id": row.id, "url": row.target_url, "status": row.status, "started_at": row.started_at.isoformat(), "actions": row.actions_count, "pages": row.pages}, "bugs": [BugOut.model_validate(b).model_dump(mode="json") for b in bugs]}
    if format == "csv":
        out = io.StringIO(); writer = csv.DictWriter(out, fieldnames=["id", "title", "severity", "confidence", "page_url", "description"]); writer.writeheader()
        for b in payload["bugs"]: writer.writerow({k: b[k] for k in writer.fieldnames})
        return StreamingResponse(iter([out.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=report-{session_id}.csv"})
    if format != "json":
        raise HTTPException(400, "format must be json or csv")
    return payload


@router.get("/sessions/{session_id}/report.pdf")
async def export_pdf_report(session_id: str):
    async with SessionLocal() as db:
        row = await db.get(TestSession, session_id)
        if not row:
            raise HTTPException(404, "Session not found")
        bugs = (await db.execute(select(Bug).where(Bug.session_id == session_id).order_by(Bug.created_at))).scalars().all()
        content = await asyncio.to_thread(generate_pdf, row, list(bugs))
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=scout-report-{session_id[:8]}.pdf"})


@router.websocket("/sessions/{session_id}/events")
async def session_events(websocket: WebSocket, session_id: str, after: int = 0):
    async with SessionLocal() as db:
        if not await db.get(TestSession, session_id):
            await websocket.close(code=4404); return
    await hub.connect(session_id, websocket)
    try:
        async with SessionLocal() as db:
            row = await db.get(TestSession, session_id)
            replay = [event for event in (row.events or []) if event.get("seq", 0) > after] if row else []
        for event in replay:
            await websocket.send_json(event)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await hub.disconnect(session_id, websocket)
