import {
  BarChart3, Building, Building2, ClipboardList, Copy, Gavel, History, House, Inbox, Rocket, Scale, Search, Sparkles, Target, Trophy, Users,
} from "lucide-react"

import { can } from "@/lib/access"
import type { SessionUser } from "@/lib/api"

export type NavItem = { href: string; label: string; icon: React.ElementType; show: (u: SessionUser) => boolean; hint?: string }
export type NavGroup = { label?: string; items: NavItem[] }

/** One navigation map, shared by the sidebar, the phone menu and the Ctrl+K palette. */
export const NAV: NavGroup[] = [
  {
    items: [
      { href: "/home", label: "Home", icon: House, show: can.home, hint: "Your next steps" },
      { href: "/problems", label: "Problem statements", icon: Target, show: can.problems, hint: "Where every idea starts" },
      { href: "/employee", label: "My ideas", icon: ClipboardList, show: can.submit, hint: "Ideas you shared" },
      { href: "/ideas", label: "Explore ideas", icon: Search, show: can.explore, hint: "Everything colleagues shared" },
    ],
  },
  {
    label: "Review",
    items: [
      { href: "/manager", label: "Review queue", icon: Inbox, show: can.review, hint: "Ideas waiting for a decision" },
      { href: "/panel", label: "Innovation panel", icon: Gavel, show: can.panel, hint: "Programme validity, eligibility and rewards" },
      { href: "/overlap", label: "Duplicates", icon: Copy, show: can.duplicates, hint: "Look-alike ideas" },
    ],
  },
  {
    label: "Delivery",
    items: [{ href: "/delivery", label: "Initiatives & impact", icon: BarChart3, show: can.delivery, hint: "Approved work and results" }],
  },
  {
    label: "Admin",
    items: [
      { href: "/settings?tab=setup", label: "Setup", icon: Rocket, show: (u) => can.admin(u) && u.tenant_status === "pending_setup", hint: "Finish setting up, then launch" },
      { href: "/settings?tab=people", label: "People & roles", icon: Users, show: can.admin },
      { href: "/settings?tab=company", label: "Company profile", icon: Building2, show: can.admin },
      { href: "/settings?tab=policy", label: "Approval policy", icon: Scale, show: can.admin },
      { href: "/settings?tab=programme", label: "Innovation programme", icon: Trophy, show: can.programmes, hint: "Categories, rubric, rules, rewards, panel" },
      { href: "/settings?tab=ai", label: "AI model", icon: Sparkles, show: can.admin },
      { href: "/settings?tab=audit", label: "Audit log", icon: History, show: can.admin },
    ],
  },
  { items: [{ href: "/company", label: "About the company", icon: Building2, show: can.aboutCompany, hint: "What the AI knows about us" }] },
  {
    label: "Innovexa platform",
    items: [
      { href: "/platform", label: "Companies", icon: Building, show: can.platform },
      { href: "/platform/models", label: "Shared AI models", icon: Sparkles, show: can.platform },
    ],
  },
]

export function navFor(user: SessionUser): NavGroup[] {
  return NAV.map((g) => ({ ...g, items: g.items.filter((i) => i.show(user)) })).filter((g) => g.items.length)
}
