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
  review: (u: SessionUser) => hasRole(u, "REV", "SME", "DEP", "LDR"),
  duplicates: (u: SessionUser) => hasRole(u, "REV"),
  delivery: (u: SessionUser) => hasRole(u, "OWN", "DEP", "LDR", "REV"),
  admin: (u: SessionUser) => hasRole(u, "ADM"),
  aboutCompany: (u: SessionUser) => tenantUser(u) && !hasRole(u, "ADM"),
  platform: (u: SessionUser) => hasRole(u, "PLT"),
}

/** Route prefix -> who may open it (first match wins). */
const ROUTES: [string, (u: SessionUser) => boolean, string][] = [
  ["/submit", can.submit, "Only people with the Employee role can submit ideas."],
  ["/employee", can.submit, "Only people with the Employee role have their own ideas."],
  ["/ideas", can.explore, "Your roles don't include working with ideas."],
  ["/manager", can.review, "The review queue is for reviewers, specialists and approvers."],
  ["/overlap", can.duplicates, "Duplicates are handled by reviewers."],
  ["/delivery", can.delivery, "Initiatives are for owners, reviewers and approvers."],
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
  { area: "Submit and track own ideas", roles: ["EMP"] },
  { area: "Browse company ideas", roles: ["EMP", "REV", "SME", "DEP", "LDR", "OWN"] },
  { area: "Triage, route and merge duplicates", roles: ["REV"] },
  { area: "Specialist reviews", roles: ["SME"] },
  { area: "Approve within their department", roles: ["DEP"] },
  { area: "Approve high-value or cross-department ideas", roles: ["LDR"] },
  { area: "Run initiatives and record impact", roles: ["OWN"] },
  { area: "Company settings, people, AI model", roles: ["ADM"] },
]
