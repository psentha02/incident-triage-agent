from pathlib import Path

HTML = Path("static/index.html").read_text()


def test_no_html_injection_or_external_assets():
    for banned in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write",
                   "<script src", "<link", "http://", "https://"):
        assert banned not in HTML
