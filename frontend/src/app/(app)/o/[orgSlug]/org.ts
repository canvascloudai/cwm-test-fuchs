import "server-only";
import { notFound } from "next/navigation";
import { cache } from "react";
import type { MyOrg, OrgContext } from "@/lib/api/types";
import { apiGet } from "@/lib/server/api";

/** Resolve the org from the URL slug among the caller's memberships (404 otherwise). Request-scoped cache. */
export const loadOrg = cache(async (slug: string): Promise<OrgContext> => {
  const mine = await apiGet<MyOrg[]>("/v1/me/organizations", `/o/${slug}/overview`);
  const match = mine.find((o) => o.slug === slug);
  if (!match) notFound();
  return apiGet<OrgContext>(`/v1/organizations/${match.id}`, `/o/${slug}/overview`);
});

export function can(org: OrgContext, permission: string): boolean {
  return org.my_permissions.includes(permission);
}
