import { hasRole, type SessionUser } from "./api"
import type { RoleCode } from "./types"

/** One place that decides which screens each role can open. The backend enforces the same rules;
 *  this only keeps menus and pages honest so nobody lands on a screen that would refuse them. */
export const IDEA_ROLES: RoleCode[] = ["EMP", "REV", "SME", "DEP", "LDR", "OWN"]

export const isPlatformOnly = (u: SessionUser) => hasRole(u, "PLT") && !hasRole(u, ...IDEA_ROLES, "ADM")
export const tenantUser = (u: SessionUser) => !isPlatformOnly(u)
export const worksWithIdeas = (u: SessionUser) => hasRole(u, ...IDEA_ROLES)

export const can = {
  home: tenantUser,
  submit: (u: SessionUser) => hasRole(u, "EMP"),
  explore: worksWithIdeas,
  problems: worksWithIdeas,
  review: (u: SessionUser) => hasRole(u, "REV", "SME", "DEP", "LDR") || (!!u.is_manager && worksWithIdeas(u)),
  duplicates: (u: SessionUser) => hasRole(u, "REV"),
  // Innovation programme panel (named members in the programme's configuration); leadership can watch the queue.
  panel: (u: SessionUser) => !!u.programmes_enabled && !!u.is_panel,
  programmes: (u: SessionUser) => !!u.programmes_enabled && hasRole(u, "ADM"),
  // Every employee can own a project once their idea is approved, so everyone with ideas sees Initiatives.
  delivery: worksWithIdeas,
  admin: (u: SessionUser) => hasRole(u, "ADM"),
  aboutCompany: (u: SessionUser) => tenantUser(u) && !hasRole(u, "ADM"),
  platform: (u: SessionUser) => hasRole(u, "PLT"),
}

/** Route prefix -> who may open it (first match wins). */
const ROUTES: [string, (u: SessionUser) => boolean, string][] = [
  ["/submit", can.submit, "Only people with the Employee role can submit ideas."],
  ["/employee", can.submit, "Only people with the Employee role have their own ideas."],
  ["/problems", can.problems, "Your roles don't include working with problems and ideas."],
  ["/ideas", can.explore, "Your roles don't include working with ideas."],
  ["/manager", can.review, "The review queue is for managers, reviewers, specialists and approvers."],
  ["/panel", can.panel, "The innovation panel queue is for programme panel members."],
  ["/overlap", can.duplicates, "Duplicates are handled by reviewers."],
  ["/delivery", can.delivery, "Your roles don't include working with ideas."],
  ["/settings", can.admin, "Settings are for company administrators."],
  ["/company", tenantUser, "Company details belong to a company workspace."],
  ["/home", tenantUser, "Platform operators work from the Companies screen."],
  ["/platform", can.platform, "Only Innovexa platform operators can manage companies."],
]

export function routeAccess(pathname: string, u: SessionUser): { ok: true } | { ok: false; reason: string } {
  const hit = ROUTES.find(([p]) => pathname === p || pathname.startsWith(p + "/"))
  if (!hit || hit[1](u)) return { ok: true }
  return { ok: false, reason: hit[2] }
}

/** What each role can do, shown to administrators when they assign roles. */
export const ROLE_MATRIX: { area: string; roles: RoleCode[] }[] = [
  { area: "File problem statements with evidence", roles: ["EMP", "REV", "SME", "DEP", "LDR", "OWN"] },
  { area: "Submit and track own ideas (each starts from a problem)", roles: ["EMP"] },
  { area: "Validate problem statements (never their own)", roles: ["REV", "SME", "DEP", "LDR"] },
  { area: "Browse company ideas", roles: ["EMP", "REV", "SME", "DEP", "LDR", "OWN"] },
  { area: "Own their approved idea as a project, build a team, update status", roles: ["EMP"] },
  { area: "Pick up ideas from people without a manager, merge duplicates", roles: ["REV"] },
  { area: "Specialist consults (optional, when asked)", roles: ["SME"] },
  { area: "Approve for their department when there is no manager", roles: ["DEP"] },
  { area: "Approve ideas above the budget limit", roles: ["LDR"] },
  { area: "Own projects handed to them by an approver", roles: ["OWN"] },
  { area: "Company settings, people, AI model, innovation programmes", roles: ["ADM"] },
]
