"""Pilot administration from the command line (until the onboarding screens exist).

Run from the backend folder:
  python -m app.cli create-tenant --id t-acme --name "Acme Ltd"
  python -m app.cli create-user --tenant t-acme --id u-asha --name "Asha K" --email asha@acme.example \\
                                --department Admin --roles EMP,ADM
  python -m app.cli set-password --email asha@acme.example      (prompts; nothing is echoed or logged)
  python -m app.cli list-tenants
  python -m app.cli create-platform-admin --name "Ops Person" --email ops@innovexa.example   (then set-password)

It never deletes anything. Values come only from what you type: no company data is invented.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlmodel import Session, select

from .config import DATABASE_URL, PASSWORD_MIN_LENGTH
from .departments import user_departments
from .db import engine
from .migrate import migrate
from .models import Role, Tenant, User
from .security import hash_password, password_problem
from .tenancy import bind_tenant

ROLES = [Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN, Role.ADM]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("create-tenant"); t.add_argument("--id", required=True); t.add_argument("--name", required=True)
    u = sub.add_parser("create-user")
    for a in ("--tenant", "--id", "--name", "--email", "--department"):
        u.add_argument(a, required=True)
    u.add_argument("--title", default=""); u.add_argument("--roles", default="EMP")
    sp = sub.add_parser("set-password"); sp.add_argument("--email", required=True)
    sub.add_parser("list-tenants")
    sub.add_parser("reset-demo", help="Wipe the demo company's content and reload the clean demo dataset")
    pa = sub.add_parser("create-platform-admin"); pa.add_argument("--name", required=True); pa.add_argument("--email", required=True)
    args = p.parse_args(argv)
    migrate(engine, DATABASE_URL)

    if args.cmd == "reset-demo":
        from .demo_dataset import apply_demo_dataset
        counts = apply_demo_dataset(engine, force=True)
        print("No demo company found." if counts is None else
              f"Demo company reset. Removed: { {k: v for k, v in counts.items() if v} }")
        return 0
    with Session(engine) as s:
        if args.cmd == "list-tenants":
            for t in s.exec(select(Tenant)).all():
                print(f"{t.id}\t{t.name}\t{t.status}{'  (demo)' if t.is_demo else ''}")
            return 0
        if args.cmd == "create-platform-admin":
            from .config import PLATFORM_TENANT_ID
            from .seed import ensure_platform
            ensure_platform(s, demo_identity=False)
            email = args.email.strip().lower()
            if s.exec(select(User).where(User.email == email)).first():
                print("Email already exists", file=sys.stderr); return 1
            import secrets as _sec
            bind_tenant(s, PLATFORM_TENANT_ID)
            s.add(User(id=f"u-{_sec.token_hex(5)}", name=args.name, department="IT Admin", title="Innovexa operator",
                       roles=[Role.PLT], email=email))
            s.commit()
            print(f"Created platform admin. Set a password with: python -m app.cli set-password --email {email}")
            return 0
        if args.cmd == "create-tenant":
            if not args.id.startswith("t-") or s.get(Tenant, args.id):
                print("Tenant id must start with t- and be new", file=sys.stderr); return 1
            s.add(Tenant(id=args.id, name=args.name, status="pending_setup")); s.commit()
            print(f"Created tenant {args.id} (pending setup). It starts with an empty company profile and an "
                  "unconfirmed policy; only its administrators can sign in until an administrator launches it.")
            return 0
        if args.cmd == "create-user":
            roles = [r.strip().upper() for r in args.roles.split(",") if r.strip()]
            if not s.get(Tenant, args.tenant):
                print("Unknown tenant", file=sys.stderr); return 1
            if bad := [r for r in roles if r not in ROLES]:
                print(f"Unknown roles {bad}; choose from {ROLES}", file=sys.stderr); return 1
            with Session(engine) as ds:
                bind_tenant(ds, args.tenant)
                allowed = user_departments(ds)
            if args.department not in allowed:
                print(f"Department must be one of {allowed}", file=sys.stderr); return 1
            email = args.email.strip().lower()
            if s.get(User, args.id, execution_options={"skip_tenant": True}) or \
                    s.exec(select(User).where(User.email == email)).first():
                print("User id or email already exists", file=sys.stderr); return 1
            bind_tenant(s, args.tenant)
            s.add(User(id=args.id, name=args.name, department=args.department, title=args.title,
                       roles=sorted(set(roles) | {Role.EMP}), email=email))
            s.commit()
            print(f"Created {args.id}. Set a password with: python -m app.cli set-password --email {email}")
            return 0
        if args.cmd == "set-password":
            usr = s.exec(select(User).where(User.email == args.email.strip().lower())).first()
            if not usr:
                print("No user with that email", file=sys.stderr); return 1
            pw = getpass.getpass("New password: ")
            if problem := password_problem(pw, PASSWORD_MIN_LENGTH):
                print(problem, file=sys.stderr); return 1
            if pw != getpass.getpass("Repeat: "):
                print("Passwords do not match", file=sys.stderr); return 1
            usr.password_hash = hash_password(pw)
            s.add(usr); s.commit()
            print("Password set.")
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
