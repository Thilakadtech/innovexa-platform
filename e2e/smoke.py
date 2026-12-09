"""Browser smoke test (Playwright for Python): demo picker, password sign-in, setup checklist,
invitation, tenant isolation, one-time invite link. Needs a fresh demo database plus a pending tenant:
  python -m app.cli create-tenant --id t-acme --name "Acme Test (fictional)"
  python -m app.cli create-user --tenant t-acme --id u-asha --name "Asha Admin" --email asha@acme.example --department "IT Admin" --roles ADM
  python -m app.cli set-password --email asha@acme.example   (use Acme-Test-Pass-2026)
then start the backend (8000) and frontend (3000) and run:  pip install playwright; playwright install chromium; python e2e/smoke.py
"""
import re, sys
from playwright.sync_api import sync_playwright, expect

import os
B = os.getenv("E2E_WEB", "http://localhost:3000")
OUT = os.getenv("E2E_SCREENS", "e2e-screens"); os.makedirs(OUT, exist_ok=True)
fails = []

def check(name, fn):
    try:
        fn(); print("PASS", name)
    except Exception as e:
        print("FAIL", name, "-", str(e).splitlines()[0][:300]); fails.append(name)

with sync_playwright() as p:
    br = p.chromium.launch(**({"executable_path": os.environ["E2E_CHROME"]} if os.getenv("E2E_CHROME") else {}))
    ctx = br.new_context(viewport={"width": 1360, "height": 900})
    pg = ctx.new_page()

    def demo():
        pg.goto(B + "/")
        expect(pg.get_by_text("Or try a demo user")).to_be_visible(timeout=15000)
        pg.screenshot(path=f"{OUT}/01-sign-in.png", full_page=True)
        pg.get_by_role("button", name=re.compile("Anita Desai")).click()
        pg.wait_for_url(re.compile("/manager"), timeout=15000)
        expect(pg.get_by_text("Demo mode: you picked a demo identity")).to_be_visible(timeout=10000)
        expect(pg.get_by_text("Corvanta Technologies (fictional demo)")).to_be_visible()
        pg.screenshot(path=f"{OUT}/02-demo-review-queue.png")
    check("demo picker signs in, banner and tenant shown", demo)

    def signout_and_password():
        pg.get_by_title("Switch user").click()
        pg.wait_for_url(B + "/", timeout=10000)
        pg.get_by_label("Email").fill("asha@acme.example")
        pg.get_by_label("Password").fill("Wrong-Password-1")
        pg.get_by_role("button", name="Sign in", exact=True).click()
        expect(pg.locator("form [role=alert]")).to_contain_text("incorrect", timeout=10000)
        pg.get_by_label("Password").fill("Acme-Test-Pass-2026")
        pg.get_by_role("button", name="Sign in", exact=True).click()
        pg.wait_for_url(re.compile("/settings"), timeout=15000)
        expect(pg.get_by_text("Being set up")).to_be_visible(timeout=10000)
        pg.screenshot(path=f"{OUT}/03-setup-checklist.png", full_page=True)
    check("password sign-in, wrong password rejected, setup checklist", signout_and_password)

    invite = {}
    def invite_person():
        pg.get_by_role("tab", name="People").click()
        pg.get_by_label("Full name").fill("Ravi Reviewer")
        pg.get_by_label("Work email").fill("ravi@acme.example")
        pg.get_by_role("combobox").first.click()
        pg.get_by_role("option", name="QA", exact=True).click()
        pg.get_by_label("Reviewer").check()
        pg.get_by_role("button", name="Create invitation").click()
        box = pg.locator("input[readonly]")
        expect(box).to_have_value(re.compile("/accept\\?token="), timeout=10000)
        invite["url"] = box.input_value()
        expect(pg.get_by_role("cell", name=re.compile("Ravi Reviewer"))).to_be_visible()
        pg.screenshot(path=f"{OUT}/04-people-invite.png", full_page=True)
    check("admin invites a reviewer and gets a one-time link", invite_person)

    def isolation():
        pg.goto(B + "/ideas")
        pg.wait_for_timeout(2500)
        assert "IDEA-001" not in pg.content(), "demo tenant idea visible to another tenant"
        assert "Corvanta" not in pg.inner_text("main"), "demo tenant content visible"
    check("another company's ideas are not visible", isolation)

    def accept():
        c2 = br.new_context(viewport={"width": 1100, "height": 800})
        p2 = c2.new_page()
        p2.goto(invite["url"])
        expect(p2.get_by_text("Join Acme Test (fictional)")).to_be_visible(timeout=15000)
        p2.screenshot(path=f"{OUT}/05-accept-invite.png")
        p2.get_by_label("New password").fill("Ravi-Strong-Pass-77")
        p2.get_by_label("Repeat password").fill("Ravi-Strong-Pass-77")
        p2.get_by_role("button", name="Set password and sign in").click()
        p2.wait_for_url(re.compile("/manager|/$"), timeout=15000)
        # workspace not launched: a reviewer is refused by the server and returned to sign-in
        p2.wait_for_timeout(2500)
        r = p2.request.get(os.getenv("E2E_API", "http://localhost:8000") + "/api/me")
        assert r.status == 403 and "being set up" in r.text(), (r.status, r.text())
        p2.goto(invite["url"])
        expect(p2.get_by_text("not valid or has expired")).to_be_visible(timeout=10000)
        c2.close()
    check("invite accepted once; unlaunched workspace closed to non-admins", accept)

    br.close()
print("FAILED:", fails if fails else "none")
sys.exit(1 if fails else 0)
