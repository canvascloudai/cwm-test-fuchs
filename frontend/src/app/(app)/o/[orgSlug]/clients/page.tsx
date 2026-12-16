import Link from "next/link";
import { Card, CardTitle } from "@/components/ui/card";
import type { Client } from "@/lib/api/types";
import { formatMoney } from "@/lib/money";
import { apiGet } from "@/lib/server/api";
import { can, loadOrg } from "../org";
import { CreateClientForm } from "./create-client-form";

export default async function Clients({ params }: { params: Promise<{ orgSlug: string }> }) {
  const { orgSlug } = await params;
  const org = await loadOrg(orgSlug);
  const clients = await apiGet<Client[]>(`/v1/organizations/${org.id}/clients`);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Clients</h1>
      <Card>
        {clients.length === 0 ? (
          <p className="text-sm text-zinc-500">No clients you can access yet.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-zinc-500">
              <tr><th className="py-2">Name</th><th>Markets</th><th>Currency</th><th>Monthly cap</th><th>Status</th></tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {clients.map((c) => (
                <tr key={c.id}>
                  <td className="py-2"><Link className="font-medium hover:underline" href={`/o/${org.slug}/clients/${c.id}`}>{c.name}</Link></td>
                  <td>{c.markets.join(", ") || "—"}</td>
                  <td>{c.currency}</td>
                  <td>{c.monthly_spend_cap_micros ? formatMoney(c.monthly_spend_cap_micros, c.currency) : "—"}</td>
                  <td className="capitalize">{c.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      {can(org, "client.create") ? (
        <Card><CardTitle>New client</CardTitle><CreateClientForm orgId={org.id} /></Card>
      ) : null}
    </div>
  );
}
