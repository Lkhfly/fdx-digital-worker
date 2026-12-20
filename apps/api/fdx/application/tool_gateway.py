import hashlib
import secrets
from time import monotonic

from sqlalchemy import update

from fdx.adapters.proterial import runtime
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, emit, now, row, scope
from fdx.ports.tools import (
    ALL_TOOL_DESCRIPTIONS, CapabilityDenied, IDENTITY_SCOPE, IDENTITY_TOOLS, TOOL_DESCRIPTIONS,
    TOOL_SCOPE, VERSION, ToolResult,
)


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class ToolGateway:
    def __init__(self, store, rules=None):
        self.store = store
        self.rules = rules

    def issue(self, run, line_id, tools, *, scopes=(TOOL_SCOPE,), ttl=60):
        identity = run["mode"] == "identity_dsh"
        roster = IDENTITY_TOOLS if identity else TOOL_DESCRIPTIONS
        scope_key = IDENTITY_SCOPE if identity else TOOL_SCOPE
        if not set(tools) <= roster.keys() or not set(scopes) <= {scope_key}:
            raise ValueError("Unregistered capability")
        secret = secrets.token_urlsafe(32)
        with self.store.write() as cx:
            self._revoke(cx, run["id"])
            add(cx, s.capabilities, **scope(run), run_id=run["id"], digest=digest(secret),
                expires=now(min(ttl, 60)), line_id=line_id, tools=list(tools), scopes=list(scopes),
                left=8, revoked=False)
        return secret

    @staticmethod
    def _revoke(cx, run_id):
        cx.execute(update(s.capabilities).where(s.capabilities.c.run_id == run_id).values(revoked=True))

    def revoke(self, run_id):
        with self.store.write() as cx:
            self._revoke(cx, run_id)

    def _authorize(self, cx, token, name, line_id):
        cap = row(cx, s.capabilities, digest=digest(token)) if 30 <= len(token) <= 96 else None
        if not cap:
            return None, None, "invalid_capability"
        run = row(cx, s.runs, id=cap["run_id"], **scope(cap))
        case = row(cx, s.cases, id=cap["case_id"], workspace=cap["workspace"])
        if not run or not case or run["status"] != "running" or cap["revoked"] or cap["expires"] <= now():
            return run, cap, "expired_capability"
        if case["head"] != run["revision_id"]:
            return run, cap, "superseded_revision"
        if cap["left"] < 1:
            return run, cap, "lookup_budget"
        cx.execute(update(s.capabilities).where(s.capabilities.c.id == cap["id"]).values(left=cap["left"] - 1))
        if name not in cap["tools"] or line_id != cap["line_id"]:
            return run, cap, "lookup_denied"
        if run["mode"] == "identity_dsh":
            from fdx.application.fpt_identity import authorized_record
            if not authorized_record(cx, run, line_id):
                return run, cap, "lookup_denied"
        elif not row(cx, s.lines, **scope(run), line_id=line_id):
            return run, cap, "lookup_denied"
        return run, cap, None

    def _record(self, run, name, line_id, started, code, ids=()):
        if not run:
            return
        elapsed = int((monotonic() - started) * 1000)
        tool = name if name in ALL_TOOL_DESCRIPTIONS else "unregistered"
        with self.store.write() as cx:
            add(cx, s.tool_calls, workspace=run["workspace"], run_id=run["id"], tool=tool, version=VERSION,
                code=code, elapsed_ms=elapsed, evidence_ids=list(ids), line_id=line_id if code == "ok" else None)
            emit(cx, run, "tool", tool=tool, duration_ms=elapsed, code=code, evidence_ids=list(ids))

    async def call(self, token, name, line_id):
        started = monotonic()
        with self.store.write() as cx:
            run, cap, denied = self._authorize(cx, token, name, line_id)
        if denied:
            self._record(run, name, line_id, started, denied)
            raise CapabilityDenied(denied)
        try:
            value = await runtime.execute(
                self.store, run, name, {"line_id": line_id}, cap["scopes"],
                lambda tool, key, workspace: self._facts(cap, tool, key, workspace),
            )
        except Exception as exc:
            scope_key = IDENTITY_SCOPE if name in IDENTITY_TOOLS else TOOL_SCOPE
            code = "scope_denied" if scope_key not in cap["scopes"] else "tool_failed"
            self._record(run, name, line_id, started, code)
            raise CapabilityDenied(code) from exc
        with self.store.read() as cx:
            current = row(cx, s.capabilities, id=cap["id"])
            case = row(cx, s.cases, workspace=run["workspace"], id=run["case_id"])
            if current["revoked"] or current["expires"] <= now() or case["head"] != run["revision_id"]:
                raise CapabilityDenied("expired_capability")
        self._record(run, name, line_id, started, "ok", value.evidence_ids)
        return value

    def _facts(self, cap, tool, line_id, workspace):
        if workspace != cap["workspace"] or line_id != cap["line_id"]:
            raise CapabilityDenied("lookup_denied")
        with self.store.read() as cx:
            case = row(cx, s.cases, workspace=workspace, id=cap["case_id"])
            if tool in IDENTITY_TOOLS:
                from fdx.application.fpt_identity import identity_facts
                run = row(cx, s.runs, id=cap["run_id"], **scope(cap))
                if not case or case["head"] != cap["revision_id"] or not run or not self.rules:
                    raise CapabilityDenied("lookup_denied")
                return identity_facts(cx, self.rules, run, tool, line_id)
            line = row(cx, s.lines, **scope(cap), line_id=line_id)
            revision = row(cx, s.revisions, id=cap["revision_id"], workspace=workspace, case_id=cap["case_id"])
            if not case or case["head"] != cap["revision_id"] or not line or not revision:
                raise CapabilityDenied("lookup_denied")
            run = row(cx, s.runs, id=cap["run_id"], **scope(cap))
            analysis = None
            if run and run["data"].get("finding_id"):
                found = row(cx, s.findings, id=run["data"]["finding_id"], **scope(cap), line_id=line_id)
                analysis = found["payload"] if found else None
            ids, facts, exclusions = facts_for(tool, line, analysis, revision)
            if any(not row(cx, s.evidence, **scope(cap), id=e) for e in ids):
                raise CapabilityDenied("lookup_denied")
        return ToolResult(line_id=line_id, revision_id=cap["revision_id"], evidence_ids=ids,
                          facts=facts, exclusions=exclusions)


