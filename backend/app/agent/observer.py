from pathlib import Path
from app.core.config import settings


async def observe(page) -> dict:
    elements = await page.locator("a,button,input,select,textarea,[role=button],[role=link]").evaluate_all("els => els.slice(0, 100).map((e,i) => { e.setAttribute('data-agent-id', String(i)); const r=e.getBoundingClientRect(), s=getComputedStyle(e); const visible=r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'&&Number(s.opacity)>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth; const label=(e.labels?Array.from(e.labels).map(x=>x.innerText).join(' '):''); return {id:String(i), tag:e.tagName.toLowerCase(), type:e.type||'', form_submit:!!e.form&&e.type==='submit', label, text:(e.innerText||e.getAttribute('aria-label')||e.placeholder||e.name||'').trim().slice(0,120), href:e.href||'', disabled:!!e.disabled, visible, value:e.value||''} })")
    broken_images = await page.locator("img").evaluate_all("els => els.filter(e=>e.complete&&e.naturalWidth===0).map(e=>({src:e.currentSrc||e.src,alt:e.alt||''})).slice(0,30)")
    accessibility_violations = await scan_accessibility(page)
    return {"url": page.url, "title": await page.title(), "elements": [e for e in elements if e["visible"]], "body_text": (await page.locator("body").inner_text(timeout=settings.action_timeout_ms))[:4000], "broken_images": broken_images, "accessibility_violations": accessibility_violations}


async def scan_accessibility(page) -> list[dict]:
    """Run the bundled axe-core rules locally in the inspected browser tab."""
    try:
        loaded = await page.evaluate("typeof window.axe !== 'undefined'")
        if not loaded:
            await page.add_script_tag(path=str(Path(__file__).with_name("axe.min.js")))
        results = await page.evaluate("""async () => {
          if (document.fonts?.ready) await Promise.race([document.fonts.ready, new Promise(resolve => setTimeout(resolve, 1200))]);
          const report = await window.axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','best-practice']}});
          const pack = (v, needs_review=false) => ({id:v.id, impact:v.impact||'moderate', help:v.help, description:v.description, help_url:v.helpUrl, tags:v.tags, needs_review, nodes:v.nodes.slice(0,20).map(n=>({target:n.target, summary:n.failureSummary||''}))});
          const violations = report.violations.map(v => pack(v));
          // axe cannot always resolve text over images, gradients, or translucent layers;
          // those contrast checks are reported as incomplete and need human review.
          const contrastReview = report.incomplete.filter(v => v.id === 'color-contrast').map(v => pack(v, true));
          return [...violations, ...contrastReview];
        }""")
        return results[:100]
    except Exception as exc:
        return [{"id": "axe-scan-error", "impact": "minor", "help": "Accessibility scan could not complete", "description": str(exc)[:400], "help_url": "", "tags": [], "nodes": []}]
