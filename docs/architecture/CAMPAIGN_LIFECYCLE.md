# Campaign Lifecycle

## 1. Two levels of state

A single status cannot describe both "is this campaign live?" and "is this pending change approved?". A live campaign must keep running while an edited version waits for approval. Therefore:

* **Campaign status** — the lifecycle the business sees (required states below).
* **Version status** — each immutable `campaign_versions` row has its own approval/publish status. Before the first publication, the campaign status mirrors its current version; after the first publication, edits travel as **change versions** while the campaign stays `ACTIVE`/`PAUSED`.

Every intended live state is a version. Optimization changes (e.g., budget +10%) also create a new version (`created_via=optimization`) so that `published_version.spec` always equals what ADPILOT believes is live.

## 2. Campaign state machine

```mermaid
stateDiagram-v2
  [*] --> DRAFT
  DRAFT --> VALIDATION : submit for review
  VALIDATION --> DRAFT : validation errors
  VALIDATION --> COMPLIANCE_REVIEW : valid
  COMPLIANCE_REVIEW --> DRAFT : blocking findings
  COMPLIANCE_REVIEW --> PENDING_APPROVAL : no blockers
  PENDING_APPROVAL --> APPROVED : approval policy satisfied
  PENDING_APPROVAL --> REJECTED : approver rejects
  PENDING_APPROVAL --> DRAFT : edited or withdrawn (request superseded)
  REJECTED --> DRAFT : edit (new version)
  APPROVED --> PUBLISHING : publish command (preconditions hold)
  APPROVED --> DRAFT : material edit (approval superseded)
  APPROVED --> PENDING_APPROVAL : approval expired or approver removed (re-request)
  PUBLISHING --> ACTIVE : all operations confirmed
  PUBLISHING --> PUBLISH_FAILED : non-retryable failure / retries exhausted
  PUBLISH_FAILED --> PUBLISHING : retry same approved version
  PUBLISH_FAILED --> DRAFT : edit (new version)
  ACTIVE --> PAUSED : pause (user, optimization, kill switch, platform)
  PAUSED --> ACTIVE : resume
  ACTIVE --> COMPLETED : end date reached / platform completed
  PAUSED --> COMPLETED : end date reached
  DRAFT --> ARCHIVED
  REJECTED --> ARCHIVED
  APPROVED --> ARCHIVED
  PUBLISH_FAILED --> ARCHIVED
  PAUSED --> ARCHIVED
  COMPLETED --> ARCHIVED
  ARCHIVED --> [*]
```

### Transition table

| From | To | Trigger | Actor | Guards |
|---|---|---|---|---|
| DRAFT | VALIDATION | `submit` | user (`campaign.submit`) | ad account assigned to client; spec complete |
| VALIDATION | DRAFT / COMPLIANCE_REVIEW | validator result | system | deterministic |
| COMPLIANCE_REVIEW | DRAFT / PENDING_APPROVAL | compliance result | system | blockers → DRAFT; warnings require acknowledgement (audited) |
| PENDING_APPROVAL | APPROVED | `approvals.granted` | system (event) | decision hashes = version `content_hash`; policy satisfied; SoD |
| PENDING_APPROVAL | REJECTED | `approvals.rejected` | system (event) | |
| PENDING_APPROVAL / APPROVED | DRAFT | `edit` | user (`campaign.edit`) | creates version n+1; request → `superseded` |
| APPROVED | PENDING_APPROVAL | approval expired / approver lost access | system | re-request with same hash |
| APPROVED / PUBLISH_FAILED | PUBLISHING | `publish` | user (`campaign.publish`) or scheduled publish created by such a user | see §5 |
| PUBLISHING | ACTIVE / PUBLISH_FAILED | gateway result | system | all ops confirmed / failure |
| ACTIVE | PAUSED | `pause` | user (`campaign.pause`), guardrail engine, kill switch, status sync (paused on platform) | pausing never requires approval (safety-reducing action) |
| PAUSED | ACTIVE | `resume` | user (`campaign.publish`) | published version still approved (hash); client caps hold; kill switch off |
| ACTIVE / PAUSED | COMPLETED | end date / platform status | system | |
| * (non-live) | ARCHIVED | `archive` | user (`campaign.archive`) | live campaigns must be paused/completed first |

Notes:
* `PUBLISHING` is not user-cancellable once operations are `sent`; a cancel request stops scheduling further operations and leaves already created entities **paused**, then → `PUBLISH_FAILED` with reason `cancelled`.
* Platform-side changes discovered by status sync (someone paused in Ads Manager) update campaign status and create a `drift` record + audit entry; they do not create approved versions.

## 3. Version state machine (change sets on live campaigns)

