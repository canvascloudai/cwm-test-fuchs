"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Label } from "@/components/ui/input";
import { api, ApiProblem } from "@/lib/client/api";
import { parseMoney } from "@/lib/money";

/** Request bodies carry micros as JSON integers; refuse values JS cannot represent exactly. */
function toJsonInteger(value: bigint): number {
  if (value > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error("amount too large");
  return Number(value);
}

export function CreateClientForm({ orgId }: { orgId: string }) {
  const router = useRouter();
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const currency = String(form.get("currency")).toUpperCase();
    const cap = String(form.get("cap") ?? "").trim();
    setPending(true);
    setError(undefined);
    try {
      await api(`/v1/organizations/${orgId}/clients`, {
        method: "POST",
        body: {
          name: form.get("name"),
          website_url: form.get("website") || null,
          industry: form.get("industry") || null,
          currency,
          markets: String(form.get("markets") ?? "").split(",").map((m) => m.trim().toUpperCase()).filter(Boolean),
          monthly_spend_cap_micros: cap ? toJsonInteger(parseMoney(cap, currency)) : null,
        },
      });
      event.currentTarget?.reset();
      router.refresh();
    } catch (e) {
      setError(e instanceof ApiProblem ? (e.problem.errors?.map((x) => `${x.field}: ${x.message}`).join("; ") || e.problem.detail) : String(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
      <div><Label htmlFor="name">Name</Label><Input id="name" name="name" required maxLength={200} /></div>
      <div><Label htmlFor="website">Website</Label><Input id="website" name="website" type="url" placeholder="https://" /></div>
      <div><Label htmlFor="industry">Industry</Label><Input id="industry" name="industry" /></div>
      <div><Label htmlFor="markets">Markets (ISO codes)</Label><Input id="markets" name="markets" placeholder="DE, AT" /></div>
      <div><Label htmlFor="currency">Currency</Label><Input id="currency" name="currency" defaultValue="EUR" pattern="[A-Za-z]{3}" required /></div>
      <div><Label htmlFor="cap">Monthly spend cap</Label><Input id="cap" name="cap" inputMode="decimal" placeholder="optional" /></div>
      <div className="sm:col-span-2"><FieldError message={error} /><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Create client"}</Button></div>
    </form>
  );
}
