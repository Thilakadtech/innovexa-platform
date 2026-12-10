"""Browser end-to-end test (Playwright for Python) of the whole company journey, with fictional data:
platform admin creates a company -> its admin accepts the invite -> departments, profile and policy ->
invites a reviewer, an approver and an employee -> launch -> employee files a problem and submits an idea for it -> reviewer sees it
-> the demo company never sees it. Also checks the phone layout.

Needs a database with DEMO_MODE=true (for the platform demo identity), backend on 8000, frontend on 3000:
  pip install playwright; playwright install chromium; python e2e/smoke.py
Env: E2E_WEB (default http://localhost:3000), E2E_CHROME (path to a Chrome binary), E2E_SCREENS (folder).
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

B = os.getenv("E2E_WEB", "http://localhost:3000")
OUT = os.getenv("E2E_SCREENS", "e2e-screens")
os.makedirs(OUT, exist_ok=True)
SUFFIX = str(int(time.time()))[-5:]
CO = f"Northwind Media {SUFFIX} (fictional)"
DOMAIN = f"nw{SUFFIX}.example"
PW = "Northwind-Pass-2026"
fails: list[str] = []
state: dict = {}


def check(name, fn):
    try:
        fn()
        print("PASS", name)
    except Exception as e:  # noqa: BLE001
        print("FAIL", name, "-", " / ".join(str(e).splitlines()[:6])[:600])
        fails.append(name)


with sync_playwright() as p:
    br = p.chromium.launch(**({"executable_path": os.environ["E2E_CHROME"]} if os.getenv("E2E_CHROME") else {}))

    def new_page(w=1440, h=900):
        return br.new_context(viewport={"width": w, "height": h}).new_page()

    def demo_sign_in(pg, name, company="Corvanta"):
        pg.goto(B + "/")
        pg.get_by_role("radio", name=re.compile(company)).click(timeout=20000)  # pick the company first
        pg.get_by_role("button", name=re.compile(name)).first.click(timeout=20000)

    def accept(url):
        pg = new_page()
        pg.goto(url)
        pg.get_by_label("New password").fill(PW)
        pg.get_by_label("Repeat password").fill(PW)
        pg.get_by_role("button", name="Set password and sign in").click()
        pg.wait_for_timeout(2500)
        return pg

    plat = new_page()

    def create_company():
        demo_sign_in(plat, "Platform Admin", "Innovexa platform")
        plat.wait_for_url(re.compile("/platform"), timeout=15000)
        expect(plat.get_by_role("link", name="Review queue")).to_have_count(0)  # no tenant menus
        plat.get_by_role("button", name="New company").click()
        plat.get_by_label("Company name").fill(CO)
        plat.get_by_label("Admin name").fill("Nora Admin")
        plat.get_by_label("Admin email").fill(f"nora@{DOMAIN}")
        plat.get_by_role("button", name="Create company").click()
        link = plat.get_by_label("Invitation link")
        expect(link).to_have_value(re.compile(r"/accept\?token="), timeout=10000)
        state["admin_url"] = link.input_value()
        expect(plat.get_by_text(CO).first).to_be_visible()
        plat.screenshot(path=f"{OUT}/01-platform-companies.png")
    check("platform admin creates a company and its first admin", create_company)

    def admin_setup():
        adm = state["adm"] = accept(state["admin_url"])
        adm.goto(B + "/settings?tab=setup&step=launch")
        expect(adm.get_by_text("Being set up")).to_be_visible(timeout=10000)
        expect(adm.get_by_role("button", name="Launch workspace")).to_be_disabled()
        adm.goto(B + "/settings?tab=company")
        adm.get_by_label("New department").fill("Ad Operations, Data Science, Sales")
        adm.get_by_role("button", name="Add", exact=True).click()
        adm.get_by_role("button", name="Save departments").click()
        expect(adm.get_by_text("Saved", exact=True)).to_be_visible(timeout=10000)
        adm.get_by_label("Industry").fill("Digital advertising (test)")
        adm.get_by_label("What the company does").fill("Fictional test company that runs ad campaigns for clients.")
        adm.get_by_role("button", name="Add priority").click()
        adm.get_by_label("Priority", exact=True).first.fill("Faster campaign launches")
        adm.get_by_role("button", name=re.compile("Save as version")).click()
        expect(adm.get_by_text(re.compile("Saved as version"))).to_be_visible(timeout=10000)
        expect(adm.get_by_text("Faster campaign launches")).to_be_visible()  # shows the saved profile
        # company documents: AI (offline here) drafts profile fields for review
        adm.locator("input[type=file]").first.set_input_files(files=[{"name": "about-us.txt", "mimeType": "text/plain",
            "buffer": b"We run programmatic ad campaigns for retail brands across India. Our clients are mid-size retailers."}])
        expect(adm.get_by_text(re.compile("Profile filled from your files|drafted your profile"))).to_be_visible(timeout=15000)
        adm.screenshot(path=f"{OUT}/02a-company-docs.png", full_page=True)
        # scoring: a new criterion asks for its weight; the rest rebalance to 100%
        adm.get_by_role("button", name="Add criterion").click()
        adm.get_by_label("Name", exact=True).fill("Client value")
        adm.get_by_label("Weight", exact=True).fill("10")
        adm.get_by_role("button", name="Add criterion").last.click()
        expect(adm.get_by_text(re.compile(r"Total 100%"))).to_be_visible()
        adm.get_by_role("button", name="Save new version").click()
        expect(adm.get_by_text(re.compile("Saved as rubric-t1"))).to_be_visible(timeout=10000)
        adm.screenshot(path=f"{OUT}/02b-scoring.png", full_page=True)
        adm.goto(B + "/settings?tab=ai")
        expect(adm.get_by_text("Your models")).to_be_visible(timeout=10000)
        adm.get_by_role("button", name="Add model").click()
        adm.get_by_role("button", name=re.compile("^Groq")).click()
        adm.get_by_label("API key").fill("gsk_fake_test_key_123456")
        adm.get_by_label("Model", exact=True).fill("test-model")
        adm.get_by_role("button", name="Add model").last.click()
        expect(adm.get_by_text("Model saved.")).to_be_visible(timeout=10000)
        expect(adm.get_by_text(re.compile("test-model · api.groq.com"))).to_be_visible()
        adm.screenshot(path=f"{OUT}/02c-ai-model.png", full_page=True)
        adm.get_by_role("button", name="Delete Groq").click()
        expect(adm.get_by_text("Groq deleted.")).to_be_visible(timeout=10000)
        adm.goto(B + "/settings?tab=policy")
        adm.get_by_label("Budget limit (INR)").fill("75000")
        adm.get_by_role("button", name="Save new version").click()
        expect(adm.get_by_text(re.compile("Version 2 is active"))).to_be_visible(timeout=10000)
    check("company admin accepts, adds departments, profile and policy", admin_setup)

    def invite_people():
        adm = state["adm"]
        adm.goto(B + "/settings?tab=people")
        for name, email, role in [("Ravi Reviewer", "ravi", "Reviewer"), ("Dev Head", "dev", "Department head"),
                                  ("Emma Employee", "emma", None)]:
            adm.get_by_role("button", name="Invite person").click()
            adm.get_by_label("Full name").fill(name)
            adm.get_by_label("Work email").fill(f"{email}@{DOMAIN}")
            adm.get_by_role("combobox", name="Department").click()
            adm.get_by_role("option", name="Ad Operations").click()
            if role:
                adm.get_by_role("checkbox", name=re.compile("^" + role)).check()
            adm.get_by_role("button", name="Create invitation").click()
            expect(adm.get_by_text(f"Invitation link for {name}")).to_be_visible(timeout=10000)  # not the previous link
            state[email] = adm.get_by_label("Invitation link").input_value()
        expect(adm.get_by_text("4 people")).to_be_visible()
        adm.screenshot(path=f"{OUT}/02-people-roles.png", full_page=True)
    check("admin invites a reviewer, an approver and an employee with roles", invite_people)

    def launch():
        adm = state["adm"]
        adm.goto(B + "/settings?tab=setup&step=launch")
        btn = adm.get_by_role("button", name="Launch workspace")
        expect(btn).to_be_enabled(timeout=10000)
        adm.screenshot(path=f"{OUT}/03-setup-ready.png", full_page=True)
        btn.click()
        expect(adm.get_by_text(re.compile(r" is live$"))).to_be_visible(timeout=10000)
    check("setup checklist completes and the workspace launches", launch)

    def employee_submits():
        emp = accept(state["emma"])
        # problem-first: an idea must solve a filed problem statement
        emp.goto(B + "/problems/new")
        emp.locator("#title").fill("Campaigns overspend client budgets")
        emp.locator("#statement").fill("Campaigns keep running after a client's budget is nearly spent, so we overspend.")
        emp.locator("#evidence").fill("Last quarter three campaigns overspent by 12% (fictional finance report).")
        emp.get_by_role("button", name="File problem", exact=True).click()
        emp.wait_for_url(re.compile(r"/problems/PRB-\d+"), timeout=15000)
        prb = emp.url.split("/problems/")[1].split("?")[0]
        emp.goto(B + f"/submit?problem={prb}")
        emp.get_by_role("radio", name=re.compile("A proposed solution")).click()  # what are you bringing (maturity stage)
        emp.get_by_label(re.compile("Describe your idea")).fill(
            "Auto-pause ad campaigns when a client's budget is nearly spent, so we stop overspending.")
        emp.locator("input[type=file]").first.set_input_files(files=[{"name": "budget-notes.txt", "mimeType": "text/plain",
            "buffer": b"Budget overspend notes\nLast quarter three campaigns overspent by 12%. Auto-pausing would reduce overspend and save cost."}])
        expect(emp.get_by_text(re.compile("Filled from your files|Drafted by"))).to_be_visible(timeout=15000)
        expect(emp.get_by_label("Title")).to_have_value("Budget overspend notes")
        emp.screenshot(path=f"{OUT}/04a-submit-with-file.png", full_page=True)
        emp.get_by_role("button", name="Submit idea").click()
        emp.wait_for_url(re.compile(r"/ideas/IDEA-\d+"), timeout=15000)
        state["idea"] = emp.url.split("/ideas/")[1].split("?")[0]
        expect(emp.get_by_role("link", name="Review queue")).to_have_count(0)  # no review menu for employees
        expect(emp.get_by_text("budget-notes.txt").first).to_be_visible()
        emp.goto(B + "/settings?tab=people")
        expect(emp.get_by_text("This page isn't part of your role")).to_be_visible(timeout=10000)
        emp.goto(B + "/ideas/" + state["idea"])
        emp.screenshot(path=f"{OUT}/04-idea-submitted.png", full_page=True)
    check("employee signs in and submits an idea", employee_submits)

    def reviewer_sees_it():
        rev = accept(state["ravi"])
        rev.goto(B + "/manager")
        expect(rev.get_by_text(state["idea"]).first).to_be_visible(timeout=15000)
        rev.screenshot(path=f"{OUT}/05-review-queue.png", full_page=True)
    check("reviewer finds the new idea in the review queue", reviewer_sees_it)

    def isolation():
        pg = new_page()
        demo_sign_in(pg, "Anita Desai")
        pg.wait_for_url(re.compile("/home"), timeout=15000)
        pg.goto(B + "/ideas")
        pg.wait_for_timeout(2500)
        assert "Auto-pause ad campaigns" not in pg.content(), "another company's idea is visible"
    check("the demo company cannot see the new company's idea", isolation)

    def phone():
        pg = new_page(390, 844)
        demo_sign_in(pg, "Rahul")
        pg.wait_for_url(re.compile("/home"), timeout=15000)
        pg.get_by_role("button", name="Open menu").click()
        expect(pg.get_by_role("link", name="My ideas")).to_be_visible()
        pg.screenshot(path=f"{OUT}/06-phone-menu.png")
        w = pg.evaluate("document.documentElement.scrollWidth")
        assert w <= 390, f"page scrolls sideways on a phone ({w}px)"
    check("phone layout: menu opens and nothing scrolls sideways", phone)

    br.close()
print("FAILED:", fails if fails else "none")
sys.exit(1 if fails else 0)
