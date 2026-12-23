"""Run the classroom demo in isolated Chrome and Edge profiles (requires Playwright)."""

import argparse
import json
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8765"
SCHEME = "chrome-extension://"
LAB = (ROOT / "extension/demo_interception_lab.html").as_uri()


def health():
    with urlopen(f"{API}/health", timeout=1) as response:
        return json.load(response)


@contextmanager
def backend(log_path):
    try:
        health()
    except URLError:
        pass
    else:
        raise RuntimeError("Port 8765 is already serving an API. Stop it before rehearsing.")
    with log_path.open("ab") as log, subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.server:app", "--host", "127.0.0.1", "--port", "8765"],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
    ) as process:
        try:
            deadline = time.monotonic() + 20
            while True:
                try:
                    status = health()
                    break
                except URLError:
                    if process.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError(f"API did not start. See {log_path}") from None
                    time.sleep(0.2)
            if status["status"] != "ok" or not status["engine"]["loaded"]:
                raise RuntimeError(f"Model failed to load: {status['engine']}")
            yield status["engine"]
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


@contextmanager
def launch(playwright, profile, channel):
    with subprocess.Popen(
        ["node", str(ROOT / "tests/launch_rehearsal_browser.cjs"),
         channel, str(profile), str(ROOT / "extension")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as launcher:
        try:
            ready = launcher.stdout.readline()
            if not ready:
                raise RuntimeError(f"Unable to load the unpacked extension in {channel}")
            endpoint = json.loads(ready)
            browser = playwright.chromium.connect_over_cdp(endpoint["endpoint"])
            context = browser.contexts[0]
            prefix = f"{SCHEME}{endpoint['id']}/"

            def local_fixture(route):
                if route.request.url.startswith(f"{API}/"):
                    route.continue_()
                else:
                    route.fulfill(
                        status=200,
                        content_type="text/html",
                        body="<title>Local rehearsal fixture</title><p id='fixture'>Local fixture</p>",
                    )

            context.route("http://**", local_fixture)
            context.route("https://**", local_fixture)
            yield context, prefix
        finally:
            launcher.stdin.close()
            launcher.wait(timeout=15)


def exercise(context, prefix, *, online):
    page = context.new_page()
    popup = context.new_page()
    try:
        popup.goto(f"{prefix}popup.html")
        status = "ML 後端已連線" if online else "離線規則模式"
        expect(popup.locator("#backendStatus")).to_contain_text(status)
        page.goto(LAB)
        fixture = page.locator(".danger.demo-link").first
        original = fixture.get_attribute("href")
        started = time.perf_counter()
        fixture.evaluate("(element) => element.click()")
        page.locator("#engineMode").wait_for(state="visible", timeout=5000)
        elapsed = round(1000 * (time.perf_counter() - started), 2)
        engine = "Hybrid Stacking ML" if online else "離線規則引擎"
        expect(page.locator("#engineMode")).to_contain_text(engine)
        assert page.url.startswith(f"{prefix}blocked.html?")
        expect(page.locator("#blockedUrl")).to_have_text(original)
        score = page.locator("#riskScore").inner_text()

        # The trusted control is served by the fixture handler, never by the public site.
        page.goto(LAB)
        page.locator(".safe.demo-link").first.evaluate("(element) => { element.target = '_self'; element.click(); }")
        expect(page.locator("#fixture")).to_have_text("Local fixture")
        verdict = popup.evaluate(
            """async (url) => {
                const [tab] = await chrome.tabs.query({url});
                const state = await chrome.runtime.sendMessage({
                    type: "GET_POPUP_STATE", tabId: tab.id, tabUrl: url
                });
                return [state.tabResult.verdict, state.tabResult.whitelisted,
                        state.tabResult.backendOnline];
            }""",
            page.url,
        )
        assert verdict == ["safe", True, online], verdict
        # All content is supplied locally. The form is disabled and never submitted.
        dom_url = "https://www.google.com/fixture"
        page.route(dom_url, lambda route: route.fulfill(
            content_type="text/html",
            body=('<meta http-equiv="refresh" content="600">'
                  '<iframe hidden></iframe>'
                  '<form action="https://other.invalid/" onsubmit="return false">'
                  '<input disabled type="password"><button disabled>Test</button></form>')))
        start_dom = time.perf_counter()
        page.goto(dom_url, wait_until="commit")
        page.locator("#engineMode").wait_for(state="visible", timeout=5000)
        dom_elapsed = round(1000 * (time.perf_counter() - start_dom), 2)
        expect(page.locator("#engineMode")).to_contain_text(engine)
        expect(page.locator("#blockedUrl")).to_have_text(dom_url)
        return {"redirect_ms": elapsed, "high_risk_redirect": True, "engine": engine,
                "risk_score": score, "trusted_passed": True, "dom_redirect_ms": dom_elapsed}
    finally:
        popup.close()
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--channels", nargs="+", choices=["chrome", "msedge"], default=["chrome", "msedge"])
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")

    def measure(context, prefix, *, online):
        trials = []
        for _ in range(args.repeat):
            try:
                trials.append(exercise(context, prefix, online=online))
            except Exception as exc:
                trials.append({"error": str(exc)[:500]})
        successes = [t for t in trials if t.get("high_risk_redirect")]
        return {**(successes[0] if successes else {}), "trials": trials,
                "passed": len(successes), "attempts": len(trials)}

    args.output.parent.mkdir(parents=True, exist_ok=True)
    log_path = args.output.with_suffix(".backend.log")
    log_path.write_bytes(b"")
    result = {"browsers": {}}
    with (
        TemporaryDirectory(prefix="extension-rehearsal-", dir=args.output.parent) as profiles,
        sync_playwright() as playwright,
        ExitStack() as stack,
    ):
        browsers = {}
        for channel in args.channels:
            context, prefix = stack.enter_context(launch(playwright, Path(profiles) / channel, channel))
            browsers[channel] = context, prefix
            result["browsers"][channel] = {"version": context.pages[0].evaluate("navigator.userAgent")}
        with backend(log_path) as engine:
            result["backend"] = engine
            for name, (context, prefix) in browsers.items():
                print(f"{name}: testing online protection", flush=True)
                result["browsers"][name]["online"] = measure(context, prefix, online=True)
        for name, (context, prefix) in browsers.items():
            print(f"{name}: testing with FastAPI stopped", flush=True)
            result["browsers"][name]["offline"] = measure(context, prefix, online=False)
        with backend(log_path):
            for name, (context, prefix) in browsers.items():
                print(f"{name}: testing after FastAPI restart", flush=True)
                result["browsers"][name]["reconnected"] = measure(context, prefix, online=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if any(b[mode]["passed"] != args.repeat for b in result["browsers"].values()
           for mode in ("online", "offline", "reconnected")):
        raise SystemExit("Some browser trials failed. See output JSON.")


if __name__ == "__main__":
    main()
