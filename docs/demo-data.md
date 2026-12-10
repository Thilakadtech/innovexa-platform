# Demo Company data (Corvanta Technologies, fictional)

The demo company (`t-corvanta`) is loaded from `backend/app/demo_dataset.py`, a single problem-first story:

| Problem (validated by) | Ideas | Where it ends |
|---|---|---|
| Staging clashes (Ravi) | Booking bot, CI deploy lock; own Jira replacement | One initiative in implementation; the Jira idea rejected with feedback |
| Risky DB migrations (Lakshmi) | Migration PR risk checks | Leadership-approved, working POC verified |
| PII in QA copies (Lakshmi) | PII masking in the clone pipeline | Implemented, business impact verified, problem solved |
| Leave missing from invoices (Nisha, partly) | Leave-vs-billing check | Under Review with the reporting manager (live demo step) |
| ClaimDesk fraud (Sunita) | Fraud alert add-on (new product) | Approved, initiative in planning, revenue baseline starts at zero |
| ShopLens stockouts (Anita, partly) | WhatsApp alerts | Needs Revision with manager feedback |
| Retail client checkout abandonment (not validated) | One-page checkout | Submitted |
| Empty meeting rooms (not validated) | none yet | Waiting for ideas |

## Reset rules
- Runs at startup once per `DEMO_DATASET_VERSION`; bump the version to reload. `DEMO_DATASET=off` disables it.
- Wipes only the demo company's content: problems, ideas, reviews, decisions, AI reports, initiatives, links, history,
  idea and problem files. Keeps people, company profile, approval policy, scoring criteria, settings (AI keys,
  departments), programmes and company documents. Other companies and the platform workspace are never touched.
- Local: `python -m app.cli reset-demo` forces a reload.
- AI reports are the offline rubric (labelled). Re-run a live model from an idea's AI tab if you want live scores.
