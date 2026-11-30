"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Label, Select } from "@/components/ui/input";
import { api, ApiProblem } from "@/lib/client/api";
import type { Invitation } from "@/lib/api/types";

export function InviteForm({ orgId }: { orgId: string }) {
  const [invitation, setInvitation] = useState<Invitation>();
  const [error, setError] = useState<string>();
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(undefined);
    try {
      setInvitation(await api<Invitation>(`/v1/organizations/${orgId}/invitations`, {
        method: "POST", body: { email: form.get("email"), role: form.get("role") },
      }));
    } catch (e) {
      setError(e instanceof ApiProblem ? e.problem.detail : String(e));
    }
  }
  return (
    <form onSubmit={submit} className="mt-3 space-y-3">
      <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" required /></div>
      <div>
        <Label htmlFor="role">Role</Label>
        <Select id="role" name="role" defaultValue="org_member">
          <option value="org_member">Member</option><option value="org_billing">Billing</option>
          <option value="org_admin">Admin</option><option value="org_owner">Owner</option>
        </Select>
      </div>
      <FieldError message={error} />
      <Button type="submit">Create invitation</Button>
      {invitation ? (
        <p className="break-all text-sm">
          Share this link with {invitation.email} (shown once; email delivery arrives later): <code>{invitation.accept_url}</code>
        </p>
      ) : null}
    </form>
  );
}
