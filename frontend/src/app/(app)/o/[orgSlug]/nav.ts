/** Main navigation (FRONTEND_ARCHITECTURE.md §9). `milestone` marks sections not built yet. */
export type NavItem = { slug: string; label: string; milestone?: string; purpose: string };

export const NAV: NavItem[] = [
  { slug: "overview", label: "Overview", purpose: "Organization summary and alerts" },
  { slug: "clients", label: "Clients", purpose: "Clients, access and AI analysis" },
  { slug: "campaigns", label: "Campaigns", milestone: "M3", purpose: "Build, review, approve and publish campaigns" },
  { slug: "creative-studio", label: "Creative Studio", milestone: "M2", purpose: "Generate and manage creatives" },
  { slug: "agents", label: "AI Agents", milestone: "M1", purpose: "Inspect workflow and agent runs" },
  { slug: "optimization", label: "Optimization", milestone: "M7", purpose: "Policies, recommendations and kill switches" },
  { slug: "analytics", label: "Analytics", milestone: "M4", purpose: "Cross-platform performance" },
  { slug: "reports", label: "Reports", milestone: "M9", purpose: "Client reporting" },
  { slug: "integrations", label: "Integrations", milestone: "M4", purpose: "Google, Meta and TikTok connections" },
  { slug: "settings/members", label: "Settings", purpose: "Members, roles and organization settings" },
];
