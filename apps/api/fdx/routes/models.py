from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from fdx.ports.tools import LINE_PATTERN
from fdx.settings import IdentityProvider


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignIn(Input):
    identity: Literal["buyer", "reviewer", "analyst", "other-buyer"]


class SessionView(BaseModel):
    name: str
    role: str
    handle: str
    csrf_token: str


class PreviewLine(BaseModel):
    line_id: str
    name: str
    sku: str | None
    qty: str | None
    row: int
    issues: list[str]


class ColumnView(BaseModel):
    column: str
    heading: str
    label: str


class Preview(BaseModel):
    case_id: str
    revision_id: str
    number: int
    parent_id: str | None
    as_of: str
    supplier: str
    filename: str
    policy: str
    columns: dict[str, ColumnView]
    lines: list[PreviewLine]


class RevisionView(BaseModel):
    id: str
    number: int
    parent_id: str | None
    filename: str
    created_at: str


class CaseView(BaseModel):
    id: str
    head: str
    title: str
    supplier: str
    created_at: str
    revisions: list[RevisionView] = []


class IdResponse(BaseModel):
    run_id: str


class AuditInput(Input):
    rerun: bool = False


class InvestigationInput(Input):
    question: Literal["explain", "clarify", "auto"] = "auto"
    rerun: bool = False


class DecisionInput(Input):
    version: int = Field(ge=0)
    action: Literal["request_requote", "ask_warranty", "review_history", "close_review"]
    reason: str = Field(min_length=3, max_length=500)
    outcome: Literal["pending", "confirmed", "dismissed"]
    correction: Literal["warranty_already_provided", "terms_conflict", "reference_ineligible"] | None = None


class SimulateInput(Input):
    line_id: str = Field(pattern=LINE_PATTERN)
    quantity: int = Field(strict=True, ge=1, le=10_000_000)


class RefView(BaseModel):
    ref: str
    kind: str
    evidence_id: str
    qty: str | int
    net_vnd: str | int
    warranty_months: str | int | None = None
    as_of: str
    valid_to: str | None = None
    reason: str | None = None


class Finding(BaseModel):
    line_id: str
    sku: str | None
    name: str
    quantity: str | None
    unit: str
    warranty_months: str | None
    unit_quote_vnd: str | None
    tax_basis: str
    tax_pct: str | None
    status: Literal["above_ceiling", "history_alert", "within_reference", "needs_review"]
    policy: str
    net_vnd: str | None
    ref: str | None
    ref_vnd: str | None
    gap_vnd: str | None
    variance_pct: str | None
    dat_history_pct: str | None
    dat_history_verdict: str | None
    history_ref: RefView | None
    reasons: list[str]
    eligible: list[RefView]
    exclusions: list[RefView]
    evidence_ids: list[str]
    selected_evidence_id: str | None
    id: str | None = None
    decision_version: int = 0
    decision: dict[str, Any] | None = None


class Summary(BaseModel):
    ceiling_vnd: str
    history_vnd: str
    unresolved: int
    count: int


class Findings(BaseModel):
    run_id: str | None
    items: list[Finding]
    summary: Summary
    realized_vnd: str


class Simulation(BaseModel):
    simulation: bool
    original_qty: str | None
    scenario_qty: int
    result: Finding


class Evidence(BaseModel):
    id: str
    source: str
    sheet: str
    row_number: int
    excerpt: dict[str, Any]
    columns: dict[str, ColumnView]
    hash: str


class RunEvent(BaseModel):
    seq: int
    kind: str
    payload: dict[str, Any]
    created_at: str


class RunView(BaseModel):
    id: str
    case_id: str
    revision_id: str
    status: str
    mode: str
    adapter: str
    created_at: str
    elapsed_ms: int | None
    cost_usd: str | None
    error: str | None
    verified: bool
    result: dict[str, Any] | None
    finding_id: str | None
    events: list[RunEvent] = []
    provider: IdentityProvider | None = None


class ModelOption(BaseModel):
    id: IdentityProvider
    label: str
    model: str | None
    available: bool


class Capabilities(BaseModel):
    db_ready: bool
    synthetic: bool
    dat_commit: str | None
    pricing_adapter: str
    tool_executor: str
    dsh_state: str
    model: str | None
    last_verified_at: str | None
    blockers: list[str]
    build_verification: dict[str, str]
    identity_providers: list[ModelOption]
