"""Browser tests against the built dashboard: cd web && npm run build, then pytest e2e."""
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from backcheck import db
from backcheck.agents import Result, RulesAgent
from backcheck.generate import generate
from backcheck.replay import replay

ROOT = Path(__file__).resolve().parent.parent
SHOTS = os.environ.get("E2E_SHOTS")


class Cautious(RulesAgent):
    """A second agent for the comparison page: passes every large amount to a person."""

    model = "rules-cautious"
    prompt_hash = "cautious"

    def decide(self, snap):
        if snap.case["amount_paise"] > 500_000:
            return Result("escalate", "large amount")
        return super().decide(snap)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(url):
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except urllib.error.HTTPError:
            return  # it answered; 401 is expected
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"{url} did not start")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("e2e") / "e2e.db")
    conn = db.connect(path)
    generate(conn, count=300)
    replay(conn, RulesAgent())
    replay(conn, Cautious())
    conn.close()
    api_port, web_port = free_port(), free_port()
    env = {**os.environ, "BACKCHECK_DB": path, "BACKCHECK_TOKEN": "t0ken", "BACKCHECK_PASSWORD": "pa55",
           "BACKCHECK_API": f"http://127.0.0.1:{api_port}"}
    servers = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "backcheck.api:app", "--port", str(api_port)],
                         cwd=ROOT, env=env),
        subprocess.Popen(["node_modules/.bin/next", "start", "-H", "127.0.0.1", "-p", str(web_port)],
                         cwd=ROOT / "web", env=env),
    ]
    try:
        wait_for(f"http://127.0.0.1:{api_port}/api/runs")
        wait_for(f"http://127.0.0.1:{web_port}/")
        yield f"http://127.0.0.1:{web_port}"
    finally:
        for server in servers:
            server.terminate()
        for server in servers:
            server.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_page(browser, site, width=1280, scheme="light"):
    context = browser.new_context(base_url=site, viewport={"width": width, "height": 900}, color_scheme=scheme,
                                  http_credentials={"username": "me", "password": "pa55"})
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    return page


def shot(page, name):
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{name}.png")


def fits(page):
    return not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")


def test_password_is_required(browser, site):
    page = browser.new_page()
    assert page.goto(site).status == 401
    page.close()


def test_report_then_review_moves_to_the_next_case(browser, site):
    page = open_page(browser, site)
    page.goto("/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("before it touches")
    shot(page, "home")
    page.get_by_role("link", name="Run 1", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("automate")
    shot(page, "run")
    page.get_by_role("link", name="Review the").click()
    case = page.get_by_role("region", name="Case ")
    expect(case).to_contain_text("Nothing after this is shown to the agent")
    first = case.get_attribute("aria-label")
    shot(page, "review")
    page.get_by_role("button", name="The agent").click()
    expect(case).not_to_have_attribute("aria-label", first)
    expect(page.get_by_text("1 of ")).to_be_visible()
    expect(page.get_by_text("Agent was right")).to_have_count(1)
    assert page.errors == []


def test_filter_and_compare(browser, site):
    page = open_page(browser, site)
    page.goto("/runs/1/review")
    page.get_by_role("link", name="Not delivered", exact=True).click()
    expect(page.get_by_role("region", name="Case ").get_by_role("heading", level=2)).to_contain_text("Not delivered")
    page.get_by_role("link", name="Compare").click()
    expect(page.get_by_text("Passed to a person")).to_be_visible()
    expect(page.get_by_role("heading", level=2)).to_contain_text("answered differently")
    shot(page, "compare")
    page.goto("/runs/999")
    expect(page.get_by_role("heading", name="Not found")).to_be_visible()
    assert page.errors == []


def test_plan_all_cases_and_download(browser, site):
    page = open_page(browser, site)
    page.goto("/runs/1")
    page.get_by_role("link", name="Plan the rollout").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("95%")
    page.get_by_role("group", name="How sure").get_by_role("link", name="90%").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("90%")
    page.get_by_role("group", name="Fewest cases").get_by_role("link", name="10", exact=True).click()
    expect(page.get_by_role("group", name="Fewest cases").get_by_role("link", name="10", exact=True)).to_have_attribute("aria-current", "true")
    expect(page.get_by_role("heading", level=1)).to_contain_text("90%")
    expect(page.get_by_text("Always a person").first).to_be_visible()
    shot(page, "plan")
    page.goto("/runs/1/plan?bar=7&min=abc")  # not offered: falls back
    expect(page.get_by_role("heading", level=1)).to_contain_text("95%")
    page.get_by_role("link", name="All cases").click()
    expect(page.get_by_text("cases in case order")).to_be_visible()
    expect(page.get_by_role("region", name="Case ")).to_contain_text("What the agent looked up")
    shot(page, "all")
    with page.expect_download() as download:
        page.get_by_role("link", name="Download CSV").click()
    assert download.value.suggested_filename == "backcheck-run-1.csv"
    assert Path(download.value.path()).read_text().startswith("case,reason,")
    page.goto("/runs/1")
    page.emulate_media(media="print")
    expect(page.get_by_role("navigation").first).to_be_hidden()
    shot(page, "print")
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_phone_width_never_scrolls_sideways(browser, site, scheme):
    page = open_page(browser, site, width=360, scheme=scheme)
    for path in ("/", "/runs/1", "/runs/1/review", "/runs/1/plan", "/compare"):
        page.goto(path)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert fits(page), path
    page.goto("/runs/1/review")
    shot(page, f"phone-{scheme}")
    page.goto("/runs/1/plan")
    shot(page, f"plan-{scheme}")
