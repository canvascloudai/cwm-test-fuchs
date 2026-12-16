import Link from "next/link";
import { Card, CardTitle } from "@/components/ui/card";
import type { Me, MyOrg } from "@/lib/api/types";
import { apiGet } from "@/lib/server/api";
import { LogoutButton } from "../logout-button";
import { CreateOrganizationForm } from "./create-organization-form";

export default async function SelectOrganization() {
  const [me, orgs] = await Promise.all([
    apiGet<Me>("/v1/me", "/select-organization"),
    apiGet<MyOrg[]>("/v1/me/organizations", "/select-organization"),
  ]);
  return (
    <main className="mx-auto mt-16 max-w-xl space-y-6 px-4">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Welcome, {me.display_name || me.email}</h1>
        <LogoutButton />
      </header>
      <Card>
        <CardTitle>Your organizations</CardTitle>
        {orgs.length === 0 ? (
          <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">You are not a member of any organization yet.</p>
        ) : (
          <ul className="mt-3 divide-y divide-zinc-200 dark:divide-zinc-800">
            {orgs.map((org) => (
              <li key={org.id} className="flex items-center justify-between py-2">
                <Link className="font-medium hover:underline" href={`/o/${org.slug}/overview`}>{org.name}</Link>
                <span className="text-xs text-zinc-500">{org.role_key.replace("org_", "")}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card>
        <CardTitle>Create an organization</CardTitle>
        <CreateOrganizationForm />
      </Card>
    </main>
  );
}
