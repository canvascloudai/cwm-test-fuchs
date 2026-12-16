"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldError, Input } from "@/components/ui/input";
import { api, ApiProblem, newIdempotencyKey } from "@/lib/client/api";
import type { Accepted, WorkflowRun } from "@/lib/api/types";

const ACTIVE = new Set(["pending", "running"]);

export function DemoBriefPanel({ orgId, clientId, canRun, initialRuns }: { orgId: string; clientId: string; canRun: boolean; initialRuns: WorkflowRun[] }) {
  const queryClient = useQueryClient();
  const [focus, setFocus] = useState("");
  // One idempotency key per user intent: retries of the same click reuse it.
  const [intentKey, setIntentKey] = useState(newIdempotencyKey);
  const runsKey = ["org", orgId, "client", clientId, "workflow-runs"];

  const runs = useQuery({
    queryKey: runsKey,
    queryFn: () => api<WorkflowRun[]>(`/v1/organizations/${orgId}/clients/${clientId}/workflow-runs`),
    initialData: initialRuns,
    refetchInterval: (q) => (q.state.data?.some((r) => ACTIVE.has(r.status)) ? 1500 : false),
  });
  const latestId = runs.data?.[0]?.id;
  const latest = useQuery({
    queryKey: ["org", orgId, "workflow-run", latestId],
    enabled: Boolean(latestId),
    queryFn: () => api<WorkflowRun>(`/v1/organizations/${orgId}/workflow-runs/${latestId}`),
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 1500 : false),
  });

  const start = useMutation({
    mutationFn: () =>
      api<Accepted>(`/v1/organizations/${orgId}/clients/${clientId}/workflow-runs`, {
        method: "POST", idempotencyKey: intentKey, body: { definition_key: "demo_client_brief", input: { focus: focus || null } },
      }),
    onSuccess: () => { setIntentKey(newIdempotencyKey()); queryClient.invalidateQueries({ queryKey: runsKey }); },
  });
  const ack = useMutation({
    mutationFn: (runId: string) => api(`/v1/organizations/${orgId}/workflow-runs/${runId}/signal`, { method: "POST", body: { step_key: "await_ack", payload: { note: "acknowledged in UI" } } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["org", orgId] }),
  });

  const run = latest.data;
  const brief = run?.steps?.find((s) => s.step_key === "summarize" && s.status === "succeeded")?.output?.brief as
    | { summary: string; focus_markets: string[]; open_questions: string[] } | undefined;
  const error = [start.error, ack.error].find(Boolean);

  return (
    <div className="mt-4 space-y-4">
      {canRun ? (
        <div className="flex gap-2">
          <Input placeholder="Focus (optional)" value={focus} onChange={(e) => setFocus(e.target.value)} maxLength={500} />
          <Button onClick={() => start.mutate()} disabled={start.isPending}>Run</Button>
        </div>
      ) : <p className="text-sm text-zinc-500">You can view runs but not start them.</p>}
      <FieldError message={error instanceof ApiProblem ? error.problem.detail : error ? String(error) : undefined} />
      {run ? (
        <div className="space-y-3 text-sm">
          <p>Latest run: <strong>{run.status}</strong></p>
          <ol className="space-y-1">
            {run.steps?.map((s) => (
              <li key={s.id} className="flex justify-between border-b border-zinc-100 py-1 dark:border-zinc-800">
                <span>{s.step_key} (attempt {s.attempt})</span><span>{s.status}</span>
              </li>
            ))}
          </ol>
          {brief ? (
            <div className="rounded-md bg-zinc-100 p-3 dark:bg-zinc-800">
              <p>{brief.summary}</p>
              <p className="mt-1 text-zinc-500">Markets: {brief.focus_markets.join(", ") || "—"}</p>
              <ul className="mt-1 list-disc pl-5">{brief.open_questions.map((q) => <li key={q}>{q}</li>)}</ul>
            </div>
          ) : null}
          {run.status === "waiting" && canRun ? <Button variant="outline" onClick={() => ack.mutate(run.id)} disabled={ack.isPending}>Acknowledge brief</Button> : null}
        </div>
      ) : <p className="text-sm text-zinc-500">No runs yet.</p>}
    </div>
  );
}
