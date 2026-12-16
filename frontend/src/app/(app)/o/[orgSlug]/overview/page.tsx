import Link from "next/link";
import { Card, CardTitle } from "@/components/ui/card";
import type { Client, Member } from "@/lib/api/types";
import { apiGet } from "@/lib/server/api";
import { can, loadOrg } from "../org";

export default async function Overview({ params }: { params: Promise<{ orgSlug: string }> }) {
  const { orgSlug } = await params;
  const org = await loadOrg(orgSlug);
  const [clients, members] = await Promise.all([
    apiGet<Client[]>(`/v1/organizations/${org.id}/clients`),
    can(org, "org.member.read") ? apiGet<Member[]>(`/v1/organizations/${org.id}/members`) : Promise.resolve([]),
  ]);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Overview</h1>
      <div className="grid gap-4 sm:grid-cols-3">
        <Card><p className="text-sm text-zinc-500">Clients you can access</p><p className="text-3xl font-semibold">{clients.length}</p></Card>
        <Card><p className="text-sm text-zinc-500">Members</p><p className="text-3xl font-semibold">{members.length || "—"}</p></Card>
        <Card><p className="text-sm text-zinc-500">Status</p><p className="text-3xl font-semibold capitalize">{org.status}</p></Card>
      </div>
      <Card>
        <CardTitle>Next steps</CardTitle>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          <li><Link className="underline" href={`/o/${org.slug}/clients`}>Add a client</Link> and run the demo brief workflow.</li>
          <li><Link className="underline" href={`/o/${org.slug}/settings/members`}>Invite your team</Link>.</li>
        </ul>
      </Card>
    </div>
  );
}
