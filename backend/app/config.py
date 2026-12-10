"""Runtime configuration, read from environment variables (and backend/.env if present)."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:  # python-dotenv is optional
    pass

# v2 schema (PRD v2.0) uses a new file so the old demo database is left untouched.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./idealoop_v2.db")
# Hosted Postgres (e.g. Render) hands out postgres:// or postgresql:// URLs; use the psycopg 3 driver we install.
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")

# Default AI provider for new evaluations: auto | gemini | anthropic | openai | offline (alias: none).
# "auto" picks the first provider whose API key is set, else the offline rubric.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto")
# If a live provider fails (bad key, quota, network), fall back to the offline rubric
# so the demo never breaks. The evaluation records which engine actually produced it.
AI_FALLBACK_TO_OFFLINE = os.getenv("AI_FALLBACK_TO_OFFLINE", "true").lower() == "true"

DEPARTMENTS = [
    "QA", "Dev", "DevOps", "DBA", "PMO", "Admin", "Finance", "HR",
    "Sales", "Marketing", "Operations", "Product", "Security", "Other",
]
# Idea types (extension to PRD v2.0, which assumed internal ideas): employees also propose growth
# ideas for the business and for clients. The rubric stays the same six criteria; the AI reads
# Impact and Cost effectiveness through the lens of the idea type.
IDEA_TYPES = [
    {"key": "internal_improvement", "label": "Internal improvement", "growth": False,
     "hint": "Better processes, tools, cost, quality or workplace inside the company"},
    {"key": "new_product", "label": "New product or service", "growth": True,
     "hint": "Something new we could sell or offer to clients"},
    {"key": "new_revenue", "label": "New revenue or market", "growth": True,
     "hint": "A new revenue stream, pricing model, market or client segment"},
    {"key": "product_improvement", "label": "Improve our product", "growth": True,
     "hint": "Make an existing product or service of ours better for its users"},
    {"key": "client_improvement", "label": "Improve a client's product", "growth": True,
     "hint": "Improve a product, system or delivery we build or run for a client"},
]
IDEA_TYPE_KEYS = [t["key"] for t in IDEA_TYPES]
GROWTH_TYPES = {t["key"] for t in IDEA_TYPES if t["growth"]}

# Innovation-to-Impact (P0). Generic Innovexa concepts; programme rules (categories, rubric, rewards...) are tenant data.
MATURITY_STAGES = [
    {"stage": 1, "key": "problem", "label": "Problem / opportunity", "bring": "A problem or opportunity",
     "hint": "You have spotted a problem, a repetitive task, a customer pain point or an opportunity."},
    {"stage": 2, "key": "idea", "label": "Proposed idea", "bring": "A proposed solution",
     "hint": "You have an idea for how to solve it."},
    {"stage": 3, "key": "concept", "label": "Concept / design", "bring": "A concept or design",
     "hint": "You have a workflow, architecture, mock-up or technical design."},
    {"stage": 4, "key": "poc", "label": "Working POC / prototype", "bring": "A working POC or prototype",
     "hint": "Something works and can be demonstrated."},
    {"stage": 5, "key": "pilot", "label": "Pilot / tested solution", "bring": "A tested pilot",
     "hint": "It has been tried with an approved team, users or customer environment."},
    {"stage": 6, "key": "implemented", "label": "Implemented / in use", "bring": "An implemented innovation",
     "hint": "It is in operational use today."},
    {"stage": 7, "key": "impact_verified", "label": "Impact verified", "bring": None,
     "hint": "Outcomes independently verified with evidence (set by verification, never at submission)."},
]
STAGE_LABELS = {s["stage"]: s["label"] for s in MATURITY_STAGES}
SUBMITTABLE_STAGES = [s["stage"] for s in MATURITY_STAGES if s["bring"]]
PATHWAYS = {"new_idea": "New idea journey", "fast_track": "Existing POC / completed innovation (fast track)"}
FAST_TRACK_FROM_STAGE = 4
# Innovation programmes (league-style layer: programme rubric, panel, rewards, vouchers). Product decision 10 Dec 2026:
# Innovexa stays value-first on its original core; this layer is OFF unless INNOVATION_PROGRAMMES=true.
PROGRAMMES_ENABLED = os.getenv("INNOVATION_PROGRAMMES", "false").lower() == "true"
# Extra free-text fields of a stage-aware submission (stored in Idea.details and snapshotted per revision).
INNOVATION_TEXT_FIELDS = (
    "completed_work", "remaining_work", "technologies", "effort_invested", "results", "limitations",
    "risks_dependencies", "security_notes", "poc_description", "technical_approach", "what_works", "tested",
    "test_results", "deployment_status", "adoption", "measured_results", "demo_link", "repo_link",
)
# Structured (non-citable) keys kept in the revision snapshot so a run on an old revision sees that revision's stage.
INNOVATION_META_FIELDS = ("maturity_stage", "pathway", "categories")


def problem_first_required() -> bool:
    """Problem-first flow: every new idea must be linked to at least one filed Problem Statement. On by default;
    PROBLEM_FIRST=false turns the rule off (the older test suites submit ideas directly)."""
    return os.getenv("PROBLEM_FIRST", "true").lower() != "false"


PROBLEM_VISIBILITY = ("company", "department")  # admin setting: who sees filed problems


def pathway_for(stage: int) -> str:
    return "fast_track" if stage >= FAST_TRACK_FROM_STAGE else "new_idea"


# Departments a user can belong to (ideas use DEPARTMENTS).
USER_DEPARTMENTS = DEPARTMENTS + ["Leadership", "IT Admin"]

# PRD v2.0 section 5, "POC rubric v1": six criteria rated 1-5 (5 = most favourable) or Unknown.
RUBRIC_VERSION = "rubric-v1"
PROMPT_VERSION = "prompt-v8"  # v6: maturity-stage + programme criteria guidance; v7: value_assessment (value to the company);
#                               v8: linked problem statements and their evidence
CRITERIA = [
    {"key": "impact", "label": "Impact", "weight": 25,
     "description": "How much the idea would benefit the company, employees or customers, and at what scale: team, department, company-wide, or customers and revenue. A potential benefit, not an achieved one.",
     "anchors": ["Limited benefit", "Meaningful local benefit", "Substantial recurring or strategic benefit"]},
    {"key": "alignment", "label": "Strategic alignment", "weight": 20,
     "description": "How directly the idea's outcome supports the company's stated strategic priorities in the company profile. Buzzwords such as AI or automation alone do not count.",
     "anchors": ["No demonstrated fit", "One relevant priority", "Strong direct fit to priority"]},
    {"key": "feasibility", "label": "Feasibility", "weight": 20,
     "description": "Whether it can realistically be built and run with the company's skills, tools, data access, integrations, permissions and security rules.",
     "anchors": ["Major unresolved barrier", "Plausible with dependencies", "Demonstrated practical approach"]},
    {"key": "cost_effectiveness", "label": "Cost effectiveness", "weight": 15,
     "description": "The value it is expected to deliver compared with the cost to build, deploy, maintain and run it.",
     "anchors": ["Poor value", "Plausible value relative to cost", "Strong evidenced value"]},
    {"key": "effort", "label": "Effort", "weight": 10,
     "description": "How much time, people, skills and coordination it needs to implement. A higher rating means less effort.",
     "anchors": ["High resource demand", "Moderate", "Low effort within available capacity"]},
    {"key": "risk", "label": "Risk", "weight": 10,
     "description": "Security, privacy, client, compliance, operational and adoption risk left after sensible controls. A higher rating means lower risk.",
     "anchors": ["High unresolved risk", "Manageable with controls", "Low residual risk"]},
]

# Strategic priorities now live in the admin-editable company profile (app/company.py).
# References to them look like PROFILE-v<version>.priority-01; PROFILE-v<version>.company cites the profile itself.
PROFILE_SOURCE = "PROFILE"

# Approval policy v1 default (PRD section 6, fictional example threshold, configurable by an admin).
DEFAULT_THRESHOLD_INR = float(os.getenv("APPROVAL_THRESHOLD_INR", "50000"))
# GUESS: who triages new and sensitive ideas (innovation champion). Seeded user ids.
TRIAGE_USER_IDS = [x for x in os.getenv("TRIAGE_USER_IDS", "u-anita").split(",") if x]
SEED_MODE = os.getenv("SEED_MODE", "demo")  # demo | fresh | none

# Product identity (Innovexa, formerly IdeaLoop AI). Actor name written on AI history events.
APP_NAME = "Innovexa"
AI_ACTOR = "Innovexa AI"
# DEMO_MODE=true keeps the demo identity picker (X-User-Id header) and the open demo endpoints.
# It is NOT production authentication; set DEMO_MODE=false for any pilot with real people.
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"
# Live AI provider call limits.
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "2"))
# Evaluations left "pending" longer than this (e.g. after a server restart) are marked failed on startup.
AI_STALE_PENDING_MINUTES = int(os.getenv("AI_STALE_PENDING_MINUTES", "10"))

# Pilot authentication (decision D-02): email + password, server-side sessions in an HttpOnly cookie.
SESSION_COOKIE = "innovexa_session"
SESSION_HOURS = float(os.getenv("SESSION_HOURS", "12"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"  # set true behind HTTPS
LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES", "5"))  # per email+IP, then locked for the window
LOGIN_LOCK_MINUTES = int(os.getenv("LOGIN_LOCK_MINUTES", "15"))
PASSWORD_MIN_LENGTH = int(os.getenv("PASSWORD_MIN_LENGTH", "12"))

# The seeded fictional demo company (all sample data lives here).
DEMO_TENANT_ID = "t-corvanta"
INVITE_DAYS = int(os.getenv("INVITE_DAYS", "7"))

# Innovexa's own operator workspace. Its users (role PLT) create and manage customer tenants and,
# because it holds no customer records, have no access to any tenant's ideas or profile.
PLATFORM_TENANT_ID = "t-platform"
