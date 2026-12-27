#!/usr/bin/env python3
"""Local-only browser acceptance test. Every case gets a fresh process and database."""
from contextlib import contextmanager, ExitStack
from itertools import product
from pathlib import Path
import os
import sys
import re
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PYTHON = sys.executable


@contextmanager
def local_server():
    with tempfile.TemporaryDirectory(prefix="retreat-browser-") as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GF_", "UVICORN_"))}
        env.update(GF_DB=f"{directory}/test.db", GF_SECRET=secrets.token_urlsafe(32),
                   GF_BASE_URL=url, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.Popen(
            [str(PYTHON), "-m", "uvicorn", "gemeinsam_finanziert.app:app",
             "--fd", str(sock.fileno()), "--no-access-log", "--log-level", "warning"],
            cwd=PROJECT, env=env, pass_fds=(sock.fileno(),),
        )
        try:
            opener = build_opener(ProxyHandler({}))
            deadline = time.monotonic() + 15
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    with opener.open(url + "/healthz", timeout=.4) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError("The test instance did not start")
            yield url
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def submit(page, action):
    with page.expect_response(lambda r: r.request.method == "POST" and
                              r.url.split("?")[0].endswith(action)) as result:
        page.locator(f'form[action="{action}"] button[type=submit]').click()
    assert result.value.status in (200, 303), (action, result.value.status)


def check_layout(page, lang):
    expect(page.locator("html")).to_have_attribute("lang", lang)
    page.evaluate("document.fonts.ready")
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 1, f"page overflows viewport by {overflow}px"


def edit_pledge(page, item, amount):
    card = page.locator(f"#posten-{item}")
    form = card.locator('form[action="/bereitschaft"]')
    if not form.is_visible():
        card.locator("details").filter(has=page.locator('form[action="/bereitschaft"]')).locator("summary").click()
    form.locator('input[name="betrag"]').fill(str(amount))
    with page.expect_response(lambda r: r.request.method == "POST" and
                              r.url.split("?")[0].endswith("/bereitschaft")) as result:
        form.locator("button[type=submit]").click()
    assert result.value.status in (200, 303)
    if amount:
        expect(card.locator("summary").first).to_contain_text(f"{amount} €")
    else:
        expect(card.locator("summary").first).not_to_contain_text("27 €")


def scenario(browser, lang, width, javascript, theme):
    with local_server() as base, ExitStack() as stack:
        failures = []

        def page_for_user():
            context = browser.new_context(java_script_enabled=javascript,
                                          viewport={"width": width, "height": 830},
                                          locale="de-AT" if lang == "de" else "en-GB")
            stack.callback(context.close)
            context.set_default_timeout(5000)
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(base + "/") else route.abort())
            page = context.new_page()
            page.on("pageerror", lambda e: failures.append(str(e)))
            page.on("response", lambda r: failures.append(r.status) if r.status >= 400 else None)
            return page

        admin = page_for_user()
        admin.goto(base + "/?lang=" + lang)
        expect(admin.locator("h1")).to_contain_text("Willkommen" if lang == "de" else "Welcome")
        check_layout(admin, lang)
        admin.locator("#einr-titel").fill("Testprojekt 408")
        admin.locator("#einr-name").fill("TestAdmin")
        admin.locator(f'input[name=theme][value="{theme}"]').check(force=True)
        submit(admin, "/einrichten")
        expect(admin.locator("h1")).to_contain_text("Testprojekt 408")
        check_layout(admin, lang)
        admin.locator('form[action="/admin"] button').click()
        expect(admin.locator("h1")).to_have_text("Verwaltung" if lang == "de" else "Administration")
        for title in ["Testitem A", "Testitem B"]:
            admin.locator("#posten-titel").fill(title)
            submit(admin, "/admin/posten")
            expect(admin.locator("#link-posten")).to_contain_text(title)
        admin.locator("#link-name").fill("TestMember")
        submit(admin, "/admin/link")
        link = admin.locator('input[data-kopierlink][value*="/persoenlicherlink/"]').input_value()
        assert link.startswith(base + "/persoenlicherlink/")
        check_layout(admin, lang)
        member = page_for_user()
        member.goto(link + "?lang=" + lang)
        expect(member.locator("h1")).to_contain_text("TestMember")
        check_layout(member, lang)
        submit(member, "/ankommen/abschluss")
        expect(member.locator(".posten")).to_have_count(2)
        expect(member.locator('a[href="/admin"], form[action$="/ziel"]')).to_have_count(0)
        check_layout(member, lang)
        # No navigation or reload here. The total must update from the save itself.
        edit_pledge(member, 1, 17)
        totals = member.locator(".zusammenfassung")
        expect(totals).not_to_be_visible()
        edit_pledge(member, 2, 24)
        expect(totals).to_be_visible()
        expect(totals).to_contain_text("41 €")
        edit_pledge(member, 2, 27)
        expect(totals).to_contain_text("44 €")
        expect(totals).not_to_contain_text("41 €")
        edit_pledge(member, 2, 0)
        expect(totals).not_to_be_visible()
        admin.goto(base + "/")
        admin.locator("#ziel-1").fill("60")
        submit(admin, "/posten/1/ziel")
        expect(admin.locator("#posten-1 .posten__phase")).to_contain_text("60 €")
        member.reload()
        expect(member.locator("#posten-1 .posten__anteil-wert")).to_have_text("17 €")
        check_layout(member, lang)

        public = page_for_user()
        public.goto(base + "/uebersicht?lang=" + lang)
        expect(public.locator(".posten")).to_have_count(2)
        expect(public.locator("#posten-1")).to_contain_text("60 €")
        expect(public.locator("main")).not_to_contain_text(re.compile(r"TestAdmin|TestMember|17\s*€"))
        expect(public.locator("main form, .posten__summe, .posten__anteil")).to_have_count(0)
        check_layout(public, lang)
        assert not failures, failures


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for lang, width, javascript, theme in product(("de", "en"), (375, 1280), (True, False), ("klassisch", "waldtal")):
                print(f"{lang} {theme} width={width} JS={javascript}", end=" ... ", flush=True)
                scenario(browser, lang, width, javascript, theme)
                print("OK", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
