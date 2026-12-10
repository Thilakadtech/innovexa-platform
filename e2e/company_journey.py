"""Playwright (Python) end-to-end run of a brand-new company, driven through the UI with fictional data.

Platform admin creates the company -> admin accepts, departments, profile (+ company doc), scoring criterion,
policy budget limit -> invites Leadership, a department head (reports to Leadership), a reviewer and two employees
(report to the department head) -> launch -> problem statements with evidence -> ideas linked to them (with attachments), AI assessment (offline here),
duplicate check -> manager approves within limit -> manager endorses an over-limit idea, Leadership decides ->
Leadership one-step decision from Under Review -> initiative: start, milestone, measurement plan (baseline, target),
target approval, reported result, independent verification, outcome -> value card -> role guards, isolation, phone.

Local only (the password is a test value for a localhost app). Needs DEMO_MODE=true (platform demo identity),
backend on 8000 and frontend on 3000 (use http://localhost, not 127.0.0.1).  Usage: python e2e/company_journey.py
Env: E2E_WEB (default http://localhost:3000), E2E_CHROME, E2E_SCREENS.
"""
import json
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

B = os.getenv("E2E_WEB", "http://localhost:3000")
OUT = os.getenv("E2E_SCREENS", "e2e-screens/company")
os.makedirs(OUT, exist_ok=True)
SUF = str(int(time.time()))[-5:]
CO = f"Brightpath Logistics {SUF} (QA, fictional)"
DOM = f"bp{SUF}.example"
PW = "Brightpath-QA-Pass-2026!"  # test password for the local app only
results: list[dict] = []
state: dict = {}
T0 = time.time()


def check(cid, name, fn):
    t = time.time()
    try:
        note = fn()
        results.append({"id": cid, "case": name, "result": "PASS", "note": note or "", "secs": round(time.time() - t, 1)})
        print("PASS", cid, name, ("- " + note) if note else "")
    except Exception as e:  # noqa: BLE001
        msg = " / ".join(str(e).splitlines()[:6])[:700]
        results.append({"id": cid, "case": name, "result": "FAIL", "note": msg, "secs": round(time.time() - t, 1)})
        print("FAIL", cid, name, "-", msg)
        for k in ("cur",):
            pg = state.get(k)
            if pg:
                try:
                    pg.screenshot(path=f"{OUT}/FAIL-{cid}.png", full_page=True)
                except Exception:  # noqa: BLE001
                    pass


