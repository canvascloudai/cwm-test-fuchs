"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Label } from "@/components/ui/input";
import { api, ApiProblem } from "@/lib/client/api";
import type { MyOrg } from "@/lib/api/types";

export function CreateOrganizationForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(undefined);
    try {
      const org = await api<MyOrg>("/v1/organizations", { method: "POST", body: { name, slug } });
      router.push(`/o/${org.slug}/overview`);
    } catch (e) {
      setError(e instanceof ApiProblem ? e.problem.errors?.[0]?.message ?? e.problem.detail : "Could not create organization");
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-3">
      <div>
        <Label htmlFor="org-name">Name</Label>
        <Input id="org-name" value={name} onChange={(e) => { setName(e.target.value); setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")); }} required maxLength={200} />
      </div>
      <div>
        <Label htmlFor="org-slug">URL slug</Label>
        <Input id="org-slug" value={slug} onChange={(e) => setSlug(e.target.value)} required pattern="[a-z0-9][a-z0-9-]{1,48}[a-z0-9]" />
      </div>
      <FieldError message={error} />
      <Button type="submit" disabled={pending}>{pending ? "Creating…" : "Create organization"}</Button>
    </form>
  );
}
