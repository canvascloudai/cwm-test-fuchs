"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/input";
import { api, ApiProblem } from "@/lib/client/api";
import type { MyOrg } from "@/lib/api/types";

export function AcceptInvitation({ token }: { token: string }) {
  const router = useRouter();
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);
  async function accept() {
    setPending(true);
    try {
      const org = await api<MyOrg>(`/v1/invitations/${encodeURIComponent(token)}/accept`, { method: "POST" });
      router.push(`/o/${org.slug}/overview`);
    } catch (e) {
      setError(e instanceof ApiProblem ? e.problem.detail : "Could not accept the invitation");
      setPending(false);
    }
  }
  return (
    <div className="space-y-2">
      <Button onClick={accept} disabled={pending}>{pending ? "Joining…" : "Accept invitation"}</Button>
      <FieldError message={error} />
    </div>
  );
}