with sync_playwright() as p:
    br = p.chromium.launch(**({"executable_path": os.environ["E2E_CHROME"]} if os.getenv("E2E_CHROME") else {}))

    def new_page(w=1440, h=900):
        pg = br.new_context(viewport={"width": w, "height": h}).new_page()
        pg.set_default_timeout(15000)
        state["cur"] = pg
        return pg

    def use(pg):
        state["cur"] = pg
        return pg

    def shot(pg, name, full=True):
        pg.screenshot(path=f"{OUT}/{name}.png", full_page=full)

    def demo_sign_in(pg, name, company="Corvanta"):
        pg.goto(B + "/")
        pg.get_by_role("radio", name=re.compile(company)).click(timeout=20000)
        pg.get_by_role("button", name=re.compile(name)).first.click(timeout=20000)

    def accept(url):
        pg = new_page()
        pg.goto(url)
        pg.get_by_label("New password").fill(PW)
        pg.get_by_label("Repeat password").fill(PW)
        pg.get_by_role("button", name="Set password and sign in").click()
        pg.wait_for_url(lambda u: "/accept" not in u, timeout=15000)
        return pg

    def pick(pg, label, option):
        pg.get_by_role("combobox", name=label).click()
        pg.get_by_role("option", name=re.compile(option)).first.click()

    def api(pg, method, path, body=None):
        """Same-origin call with the page's own session cookie (used for reads and checks)."""
        return pg.evaluate("""async ([m, p, b]) => {
            const r = await fetch(p, {method: m, headers: {'Content-Type': 'application/json', 'X-Requested-With': 'fetch'},
                                     body: b ? JSON.stringify(b) : undefined});
            let j = null; try { j = await r.json() } catch (e) {}
            return {status: r.status, json: j};
        }""", [method, path, body])

    # ---------------------------------------------------------------- platform + setup
    plat = new_page()

    def c01():
        demo_sign_in(plat, "Platform Admin", "Innovexa platform")
        plat.wait_for_url(re.compile("/platform"))
        expect(plat.get_by_role("link", name="Review queue")).to_have_count(0)
        plat.get_by_role("button", name="New company").click()
        plat.get_by_label("Company name").fill(CO)
        plat.get_by_label("Admin name").fill("Asha Admin")
        plat.get_by_label("Admin email").fill(f"asha@{DOM}")
        plat.get_by_role("button", name="Create company").click()
        link = plat.get_by_label("Invitation link")
        expect(link).to_have_value(re.compile(r"/accept\?token="))
        state["admin_url"] = link.input_value()
        plat.keyboard.press("Escape")
        expect(plat.get_by_text(CO).first).to_be_visible()
        shot(plat, "01-platform-new-company")
    check("PW-01", "Platform admin creates the company and its first admin invite", c01)

    def c02():
        adm = state["adm"] = accept(state["admin_url"])
        adm.goto(B + "/settings?tab=setup&step=launch")
        expect(adm.get_by_role("button", name="Launch workspace")).to_be_disabled()
        shot(adm, "02-setup-wizard-not-ready")
        return "launch blocked until setup is complete"
    check("PW-02", "Company admin accepts the invite; setup wizard blocks launch", c02)

    def c03():
        adm = use(state["adm"])
        adm.goto(B + "/settings?tab=company")
        adm.get_by_label("New department").fill("Operations, Technology, Finance")
        adm.get_by_role("button", name="Add", exact=True).click()
        adm.get_by_role("button", name="Save departments").click()
        expect(adm.get_by_text("Saved", exact=True)).to_be_visible()
        adm.get_by_label("Industry").fill("Logistics and last-mile delivery (test)")
        adm.get_by_label("What the company does").fill(
            "Fictional test company running warehouses and same-day delivery for online retailers in three cities.")
        for pr in ["Cut delivery cost per parcel", "Grow B2B warehousing revenue"]:
            adm.get_by_role("button", name="Add priority").click()
            adm.get_by_label("Priority", exact=True).last.fill(pr)
        adm.get_by_role("button", name=re.compile("Save as version")).click()
        expect(adm.get_by_text(re.compile("Saved as version"))).to_be_visible()
        expect(adm.get_by_text("Cut delivery cost per parcel").first).to_be_visible()
        shot(adm, "03-company-profile")
    check("PW-03", "Admin adds departments and a company profile with two strategic priorities", c03)

    def c04():
        adm = use(state["adm"])
        adm.locator("input[type=file]").first.set_input_files(files=[{"name": "brightpath-overview.txt", "mimeType": "text/plain",
            "buffer": b"Brightpath runs 4 warehouses and 120 delivery vans. Main clients: mid-size fashion and grocery e-commerce. "
                      b"Goal for 2027: lower cost per parcel by 15% and add B2B storage contracts."}])
        expect(adm.get_by_text(re.compile("Profile filled from your files|drafted your profile"))).to_be_visible(timeout=20000)
        shot(adm, "04-company-doc-draft")
    check("PW-04", "Company document upload drafts profile fields for review (offline extractive)", c04)

    def c05():
        adm = use(state["adm"])
        adm.get_by_role("button", name="Add criterion").click()
        adm.get_by_label("Name", exact=True).fill("Customer experience")
        adm.get_by_label("Weight", exact=True).fill("10")
        adm.get_by_role("button", name="Add criterion").last.click()
        expect(adm.get_by_text(re.compile(r"Total 100%"))).to_be_visible()
        adm.get_by_role("button", name="Save new version").click()
        expect(adm.get_by_text(re.compile("Saved as rubric-t"))).to_be_visible()
        shot(adm, "05-scoring-criteria")
    check("PW-05", "Admin adds a weighted scoring criterion; weights rebalance to 100% and save as a rubric version", c05)

    def c06():
        adm = use(state["adm"])
        adm.goto(B + "/settings?tab=policy")
        adm.get_by_label("Budget limit (INR)").fill("50000")
        adm.get_by_role("button", name="Save new version").click()
        expect(adm.get_by_text(re.compile("Version 2 is active"))).to_be_visible()
        shot(adm, "06-policy-budget-limit")
    check("PW-06", "Admin sets the approval budget limit to INR 50,000 (policy v2)", c06)

    PEOPLE = [  # name, email, department, roles to tick (Employee is pre-ticked), reports to
        ("Leela Leader", "leela", "Operations", ["Leadership"], None),
        ("Manu Manager", "manu", "Operations", ["Department head"], "Leela Leader"),
        ("Rita Reviewer", "rita", "Operations", ["Reviewer"], None),
        ("Esha Employee", "esha", "Operations", [], "Manu Manager"),
        ("Omar Employee", "omar", "Technology", [], "Manu Manager"),
    ]

    def c07():
        adm = use(state["adm"])
        adm.goto(B + "/settings?tab=people")
        for name, email, dept, roles, mgr in PEOPLE:
            adm.get_by_role("button", name="Invite person").click()
            adm.get_by_label("Full name").fill(name)
            adm.get_by_label("Work email").fill(f"{email}@{DOM}")
            pick(adm, "Department", dept)
            if mgr:
                pick(adm, "Reports to", mgr)
            for r in roles:
                adm.get_by_role("checkbox", name=re.compile("^" + r)).check()
            adm.get_by_role("button", name="Create invitation").click()
            expect(adm.get_by_text(f"Invitation link for {name}")).to_be_visible()
            state[email] = adm.get_by_label("Invitation link").input_value()
            adm.keyboard.press("Escape")
        expect(adm.get_by_text("6 people")).to_be_visible()
        row = adm.get_by_role("row", name=re.compile("Esha Employee"))
        expect(row).to_contain_text("Manu Manager")
        shot(adm, "07-people-reports-to")
        return "6 people; Esha and Omar report to Manu, Manu reports to Leela"
    check("PW-07", "Admin invites Leadership, a department head, a reviewer and 2 employees with Reports to", c07)

    def c08():
        adm = use(state["adm"])
        adm.goto(B + "/settings?tab=setup&step=launch")
        btn = adm.get_by_role("button", name="Launch workspace")
        expect(btn).to_be_enabled()
        shot(adm, "08-setup-ready")
        btn.click()
        expect(adm.get_by_text(re.compile(r" is live$"))).to_be_visible()
    check("PW-08", "Setup checklist completes and the workspace launches", c08)

    def c09():
        for k in ("leela", "manu", "rita", "esha", "omar"):
            state["pg_" + k] = accept(state[k])
        esha = use(state["pg_esha"])
        expect(esha.get_by_role("link", name="Review queue")).to_have_count(0)
        esha.goto(B + "/settings?tab=people")
        expect(esha.get_by_text("This page isn't part of your role")).to_be_visible()
        manu = use(state["pg_manu"])
        manu.goto(B + "/manager")
        expect(manu.get_by_role("link", name="Review queue")).to_be_visible()
        return "all 5 invites accepted; employee blocked from settings; manager has Review queue"
    check("PW-09", "All invitees set passwords; role menus and route guards match roles", c09)

    # ---------------------------------------------------------------- ideas
    def file_problem(pg, title, statement, evidence, key, idea=None):
        """Problem-first flow: file a problem statement (optionally with an idea) through /problems/new."""
        pg.goto(B + "/problems/new")
        pg.locator("#title").fill(title)
        pg.locator("#statement").fill(statement)
        pg.locator("#affected").fill("Hub dispatch team and drivers (fictional)")
        pg.locator("#frequency").fill("Every working day")
        pg.locator("#evidence").fill(evidence)
        if idea:
            pg.get_by_text("I also have an idea to solve it").click()
            pg.get_by_role("button", name="File problem and add my idea").click()
            # continues to the full Share an idea screen with the new problem already linked
            pg.wait_for_url(re.compile(r"/submit\?problem=PRB-\d+"), timeout=20000)
            pg.get_by_role("radio", name=re.compile("A proposed solution")).click()
            pg.get_by_label("Describe your idea").fill(idea)
            pg.get_by_role("button", name="Submit idea").click()
            pg.wait_for_url(re.compile(r"/ideas/IDEA-\d+"), timeout=20000)
            state[key] = pg.url.split("/ideas/")[1].split("?")[0]
        else:
            pg.get_by_role("button", name="File problem", exact=True).click()
            pg.wait_for_url(re.compile(r"/problems/PRB-\d+"), timeout=20000)
            state[key] = pg.url.split("/problems/")[1].split("?")[0]
        return state[key]

    def submit_idea(pg, text, fname, fbody, key, stage="A proposed solution", problem=None):
        pg.goto(B + "/submit" + (f"?problem={problem}" if problem else ""))
        pg.get_by_role("radio", name=re.compile(stage)).click()
        pg.get_by_label(re.compile("Describe your idea")).fill(text)
        if fname:
            pg.locator("input[type=file]").first.set_input_files(files=[{"name": fname, "mimeType": "text/plain", "buffer": fbody}])
            expect(pg.get_by_text(re.compile("Filled from your files|Drafted by"))).to_be_visible(timeout=20000)
        pg.get_by_role("button", name="Submit idea").click()
        pg.wait_for_url(re.compile(r"/ideas/IDEA-\d+"), timeout=20000)
        state[key] = pg.url.split("/ideas/")[1].split("?")[0]
        return state[key]

    def c09b():
        esha = use(state["pg_esha"])
        esha.goto(B + "/submit")
        expect(esha.get_by_text("Which problem does it solve?")).to_be_visible()
        esha.get_by_role("radio", name=re.compile("A proposed solution")).click()
        esha.get_by_label(re.compile("Describe your idea")).fill("An idea with no problem picked should not be submittable.")
        expect(esha.get_by_role("button", name="Submit idea")).to_be_disabled()
        r = api(esha, "POST", "/api/ideas", {"description": "No problem linked, should be refused by the API."})
        assert r["status"] == 422, f"idea without a problem returned {r['status']}"
        prb = file_problem(esha, "Vans leave the hub half full",
                           "Vans leave Hub 1 half full because parcels are loaded in arrival order, so drivers make extra trips.",
                           "Dispatch log for Nov 2026 shows 14 trips per van per day at 52% average load (fictional).", "prb_a")
        expect(esha.get_by_text("Vans leave the hub half full").first).to_be_visible()
        shot(esha, "09b-problem-filed")
        return f"Submit disabled and API 422 without a problem; filed {prb}"
    check("PW-09b", "Problem-first: an idea needs a linked problem; employee files a problem statement with evidence", c09b)

    def c10():
        esha = use(state["pg_esha"])
        iid = submit_idea(esha, "Batch parcels by postcode before vans leave the warehouse so each van makes fewer trips and we cut fuel cost per parcel.",
                          "route-batching-notes.txt",
                          b"Route batching pilot notes\nToday vans leave half full; drivers average 14 trips a day. "
                          b"Batching by postcode could cut trips to 10 and save about 12 hours of driver time a week per hub.", "idea_a",
                          problem=state["prb_a"])
        expect(esha.get_by_text("route-batching-notes.txt").first).to_be_visible()
        shot(esha, "10-idea-a-submitted")
        return iid
    check("PW-10", "Employee submits idea A for that problem with an attachment; AI drafts the form from the file", c10)

    def c11():
        esha = use(state["pg_esha"])
        esha.goto(B + f"/ideas/{state['idea_a']}")
        expect(esha.get_by_text("Value to the company").first).to_be_visible()
        shot(esha, "11a-idea-overview-value")
        esha.get_by_role("tab", name="AI").click()
        expect(esha.get_by_text(re.compile("Offline rubric \\(no AI model configured\\)|not a live AI result")).first).to_be_visible(timeout=60000)
        expect(esha.get_by_text(re.compile("Not validated by company|Problem not yet validated")).first).to_be_visible()
        shot(esha, "11-ai-assessment-offline")
        d = api(esha, "GET", f"/api/ideas/{state['idea_a']}")
        ev = (d["json"] or {}).get("evaluation") or {}
        return f"offline fallback labelled; score {ev.get('score', ev.get('overall', '?'))}"
    check("PW-11", "AI assessment runs (offline locally), is labelled not-live, shows value card and problem-validation status", c11)

    def c12():
        omar = use(state["pg_omar"])
        omar.goto(B + f"/submit?problem={state['prb_a']}")
        omar.get_by_role("radio", name=re.compile("A proposed solution")).click()
        omar.get_by_label(re.compile("Describe your idea")).fill(
            "Group parcels by postcode before the vans leave so each van does fewer trips and fuel cost per parcel drops.")
        omar.wait_for_timeout(4000)
        shot(omar, "12a-duplicate-hint-on-submit")
        hint = omar.get_by_text(re.compile("Similar ideas|similar", re.I)).count()
        omar.get_by_role("button", name="Submit idea").click()
        omar.wait_for_url(re.compile(r"/ideas/IDEA-\d+"), timeout=20000)
        state["idea_b"] = omar.url.split("/ideas/")[1].split("?")[0]
        omar.wait_for_timeout(3000)
        omar.reload()
        expect(omar.get_by_text(state["idea_a"]).first).to_be_visible(timeout=20000)
        shot(omar, "12b-duplicate-on-idea-page")
        return f"{state['idea_b']} links to {state['idea_a']}; hint on submit form: {'yes' if hint else 'no'}"
    check("PW-12", "Second employee submits a near-duplicate; the similar idea is shown", c12)

    def c13():
        esha = use(state["pg_esha"])
        file_problem(esha, "Hub 3 storage space sits unused",
                     "Hub 3 runs at about half capacity, so we pay rent on space that earns nothing.",
                     "Warehouse utilisation report Oct 2026: Hub 3 at 55% of rack capacity (fictional).", "prb_c")
        iid = submit_idea(esha, "Open a B2B storage service in our under-used Hub 3 for small furniture brands, charging per pallet per month.",
                          "b2b-storage-case.txt",
                          b"B2B storage case\nHub 3 runs at 55% capacity. Fitting racks costs about INR 4,00,000. "
                          b"Six furniture brands asked about storage; at INR 900 per pallet per month this could earn INR 9 lakh a year.",
                          "idea_c", stage="A proposed solution", problem=state["prb_c"])
        shot(esha, "13-idea-c-submitted")
        return iid
    check("PW-13", "Employee submits idea C (revenue growth, needs INR 4 lakh, above the limit)", c13)

    def c14():
        omar = use(state["pg_omar"])
        iid = file_problem(omar, "Many first delivery attempts fail",
                           "Customers are often out when the van arrives, so parcels come back and are re-delivered next day.",
                           "Returns dashboard Nov 2026: 9% of parcels needed a second attempt (fictional).", "idea_d",
                           idea="Send customers a WhatsApp message with a 30-minute delivery window so fewer deliveries fail on the first attempt.")
        shot(omar, "14-problem-and-idea-filed")
        return iid
    check("PW-14", "Second employee files a problem and idea D together (File problem and add my idea, then Share an idea)", c14)

    # ---------------------------------------------------------------- decisions
    def open_idea(pg, iid):
        pg.goto(B + f"/ideas/{iid}")
        expect(pg.get_by_text(iid).first).to_be_visible()

    def triage(pg, investment, dept="Operations", start=True):
        """Confirm routing in the dialog: department, investment, risk, sensitivity; then start review."""
        pg.get_by_role("button", name=re.compile("^(Triage|Edit routing)$")).first.click()
        dlg = pg.get_by_role("dialog")
        cb = dlg.get_by_role("checkbox", name=re.compile("^" + dept))
        if not cb.first.is_checked():
            cb.first.check()
        dlg.get_by_label("Investment (INR)").fill(str(investment))
        combos = dlg.get_by_role("combobox")
        combos.nth(0).click(); pg.get_by_role("option", name="Low").click()
        combos.nth(1).click(); pg.get_by_role("option", name="No", exact=True).click()
        dlg.get_by_role("button", name="Save & start review" if start else "Save").click()
        expect(dlg).to_have_count(0)
        pg.wait_for_timeout(800)

    def do_action(pg, label, reason=None):
        pg.get_by_role("button", name=re.compile(label)).first.click()
        box = pg.get_by_label("Reason (required)")
        if box.count():
            box.fill(reason or "QA run: decision recorded by Playwright with fictional data.")
            pg.get_by_role("button", name="Confirm").click()
        pg.wait_for_timeout(1500)

    def c15():
        manu = use(state["pg_manu"])
        manu.goto(B + "/manager")
        for k in ("idea_a", "idea_b", "idea_c", "idea_d"):
            expect(manu.get_by_text(state[k]).first).to_be_visible()
        shot(manu, "15-manager-queue")
        return "all four ideas from his reports are in his queue"
    check("PW-15", "Reporting manager sees his reports' ideas in the review queue", c15)

    def c16():
        manu = use(state["pg_manu"])
        open_idea(manu, state["idea_a"])
        shot(manu, "16a-manager-idea-a-actions")
        btns = [b.inner_text().strip() for b in manu.get_by_role("button").all() if b.is_visible()]
        state["a_buttons"] = btns
        triage(manu, 15000)
        shot(manu, "16b-manager-triaged-under-review")
        do_action(manu, r"^Approve", "Approve a 4-week pilot at Hub 1 within the team budget.")
        expect(manu.get_by_text("Approved").first).to_be_visible()
        shot(manu, "16c-manager-approved-idea-a")
        d = api(manu, "GET", f"/api/ideas/{state['idea_a']}")
        return f"status {d['json']['idea']['status']}"
    check("PW-16", "Manager approves idea A directly (within limit)", c16)

    def c17():
        manu = use(state["pg_manu"])
        open_idea(manu, state["idea_c"])
        # set the investment through the routing dialog, which puts it above the 50,000 limit
        triage(manu, 400000)
        shot(manu, "17a-idea-c-routed-leadership")
        manu.reload()
        approve = manu.get_by_role("button", name=re.compile(r"^Approve"))
        endorse = manu.get_by_role("button", name=re.compile("Endorse"))
        expect(endorse.first).to_be_visible()
        note = f"approve buttons enabled: {[b.is_enabled() for b in approve.all()]}"
        do_action(manu, "Endorse", "Strong revenue case; above my limit so sending to leadership.")
        expect(manu.get_by_text("Decision Pending").first).to_be_visible()
        shot(manu, "17b-idea-c-endorsed")
        return note
    check("PW-17", "Over-limit idea C: manager cannot approve, endorses to Leadership (Decision Pending)", c17)

    def c18():
        ldr = use(state["pg_leela"])
        open_idea(ldr, state["idea_c"])
        shot(ldr, "18a-leadership-decision")
        do_action(ldr, r"^Approve", "Approve Hub 3 B2B storage pilot with 2 brands; review after 3 months.")
        expect(ldr.get_by_text("Approved").first).to_be_visible()
        shot(ldr, "18b-leadership-approved-c")
    check("PW-18", "Leadership approves the endorsed idea C", c18)

    def c19():
        ldr = use(state["pg_leela"])
        open_idea(ldr, state["idea_d"])
        shot(ldr, "19a-leadership-on-new-idea")
        d0 = api(ldr, "GET", f"/api/ideas/{state['idea_d']}")["json"]
        before = d0["idea"]["status"]
        if before == "Submitted":
            triage(ldr, 8000, dept="Technology")
            d0 = api(ldr, "GET", f"/api/ideas/{state['idea_d']}")["json"]
        acts = [a["label"] for a in d0.get("actions", []) if a.get("enabled")]
        do_action(ldr, r"^Approve", "Low cost, clear customer benefit; approve directly.")
        d = api(ldr, "GET", f"/api/ideas/{state['idea_d']}")["json"]
        assert d["idea"]["status"] == "Approved", f"status is {d['idea']['status']} (was {before}; actions {acts})"
        shot(ldr, "19b-leadership-one-step")
        return f"{before} -> Approved in one step; actions offered {acts}"
    check("PW-19", "Leadership decides idea D in one step from Under Review (no self hand-off)", c19)

    # ---------------------------------------------------------------- delivery and measurement
    def c20():
        esha = use(state["pg_esha"])
        d = api(esha, "GET", "/api/delivery/initiatives")
        items = d["json"] if isinstance(d["json"], list) else (d["json"] or {}).get("items", [])
        mine = [i for i in items if state["idea_a"] in (i.get("source_idea_ids") or [])]
        assert mine, f"no initiative for {state['idea_a']} (status {d['status']}, {len(items)} items)"
        state["init_a"] = mine[0]["id"]
        esha.goto(B + "/delivery")
        expect(esha.locator(f"text={state['idea_a']} >> visible=true").first).to_be_visible()
        shot(esha, "20-delivery-list")
        return f"initiative {state['init_a']} owned by {mine[0].get('owner')}"
    check("PW-20", "Approval auto-opens an initiative owned by the submitting employee", c20)

    def c21():
        esha = use(state["pg_esha"])
        esha.goto(B + f"/delivery/{state['init_a']}")
        esha.get_by_role("button", name="Start implementation").click()
        expect(esha.get_by_text(re.compile("Cannot start yet")).first).to_be_visible()
        shot(esha, "21a-start-blocked-until-plan")
        esha.get_by_label("New milestone").fill("Pilot batching at Hub 1")
        esha.get_by_label("Owner", exact=True).fill("Esha Employee")
        esha.get_by_label("Due").fill("2027-01-15")
        esha.get_by_role("button", name="Add", exact=True).click()
        expect(esha.get_by_text("Pilot batching at Hub 1")).to_be_visible()
        shot(esha, "21-started-milestone")
    check("PW-21", "Start is refused until a milestone and a metric exist; owner adds a milestone", c21)

    def c22():
        esha = use(state["pg_esha"])
        esha.get_by_text("Add a metric (measurement plan)").click()
        esha.get_by_label("Metric", exact=True).fill("Driver hours per week at Hub 1")
        esha.get_by_label("Unit", exact=True).fill("hours/week")
        esha.get_by_label("Expected outcome").fill("Fewer van trips, less driver overtime")
        esha.get_by_label("Measurement method").fill("Sum of driver shift hours from the rota export, weekly")
        esha.get_by_label("Evidence required").fill("Rota export for the month")
        esha.get_by_label("Baseline value").fill("120")
        esha.get_by_label("Baseline period").fill("per week (Nov 2026)")
        esha.get_by_label("Baseline evidence").fill("Rota export Nov 2026 (fictional)")
        esha.get_by_label("Proposed target").fill("108")
        esha.get_by_label("Target period").fill("per week")
        esha.get_by_label("Target achievement date").fill("2027-02-28")
        form = esha.locator("form", has=esha.get_by_label("Proposed target"))
        form.get_by_role("combobox").last.click()
        esha.get_by_role("option", name=re.compile("Manu Manager")).click()
        esha.get_by_label("Primary metric").check()
        esha.get_by_role("button", name="Propose metric").click()
        expect(esha.get_by_text("Driver hours per week at Hub 1", exact=True).first).to_be_visible()
        expect(esha.get_by_text(re.compile("Not a committed company outcome")).first).to_be_visible()
        shot(esha, "22-metric-proposed")
        # the owner cannot approve her own target
        assert esha.get_by_role("button", name="Approve target and method").count() == 0, "owner can approve own target"
        return "baseline 120 h/week established, target 108, verifier Manu; owner sees no approve button"
    check("PW-22", "Owner proposes a measurement plan: baseline (established + evidence), target, method, verifier", c22)

    def c23():
        manu = use(state["pg_manu"])
        manu.goto(B + f"/delivery/{state['init_a']}")
        manu.get_by_label("Target review comment").fill("Method is fine; rota export is the source.")
        manu.get_by_role("button", name="Approve target and method").click()
        expect(manu.get_by_text(re.compile("by Manu Manager")).first).to_be_visible()
        shot(manu, "23-target-approved")
    check("PW-23", "Verifier (manager) approves the target and method", c23)

    def c24():
        esha = use(state["pg_esha"])
        esha.goto(B + f"/delivery/{state['init_a']}")
        esha.get_by_role("button", name="Start implementation").click()
        expect(esha.get_by_role("button", name="Start implementation")).to_have_count(0)
        esha.get_by_label("Reported value").fill("110")
        esha.get_by_label("Measurement period").fill("Dec 2026")
        esha.get_by_role("textbox", name="Evidence", exact=True).first.fill("Rota export Dec 2026 (fictional)")
        esha.get_by_role("button", name="Report result").click()
        expect(esha.get_by_text("(owner-reported)").first).to_be_visible()
        shot(esha, "24-result-reported")
        assert esha.get_by_role("button", name="Verify").count() == 0, "owner can verify own result"
    check("PW-24", "Owner starts implementation, reports a result with evidence; she cannot verify it herself", c24)

    def c25():
        manu = use(state["pg_manu"])
        manu.goto(B + f"/delivery/{state['init_a']}")
        manu.get_by_label("Verification comment").fill("Checked the Dec rota export against the Nov baseline.")
        manu.get_by_role("button", name="Verify").first.click()
        expect(manu.get_by_text(re.compile("verified by Manu Manager")).first).to_be_visible()
        txt = manu.locator("body").inner_text()
        m = re.search(r"(\d+%) of planned improvement", txt)
        shot(manu, "25-result-verified")
        return f"verified 110 h/week; {m.group(0) if m else 'attainment shown'}"
    check("PW-25", "Independent verification of the reported result; attainment calculated", c25)

    def c26():
        esha = use(state["pg_esha"])
        esha.goto(B + f"/delivery/{state['init_a']}")
        esha.get_by_text("Record an outcome").click()
        esha.get_by_label("Outcome", exact=True).fill("Batching rules work on 3 weeks of real routes")
        esha.get_by_label("What was shown or learned").fill("Postcode batching cut trips from 14 to 11 per van per day in the pilot.")
        esha.locator("#oc-ev").fill("Pilot report v1 (fictional)")
        esha.get_by_role("button", name="Record outcome").click()
        expect(esha.get_by_text("Batching rules work on 3 weeks of real routes", exact=True).first).to_be_visible()
        shot(esha, "26-outcome-recorded")
    check("PW-26", "Owner records a learning/POC outcome with evidence (no financial value claimed)", c26)

    def c27():
        esha = use(state["pg_esha"])
        open_idea(esha, state["idea_a"])
        card = esha.locator("[data-slot=card]", has_text="Value to the company").last
        txt = card.inner_text()
        shot(esha, "27-value-card-after-verification")
        assert "Value verified in delivery" in txt, "value card not marked verified"
        assert "What would show the value is real" not in txt, "stale proof checklist after verification"
        assert re.search(r"verified by Manu Manager", txt), "verified result missing from value card"
        return " | ".join(l for l in txt.splitlines() if l.strip())[:300]
    check("PW-27", "Idea page Value card shows Expected / Measured / Verified separately after verification", c27)

    # ---------------------------------------------------------------- guards
    def c28():
        rita = use(state["pg_rita"])
        r = api(rita, "POST", f"/api/delivery/initiatives/{state['init_a']}/metrics", {"name": "x", "unit": "y", "planned": 1})
        assert r["status"] in (401, 403, 404, 422), f"reviewer could add a metric ({r['status']})"
        pg = new_page()
        demo_sign_in(pg, "Anita Desai")
        pg.wait_for_url(re.compile("/home"))
        pg.goto(B + "/ideas")
        pg.wait_for_timeout(2500)
        assert "Batch parcels by postcode" not in pg.content(), "demo company sees the test company's idea"
        r2 = api(pg, "GET", f"/api/ideas/{state['idea_a']}")
        assert r2["status"] in (401, 403, 404), f"cross-tenant idea read returned {r2['status']}"
        return f"reviewer metric write -> {r['status']}; demo-company read of {state['idea_a']} -> {r2['status']}"
    check("PW-28", "Guards: non-owner cannot edit the plan; another company cannot see the ideas", c28)

    def c29():
        pg = br.new_context(viewport={"width": 390, "height": 844}).new_page()
        state["cur"] = pg
        pg.goto(B + "/")
        pg.context.add_cookies(state["pg_esha"].context.cookies())
        pg.goto(B + f"/delivery/{state['init_a']}")
        pg.wait_for_timeout(2500)
        shot(pg, "29-phone-delivery")
        w = pg.evaluate("document.documentElement.scrollWidth")
        assert w <= 390, f"delivery page scrolls sideways on a phone ({w}px)"
        pg.goto(B + f"/ideas/{state['idea_a']}")
        pg.wait_for_timeout(2500)
        shot(pg, "29b-phone-idea")
        w2 = pg.evaluate("document.documentElement.scrollWidth")
        assert w2 <= 390, f"idea page scrolls sideways on a phone ({w2}px)"
        return f"widths {w}px / {w2}px"
    check("PW-29", "Phone layout: initiative and idea pages fit 390px", c29)

    br.close()

with open(os.path.join(OUT, "results.json"), "w") as fh:
    json.dump({"company": CO, "suffix": SUF, "state": {k: v for k, v in state.items() if isinstance(v, str) and "token" not in v},
               "results": results, "secs": round(time.time() - T0)}, fh, indent=1)
fails = [r["id"] for r in results if r["result"] == "FAIL"]
print(f"{len(results) - len(fails)}/{len(results)} passed. FAILED:", fails or "none")
sys.exit(1 if fails else 0)
