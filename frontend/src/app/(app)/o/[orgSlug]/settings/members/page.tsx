import { Card, CardTitle } from "@/components/ui/card";
import type { Member } from "@/lib/api/types";
import { apiGet } from "@/lib/server/api";
import { can, loadOrg } from "../../org";
import { InviteForm } from "./invite-form";

export default async function Members({ params }: { params: Promise<{ orgSlug: string }> }) {
  const { orgSlug } = await params;
  const org = await loadOrg(orgSlug);
  if (!can(org, "org.member.read")) {
    return <Card><p className="text-sm">You do not have permission to view members.</p></Card>;
  }
  const members = await apiGet<Member[]>(`/v1/organizations/${org.id}/members`);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Members</h1>
      <Card>
        <ul className="divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
          {members.map((m) => (
            <li key={m.user_id} className="flex justify-between py-2">
              <span>{m.display_name || m.email} <span className="text-zinc-500">{m.email}</span></span>
              <span>{m.role.replace("org_", "")}</span>
            </li>
          ))}
        </ul>
      </Card>
      {can(org, "org.member.manage") ? <Card><CardTitle>Invite a member</CardTitle><InviteForm orgId={org.id} /></Card> : null}
    </div>
  );
}
