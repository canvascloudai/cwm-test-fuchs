import { Card, CardTitle } from "@/components/ui/card";
import type { Client, WorkflowRun } from "@/lib/api/types";
import { formatMoney } from "@/lib/money";
import { apiGet } from "@/lib/server/api";
import { can, loadOrg } from "../../org";
import { DemoBriefPanel } from "./demo-brief-panel";

export default async function ClientDetail({ params }: { params: Promise<{ orgSlug: string; clientId: string }> }) {
  const { orgSlug, clientId } = await params;
  const org = await loadOrg(orgSlug);
  const [client, runs] = await Promise.all([
    apiGet<Client>(`/v1/organizations/${org.id}/clients/${clientId}`),
    apiGet<WorkflowRun[]>(`/v1/organizations/${org.id}/clients/${clientId}/workflow-runs`),
  ]);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{client.name}</h1>
      <Card className="grid gap-2 text-sm sm:grid-cols-2">
        <p><span className="text-zinc-500">Website:</span> {client.website_url ?? "—"}</p>
        <p><span className="text-zinc-500">Industry:</span> {client.industry ?? "—"}</p>
        <p><span className="text-zinc-500">Markets:</span> {client.markets.join(", ") || "—"}</p>
        <p><span className="text-zinc-500">Monthly cap:</span> {client.monthly_spend_cap_micros ? formatMoney(client.monthly_spend_cap_micros, client.currency) : "—"}</p>
      </Card>
      <Card>
        <CardTitle>Demo brief workflow</CardTitle>
        <p className="mt-1 text-sm text-zinc-500">
          Walking-skeleton workflow (M0): gather → AI agent (deterministic fake model) → human acknowledgement → audit.
        </p>
        <DemoBriefPanel orgId={org.id} clientId={client.id} canRun={can(org, "client_intel.run_analysis")} initialRuns={runs} />
      </Card>
    </div>
  );
}
