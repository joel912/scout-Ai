from io import BytesIO
from types import SimpleNamespace
from pypdf import PdfReader
from app.reporting.pdf_report import _steps, generate_pdf


def test_pdf_report_contains_plain_language_finding_details():
    session = SimpleNamespace(target_url="https://example.com", status="completed", pages=["https://example.com"], actions_count=2)
    bug = SimpleNamespace(
        title="Accessibility: Images must have alternative text", severity="critical", confidence="confirmed",
        page_url="https://example.com", logs=[{"rule": "image-alt", "nodes": [{"target": ["#hero"]}]}],
        description="Images must have useful text alternatives.", steps=[], expected="Images should have text alternatives.",
        actual="The hero image has no alternative text.", screenshot_path=None,
    )
    content = generate_pdf(session, [bug])
    reader = PdfReader(BytesIO(content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert content.startswith(b"%PDF")
    assert "Simple website test report" in text
    assert "A screen reader cannot tell someone what the picture shows." in text
    assert "What to do next" in text
    assert "Add a short alt description" in text
    assert "#hero" not in text


def test_report_does_not_claim_every_screenshot_has_a_red_outline():
    bug = SimpleNamespace(page_url="https://example.com", logs=[{"url": "https://example.com/app.js", "status": 404}], screenshot_path="/not-used.png")
    assert "red outline" not in " ".join(_steps(bug)).lower()
    assert "Compare the attached screenshot" in _steps(bug)[1]


def test_beginner_details_includes_network_http_and_console_details():
    from app.reporting.plain_language import beginner_details

    net = SimpleNamespace(title="Failed network request: https://example.com/a.js", description="ERR_FAILED", severity="medium", confidence="potential", page_url="https://example.com", logs=[{"url": "https://example.com/a.js", "failure": "net::ERR_FAILED"}])
    http = SimpleNamespace(title="Request returned HTTP 404", description="Client error", severity="low", confidence="potential", page_url="https://example.com", logs=[{"url": "https://example.com/missing", "status": 404}])
    js = SimpleNamespace(title="JavaScript console error", description="Boom", severity="medium", confidence="potential", page_url="https://example.com", logs=[{"type": "error", "text": "TypeError: x is undefined"}])
    assert "https://example.com/a.js" in beginner_details(net)["explanation"]
    assert "404" in beginner_details(http)["explanation"]
    assert "https://example.com/missing" in beginner_details(http)["explanation"]
    assert "TypeError: x is undefined" in beginner_details(js)["explanation"]