def facts_for(tool, line, analysis, revision):
    data = line["payload"]
    line_id = line["evidence_id"]
    if tool == "get_line":
        return [line_id, *data.get("supporting_evidence_ids", [])], {
            "sku": data.get("sku"), "product": data.get("catalogue_name"), "quantity": data.get("qty"),
            "unit": data.get("unit"), "warranty_months": data.get("warranty_months"),
            "approved_warranty": data.get("approved_warranty"), "missing": data.get("issues", []),
            "source_row": data.get("row"), "supporting_evidence_ids": data.get("supporting_evidence_ids", []),
        }, []
    if not analysis:
        raise CapabilityDenied("rules_unavailable")
    if tool == "get_price_breakdown":
        keys = ("status", "net_vnd", "ref", "ref_vnd", "gap_vnd", "variance_pct", "policy", "reasons")
        return analysis["evidence_ids"], {key: analysis.get(key) for key in keys}, []
    kind = "ceiling" if tool == "get_contract_terms" else "history"
    eligible = [r for r in analysis["eligible"] if r["kind"] == kind]
    excluded = [r for r in analysis["exclusions"] if r["kind"] == kind]
    ids = [r["evidence_id"] for r in eligible + excluded]
    return ids, {"as_of": revision["as_of"], "eligible": eligible}, excluded
