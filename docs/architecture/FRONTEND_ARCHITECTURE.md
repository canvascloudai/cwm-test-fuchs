# Frontend Architecture

## 1. Stack

Next.js 16 (App Router) · React · TypeScript (`strict`, `noUncheckedIndexedAccess`) · Tailwind CSS · shadcn/ui (Radix primitives) · TanStack Query · React Hook Form + Zod · generated OpenAPI client · Recharts (or visx) for charts · `next-intl` for i18n · Playwright + Vitest + Testing Library.

## 2. Role of Next.js: UI + Backend-for-Frontend

* **BFF**: Next.js route handlers implement OIDC login/callback/logout, keep the session server-side (Redis), refresh tokens, and proxy `/api/*` to FastAPI attaching `Authorization: Bearer`. The browser never sees access/refresh tokens.
* **No business logic in Next.js**. Server Components fetch data from the API (server-to-server, with the user's token) for first paint; client components use TanStack Query through the BFF proxy for interactivity.
* Deployed as a standalone Node container (`output: "standalone"`) next to the API in the same region (ADR-0014); Vercel not used in MVP to keep a single hosting/data-residency boundary.

## 3. Routing and layouts

```
app/
├── (public)/
│   ├── login/                      → redirects to IdP
│   ├── invite/[token]/
│   └── share/report/[token]/       → read-only shared report (no session)
├── auth/                           → route handlers: login, callback, logout, backchannel-logout
├── api/[...path]/route.ts          → BFF proxy (CSRF + origin checks, streaming/SSE passthrough)
├── (app)/
│   ├── layout.tsx                  → session guard, user + orgs query, toasts, command palette
│   ├── select-organization/
│   └── o/[orgSlug]/
│       ├── layout.tsx              → OrgProvider (org from URL), sidebar nav, permission context
│       ├── overview/
│       ├── clients/
│       │   ├── page.tsx
│       │   └── [clientId]/
│       │       ├── layout.tsx      → ClientProvider (client from URL), client header & tabs
│       │       ├── overview/  intelligence/  strategy/  creatives/  campaigns/
│       │       ├── optimization/  analytics/  reports/  settings/
│       ├── campaigns/              → cross-client list
│       │   └── [campaignId]/       → overview, versions, builder, approvals, performance, history
│       ├── creative-studio/
│       ├── agents/                 → runs list, run inspector
│       ├── optimization/           → policies, actions queue, kill switches
│       ├── analytics/
│       ├── reports/
│       ├── approvals/              → "My approvals" inbox
│       ├── integrations/
│       └── settings/               → organization, members, roles, billing, security, audit log
```

* Org and client context come **from the URL** (shareable links, no hidden state); `OrgProvider`/`ClientProvider` expose ids, effective permissions and formatting preferences (currency, tz, locale).
* Error boundaries (`error.tsx`) per segment; `not-found.tsx` for 404 (including cross-tenant ids).
* Loading UI (`loading.tsx`) with skeletons per segment; Suspense for streamed server components.

## 4. Feature module structure

```
src/
├── features/<feature>/            # clients, campaigns, creatives, approvals, optimization, analytics, reports, integrations, agents, settings, billing
│   ├── api/                       # query keys, hooks wrapping generated client (useCampaign, usePublishCampaign)
│   ├── components/                # feature UI
│   ├── forms/                     # RHF + Zod schemas (derived from generated schemas, refined)
│   └── lib/                       # pure helpers (diff rendering, status mapping)
├── components/ui/                 # shadcn/ui generated primitives (owned code)
├── components/shared/             # DataTable, MoneyInput, MoneyDisplay, DateRangePicker, StatusBadge, EmptyState, ConfirmDialog, PermissionGate
├── lib/api/                       # fetch wrapper (problem+json parsing, idempotency keys, ETag/If-Match), SSE client
├── lib/auth/                      # session helpers (server only)
├── lib/money.ts                   # BigInt micros ↔ display, never float math
└── lib/i18n/
```

Rules: features import from `components/*` and `lib/*`, not from each other's internals (ESLint boundaries plugin). Server-only modules marked `import "server-only"`.

## 5. Data fetching and state

* **Server state**: TanStack Query; query keys include `orgId` (and `clientId`) so caches never mix tenants; switching org clears caches.
* **Mutations**: hooks generate an `Idempotency-Key` per user intent (stored in component state so retries reuse it), send `If-Match` for edits, optimistic updates only for low-risk toggles (notifications), never for publish/approve/budget.
* **Long-running operations**: mutation returns `workflow_run_id`; UI subscribes to SSE stream and invalidates relevant queries on completion.
* **Client state**: minimal (UI preferences, builder draft state) in React state/Zustand; URL search params for filters.
* **Permissions**: `usePermissions()` → hide/disable UI elements via `PermissionGate`; server remains authoritative (403/404 handled gracefully).

## 6. Forms and validation

* Zod schemas generated from OpenAPI, refined per form (cross-field rules such as end date ≥ start date, budget allocation sums).
* Money inputs use string → BigInt micros conversion respecting currency minor units; no floats.
* Server validation errors (`errors[].field`) mapped onto form fields.
* Campaign builder: multi-step form with autosave to a draft version (debounced, `If-Match`), per-platform field visibility from the provider capability descriptor returned by the API.

## 7. Error handling

* Fetch wrapper parses problem+json → typed `ApiError {status, code, detail, errors, requestId}`.
* 401 → BFF attempts refresh; failure → redirect to login preserving return URL.
* 403 → inline "no permission" state; 404 → not-found boundary; 409/412 → conflict dialog offering reload/diff; 402 → upgrade prompt; 429 → toast with retry time; 5xx → error boundary with request id for support.

## 8. Design system

* shadcn/ui components with design tokens (CSS variables) for colour, radius, spacing; light/dark themes; WCAG 2.2 AA (contrast, focus rings, keyboard navigation, ARIA via Radix).
* Domain components: `StatusBadge` (campaign/version/op statuses with consistent colours), `MoneyDisplay`, `MetricCard`, `TrendChart`, `DiffViewer` (version diffs), `ApprovalPanel`, `GuardrailExplainer`, `AgentRunTimeline`, `ProviderIcon`, `PlatformPreview` (ad previews per platform).
* Storybook for shared/domain components (post-M1).

## 9. Main navigation and screens

| Nav item | Screens | Purpose |
|---|---|---|
| **Overview** | Org dashboard | Spend/performance across clients, pending approvals, alerts (integration issues, failed publishes, guardrail denials), recent agent activity |
| **Clients** | Client list; Client overview; Intelligence (business & brand profile, sources, versions); Strategy (list, editor, proposal from AI); Client settings (caps, members, approval policy, ad accounts) | Manage each client's knowledge, plan, access and limits |
| **Campaigns** | Cross-client list with filters; Campaign detail (summary, structure tree, versions + diff, validation & compliance findings, approvals, publish history/operations, performance, change log); Campaign builder (AI draft + manual edit); Publish dialog (preconditions checklist) | Build, review, approve, publish, monitor |
| **Creative Studio** | Creative library (by client), generator (brief → variants), editor with platform previews and format checks, asset upload | Produce and manage creatives |
| **AI Agents** | Workflow runs list, run inspector (steps, inputs/outputs, tool calls, cost, retry/cancel), agent usage & credits | Transparency and control over AI work |
| **Optimization** | Policies per client (mode, limits), action queue (recommendations, awaiting approval, executed, denied with reasons), kill switches, outcome tracking | Safe performance management |
| **Analytics** | Cross-platform performance explorer (date range, level, breakdown, comparisons), data freshness indicators, attribution notes per platform | Analysis |
| **Reports** | Report definitions & schedules, generated reports, share links, narrative editor | Client reporting |
| **Integrations** | Provider connections, ad accounts & client assignment, health, scopes, reconnect | Platform connectivity |
| **Settings** | Organization profile, members & invitations, roles, security (sessions, SSO for Enterprise), billing & usage, audit log, data export/deletion | Administration |
| *(Approvals inbox)* | Pending items for the current user, approval detail with immutable snapshot + diff | Accessible from header badge; client approvers land here |

Client approvers (external) see a reduced shell: Approvals inbox, approved/active campaigns of their client, reports.

## 10. Internationalisation

* UI strings via `next-intl`; initial locales `en`, `de`, `sk`/`cs` (confirm market priority — Q-12); ICU message format.
* Formatting by `Intl` with user locale; money formatting uses currency of the data, never the user's.
* Content language (ads) is per client/campaign, independent from UI language.

## 11. Security in the frontend

* CSP with nonces (middleware), no inline scripts without nonce, no third-party scripts in the app (analytics via first-party proxy if any).
* Asset previews served from a separate asset domain / pre-signed URLs with `Content-Disposition` controls.
* Markdown rendering (AI narratives) through a sanitiser; links `rel="noopener noreferrer"`.
* BFF proxy enforces Origin checks and CSRF header for non-GET requests; strips hop-by-hop headers; limits body size.
