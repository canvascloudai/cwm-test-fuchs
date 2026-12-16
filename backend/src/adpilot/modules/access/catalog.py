"""Permission catalogue and system roles (BACKEND_ARCHITECTURE.md §5).

Permissions are code constants. The baseline migration seeds the same role →
permission mapping as literals; `tests/integration/test_access_seed.py` asserts the
database and this module agree, so a drift fails CI.
"""

from __future__ import annotations

import uuid
from enum import StrEnum


class Scope(StrEnum):
    ORG = "org"
    CLIENT = "client"


class P(StrEnum):
    # --- organization-level ---
    ORG_MANAGE = "org.manage"
    ORG_DELETE = "org.delete"
    ORG_MEMBER_READ = "org.member.read"
    ORG_MEMBER_MANAGE = "org.member.manage"
    BILLING_READ = "billing.read"
    BILLING_MANAGE = "billing.manage"
    AUDIT_READ = "audit.read"
    INTEGRATION_READ = "integration.read"
    INTEGRATION_MANAGE = "integration.manage"
    AD_ACCOUNT_ASSIGN = "ad_account.assign"
    CLIENT_CREATE = "client.create"
    # --- client-level (granted org-wide by org roles, or per client by client roles) ---
    CLIENT_READ = "client.read"
    CLIENT_UPDATE = "client.update"
    CLIENT_ARCHIVE = "client.archive"
    CLIENT_ACCESS_MANAGE = "client.access.manage"
    CLIENT_INTEL_READ = "client_intel.read"
    CLIENT_INTEL_EDIT = "client_intel.edit"
    CLIENT_INTEL_RUN_ANALYSIS = "client_intel.run_analysis"
    STRATEGY_READ = "strategy.read"
    STRATEGY_EDIT = "strategy.edit"
    STRATEGY_ACCEPT = "strategy.accept"
    CREATIVE_READ = "creative.read"
    CREATIVE_EDIT = "creative.edit"
    CREATIVE_GENERATE = "creative.generate"
    CAMPAIGN_READ = "campaign.read"
    CAMPAIGN_CREATE = "campaign.create"
    CAMPAIGN_EDIT = "campaign.edit"
    CAMPAIGN_SUBMIT = "campaign.submit"
    CAMPAIGN_APPROVE = "campaign.approve"
    CAMPAIGN_PUBLISH = "campaign.publish"
    CAMPAIGN_PAUSE = "campaign.pause"
    CAMPAIGN_ARCHIVE = "campaign.archive"
    PERFORMANCE_READ = "performance.read"
    OPTIMIZATION_READ = "optimization.read"
    OPTIMIZATION_POLICY_MANAGE = "optimization.policy.manage"
    OPTIMIZATION_APPROVE = "optimization.approve"
    OPTIMIZATION_KILL_SWITCH = "optimization.kill_switch"
    REPORT_READ = "report.read"
    REPORT_CREATE = "report.create"
    REPORT_SHARE = "report.share"


ORG_ONLY: frozenset[P] = frozenset(
    {
        P.ORG_MANAGE,
        P.ORG_DELETE,
        P.ORG_MEMBER_READ,
        P.ORG_MEMBER_MANAGE,
        P.BILLING_READ,
        P.BILLING_MANAGE,
        P.AUDIT_READ,
        P.INTEGRATION_READ,
        P.INTEGRATION_MANAGE,
        P.AD_ACCOUNT_ASSIGN,
        P.CLIENT_CREATE,
    }
)
CLIENT_SCOPED: frozenset[P] = frozenset(set(P) - ORG_ONLY)

READ_ONLY_CLIENT: frozenset[P] = frozenset(
    {
        P.CLIENT_READ,
        P.CLIENT_INTEL_READ,
        P.STRATEGY_READ,
        P.CREATIVE_READ,
        P.CAMPAIGN_READ,
        P.PERFORMANCE_READ,
        P.OPTIMIZATION_READ,
        P.REPORT_READ,
    }
)

# Fixed ids so migrations, seeds and tests agree.
SYSTEM_ROLE_IDS: dict[str, uuid.UUID] = {
    "org_owner": uuid.UUID("00000000-0000-7000-8000-000000000001"),
    "org_admin": uuid.UUID("00000000-0000-7000-8000-000000000002"),
    "org_member": uuid.UUID("00000000-0000-7000-8000-000000000003"),
    "org_billing": uuid.UUID("00000000-0000-7000-8000-000000000004"),
    "client_manager": uuid.UUID("00000000-0000-7000-8000-000000000011"),
    "client_editor": uuid.UUID("00000000-0000-7000-8000-000000000012"),
    "client_viewer": uuid.UUID("00000000-0000-7000-8000-000000000013"),
    "client_approver": uuid.UUID("00000000-0000-7000-8000-000000000014"),
}

SYSTEM_ROLES: dict[str, tuple[Scope, frozenset[P]]] = {
    "org_owner": (Scope.ORG, frozenset(P)),
    "org_admin": (Scope.ORG, frozenset(set(P) - {P.ORG_DELETE})),
    "org_member": (Scope.ORG, frozenset({P.ORG_MEMBER_READ})),
    "org_billing": (Scope.ORG, frozenset({P.ORG_MEMBER_READ, P.BILLING_READ, P.BILLING_MANAGE})),
    "client_manager": (Scope.CLIENT, CLIENT_SCOPED),
    "client_editor": (
        Scope.CLIENT,
        READ_ONLY_CLIENT
        | {
            P.CLIENT_INTEL_EDIT,
            P.CLIENT_INTEL_RUN_ANALYSIS,
            P.STRATEGY_EDIT,
            P.CREATIVE_EDIT,
            P.CREATIVE_GENERATE,
            P.CAMPAIGN_CREATE,
            P.CAMPAIGN_EDIT,
            P.CAMPAIGN_SUBMIT,
            P.REPORT_CREATE,
        },
    ),
    "client_viewer": (Scope.CLIENT, READ_ONLY_CLIENT),
    "client_approver": (Scope.CLIENT, frozenset({P.CLIENT_READ, P.CAMPAIGN_READ, P.CAMPAIGN_APPROVE, P.REPORT_READ})),
}

# Rank used to prevent privilege escalation: a member may only grant org roles of
# rank <= their own.
ORG_ROLE_RANK: dict[str, int] = {"org_member": 1, "org_billing": 2, "org_admin": 3, "org_owner": 4}

assert all(p in CLIENT_SCOPED for scope, perms in SYSTEM_ROLES.values() if scope == Scope.CLIENT for p in perms)