```mermaid
stateDiagram-v2
  [*] --> V_DRAFT
  V_DRAFT --> V_VALIDATING
  V_VALIDATING --> V_DRAFT : errors
  V_VALIDATING --> V_IN_REVIEW : valid + no compliance blockers
  V_IN_REVIEW --> V_APPROVED : approved
  V_IN_REVIEW --> V_REJECTED : rejected
  V_DRAFT --> V_SUPERSEDED : newer version created
  V_IN_REVIEW --> V_SUPERSEDED : newer version created
  V_APPROVED --> V_SUPERSEDED : newer version created before publish
  V_APPROVED --> V_PUBLISHING : publish
  V_PUBLISHING --> V_PUBLISHED : confirmed (becomes published_version)
  V_PUBLISHING --> V_PUBLISH_FAILED : failed
  V_PUBLISH_FAILED --> V_PUBLISHING : retry
  V_PUBLISHED --> V_HISTORICAL : a newer version is published
  V_REJECTED --> [*]
  V_SUPERSEDED --> [*]
  V_HISTORICAL --> [*]
```

At most one version per campaign may be in `V_PUBLISHING` (DB partial unique index). At most one "open" version (`V_DRAFT | V_VALIDATING | V_IN_REVIEW | V_APPROVED`) exists at a time; editing creates a new version that supersedes the open one.

## 4. Versioning rules

* Versions are **immutable** once created. "Editing" = creating version n+1 by copying n and applying a patch.
* `content_hash` = SHA-256 over canonical JSON (sorted keys, normalized numbers, UTF-8 NFC) of the `spec` **plus** the `content_hash` of every referenced `creative_version` and asset `sha256`. Changing an image file therefore changes the campaign hash.
* `material_hash` = hash over approval-relevant fields. **Non-material** (no re-approval needed, but still versioned and published): internal notes, internal labels, display-only name changes *if* org setting `name_change_requires_approval=false`.
* **Material** (re-approval required): objective, budgets and bidding, schedule, geo/language/audience targeting, placements, creatives (text, media, URLs, CTA), conversion goals, ad account, special-category declarations, adding/removing ad groups or ads.
* Optimization-created versions carry `authorization_ref` = guardrail decision or optimization approval; they do not need campaign approval **only** when the change is within the policy approved by an authorised human (the policy itself is an approved artefact — see OPTIMIZATION_ENGINE.md).

## 5. Publish authorisation — how unauthorised publication is prevented

All of the following must hold, checked in the API **and re-checked in the worker immediately before the first operation and before activation** (to close time-of-check/time-of-use gaps):

1. Version status `V_APPROVED` (or `V_PUBLISH_FAILED` for retry) and it is the campaign's `approved_version_id`.
2. A granted `approval_request` exists for `(campaign_version, version, content_hash)`; recomputed hash of the stored spec + referenced creatives equals the approved hash (detects tampering or reference drift).
3. Each approving decision was made by a user who **currently** holds `campaign.approve` on the client (membership not revoked) and, with SoD enabled, is not the version author.
4. Requesting user holds `campaign.publish` on the client.
5. Approval not expired (`expires_at`, default 7 days, org-configurable).
6. Ad account is assigned to the campaign's client, integration status `connected`, ad account currency equals spec currency.
7. Spend guardrails: daily/total budget ≤ client caps; plan entitlements (active campaigns limit).
8. No kill switch engaged at global/org/client/account scope.
9. Provider capability check passes for the pinned API version.

The gateway (ADR-0009) independently verifies the `AuthorizationProof` (approval id + hash) attached to each operation; there is no code path to send a mutation without one.

## 6. Editing an approved campaign before publishing

* Edit → new version n+1 (`V_DRAFT`), version n → `V_SUPERSEDED`, its approval request → `superseded`, campaign status → `DRAFT`.
* The UI shows a diff between n+1 and the last approved version and warns that approval will be lost **before** the edit is saved.
* If version n was already `V_PUBLISHING`, edits are blocked until publishing finishes (409 Conflict).

## 7. Editing a live (ACTIVE/PAUSED) campaign

* Edit creates change version n+1; campaign remains `ACTIVE`. Version goes through validation → compliance → approval. Publishing n+1 computes a **diff plan** against the published version and sends only changed entities. On success n+1 becomes `published_version_id`.
* Pausing/resuming do not create versions (status is a live attribute, not configuration), but are audited and recorded as ad operations.

## 8. Approval invalidation summary

| Event | Effect |
|---|---|
| Material edit (new version) | Old request `superseded` |
| Referenced creative version replaced | Requires new campaign version → superseded |
| Approval expiry reached | Request `expired`; campaign → `PENDING_APPROVAL` (re-request) |
| Approver membership/role revoked before publish | Approval decisions by that user voided; policy re-evaluated; may revert to `PENDING_APPROVAL` |
| Ad account reassigned / integration revoked | Publishing blocked (precondition), approval kept |
| Client caps lowered below campaign budget | Publishing blocked by guardrails; edit required |
| Approval policy for client changed to stricter | Pending requests re-evaluated against new policy; already granted approvals remain valid (policy snapshot) unless org setting `reapply_policy_changes=true` |
