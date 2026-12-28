import json
import shutil
import subprocess
from pathlib import Path

import pytest

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")

HTML = Path("static/index.html").read_text()


def test_no_html_injection_or_external_assets():
    for banned in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write",
                   "<script src", "<link", "http://", "https://"):
        assert banned not in HTML


def run_scenario(name):
    out = subprocess.run(["node", "tests/dashboard_harness.js", name],
                         capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


@needs_node
def test_eval_load_failure_stays_visible_when_live_figures_load():
    assert "Could not load the eval report. boom" in run_scenario("eval-error")


@needs_node
def test_report_cannot_be_edited_while_triage_runs():
    assert run_scenario("typing-during-triage") == {"during": True, "after": False}
