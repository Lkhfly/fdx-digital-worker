from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

from dw_agent_runtime.autonomy import AutonomyApprovalPolicy
from dw_agent_runtime.contracts import RunContext, ToolDefinition
from dw_agent_runtime.executor import ToolExecutor
from dw_agent_runtime.tools import RegisteredTool, ToolRegistry
from dw_kernel.errors import NotFoundError

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, scope
from fdx.ports.tools import ALL_TOOL_DESCRIPTIONS, IDENTITY_SCOPE, IDENTITY_TOOLS, TOOL_SCOPE, VERSION, ToolInput, ToolResult

RUNTIME_SYMBOLS = {
    "dw_agent_runtime.contracts": ["RunContext", "ToolDefinition"],
    "dw_agent_runtime.autonomy": ["AutonomyApprovalPolicy"],
    "dw_agent_runtime.tools": ["RegisteredTool", "ToolRegistry"],
    "dw_agent_runtime.executor": ["ToolExecutor", "ExecutionStorePort"],
    "dw_agent_runtime.context": ["access_context_from_run"],
}
REGISTERED = {name: f"fdx.{name}" for name in ALL_TOOL_DESCRIPTIONS}


class Clock:
    def now(self):
        return datetime.now(UTC)

    def new_uuid(self):
        return uuid4()


class SqliteRuntime:
    """Map the two persistence ports used by Dat's execution pipeline."""

    def __init__(self, store, run):
        self.store = store
        self.run = run

    def _owner(self, context):
        if str(context.workspace_id) != self.run["workspace"] or str(context.run_id) != self.run["id"]:
            raise NotFoundError("Run scope mismatch")
        return scope(self.run)

    async def find_succeeded(self, context, tool_name, idempotency_key):
        with self.store.read() as cx:
            found = row(cx, s.tool_executions, **self._owner(context), run_id=str(context.run_id),
                        tool=tool_name, idempotency_key=idempotency_key, status="succeeded")
        return SimpleNamespace(**found) if found else None

    async def record(self, context, *, execution_id, tool_name, tool_version, started_at, finished_at, **data):
        with self.store.write() as cx:
            add(cx, s.tool_executions, **self._owner(context), run_id=str(context.run_id), id=str(execution_id),
                tool=tool_name, version=tool_version, created_at=started_at.isoformat(),
                finished_at=finished_at.isoformat(), **data)

    @asynccontextmanager
    async def unit_of_work(self, context):
        if str(context.workspace_id) != self.run["workspace"] or str(context.principal_id) != self.run["actor_id"]:
            raise NotFoundError("Audit scope mismatch")
        with self.store.engine.connect() as cx:
            async def append(event):
                add(cx, s.platform_audits, **scope(self.run), id=str(event.id), run_id=str(event.run_id),
                    actor_id=str(event.actor_id), action=event.action, resource=event.resource_id,
                    policy=event.policy_decision, details=event.details, created_at=event.occurred_at.isoformat())

            async def commit():
                cx.commit()

            yield SimpleNamespace(audit=SimpleNamespace(append=append), commit=commit)


async def execute(store, run, name, args, scopes, read_facts):
    clock = Clock()
    persistence = SqliteRuntime(store, run)
    registry = ToolRegistry()

    def registration(tool_name):
        async def handler(payload, context):
            return read_facts(tool_name, payload.line_id, str(context.workspace_id))

        return RegisteredTool(
            ToolDefinition(
                name=REGISTERED[tool_name], version=VERSION, description=ALL_TOOL_DESCRIPTIONS[tool_name],
                input_schema_ref="contracts/tool-input.schema.json", output_schema_ref="contracts/tool-result.schema.json",
                required_scopes=frozenset({IDENTITY_SCOPE if tool_name in IDENTITY_TOOLS else TOOL_SCOPE}),
                side_effect_level="none", approval_policy="never",
                timeout_seconds=3, max_retries=0, idempotent=True, data_classification=frozenset({"internal"}),
            ), ToolInput, ToolResult, handler,
        )

    for tool_name in (IDENTITY_TOOLS if run["mode"] == "identity_dsh" else ALL_TOOL_DESCRIPTIONS.keys() - IDENTITY_TOOLS.keys()):
        registry.register(registration(tool_name))
    context = RunContext(
        run_id=UUID(run["id"]), tenant_id=UUID(run["workspace"]), workspace_id=UUID(run["workspace"]),
        actor_id=UUID(run["actor_id"]), worker_id="fdx-procurement", worker_version=VERSION, channel="web",
        plan_id="synthetic-demo", roles=frozenset({"analyst" if run["mode"] == "identity_dsh" else "buyer"}),
        scopes=frozenset(scopes),
        trace_id=run["id"], subject_ref=run["revision_id"],
        autonomy_level="A1", autonomy_ceiling="A1", approval_policy_version="1.0.0",
    )
    executor = ToolExecutor(registry, persistence, persistence.unit_of_work, clock, clock, AutonomyApprovalPolicy())
    return await executor.execute(name=REGISTERED[name], version=VERSION, raw_input=args, run_context=context)
