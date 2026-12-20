from pydantic import BaseModel, ConfigDict, Field

VERSION = "1.0.0"
TOOL_SCOPE = "fdx.evidence.read"
LINE_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]{0,31}$"
TOOL_DESCRIPTIONS = {
    "get_line": "Read the assigned quote line, its known and missing terms, and its source.",
    "get_contract_terms": "Read eligible contract ceilings, validity, and quantity tiers for the line.",
    "get_purchase_history": "Read eligible recent purchases and visible comparability exclusions for the line.",
    "get_price_breakdown": "Read stored net prices, reference choice, calculation, and policy for the line.",
}
IDENTITY_SCOPE = "fdx.identity.read"
IDENTITY_TOOLS = {
    "get_product_record": "Read one assigned FPT product observation, its original name, and explicit identity fields.",
    "get_identity_candidates": "Read authorized catalogue candidates, their distinguishing fields and evidence IDs.",
}
ALL_TOOL_DESCRIPTIONS = {**TOOL_DESCRIPTIONS, **IDENTITY_TOOLS}


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    line_id: str = Field(pattern=LINE_PATTERN)


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str = VERSION
    line_id: str
    revision_id: str
    evidence_ids: list[str]
    facts: dict
    exclusions: list[dict] = Field(default_factory=list)


class CapabilityDenied(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
