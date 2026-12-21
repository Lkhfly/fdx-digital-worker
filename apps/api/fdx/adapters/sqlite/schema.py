from sqlalchemy import (
    JSON, Boolean, Column, ForeignKey, ForeignKeyConstraint, Index, Integer,
    LargeBinary, MetaData, String, Table, Text, UniqueConstraint,
)

metadata = MetaData()


def field(name, kind=String, **options):
    options.setdefault("nullable", False)
    return Column(name, kind, **options)


def table(name, *columns, scoped=False, revision=False, unique=None, extra=()):
    ownership = [field("workspace", ForeignKey("workspaces.id"))]
    if scoped:
        ownership.append(field("case_id"))
    if revision:
        ownership.append(field("revision_id"))
    constraints = list(extra)
    if scoped:
        constraints.extend((
            ForeignKeyConstraint(["case_id", "workspace"], ["cases.id", "cases.workspace"]),
            Index(f"ix_{name}_case", "workspace", "case_id"),
        ))
    if revision:
        constraints.append(ForeignKeyConstraint(
            ["revision_id", "case_id", "workspace"], ["revisions.id", "revisions.case_id", "revisions.workspace"]
        ))
    if unique:
        constraints.append(UniqueConstraint(*unique))
    return Table(name, metadata, field("id", primary_key=True), *ownership,
                 field("created_at"), *columns, *constraints)


workspaces = Table("workspaces", metadata, field("id", primary_key=True), field("code", unique=True),
                   field("created_at"))
actors = table("actors", field("handle", unique=True), field("name"), field("role"))
sessions = table("sessions", field("actor_id", ForeignKey("actors.id")), field("csrf"), field("expires"))
blobs = table("blobs", field("hash"), field("contents", LargeBinary), unique=("workspace", "hash"))
cases = table("cases", field("title"), field("supplier"), field("head", nullable=True),
              field("dedupe"), unique=("id", "workspace"),
              extra=(UniqueConstraint("workspace", "dedupe"),))
revisions = table("revisions", field("parent_id", nullable=True), field("hash"), field("filename"),
                  field("as_of"), field("supplier"), field("policy", JSON), field("reference_snapshot", JSON),
                  field("number", Integer), field("dedupe"), scoped=True,
                  unique=("id", "case_id", "workspace"),
                  extra=(UniqueConstraint("case_id", "dedupe"), UniqueConstraint("case_id", "number"),
                         ForeignKeyConstraint(["parent_id", "case_id", "workspace"],
                                              ["revisions.id", "revisions.case_id", "revisions.workspace"]),
                         ForeignKeyConstraint(["workspace", "hash"], ["blobs.workspace", "blobs.hash"])))
evidence = table("evidence", field("source"), field("sheet"), field("row_number", Integer), field("excerpt", JSON),
                 field("columns", JSON), field("hash"), scoped=True, revision=True)
lines = table("lines", field("line_id"), field("evidence_id", ForeignKey("evidence.id")), field("payload", JSON),
              scoped=True, revision=True, unique=("revision_id", "line_id"))
references = table("reference_records", field("ref"), field("payload", JSON), unique=("workspace", "ref"))
aliases = table("aliases", field("label"), field("sku"), field("version"),
                unique=("workspace", "label", "sku", "version"))
runs = table("runs", field("actor_id", ForeignKey("actors.id")), field("mode"), field("status"),
             field("dedupe"), field("data", JSON), field("adapter"), field("session_id", nullable=True),
             field("elapsed_ms", Integer, nullable=True), field("cost_usd", nullable=True),
             field("skill_hash", nullable=True), field("error", nullable=True), scoped=True, revision=True,
             unique=("revision_id", "dedupe"))
jobs = table("jobs", field("run_id", ForeignKey("runs.id"), unique=True), field("status"),
             field("attempts", Integer), field("lease", nullable=True), field("claim", nullable=True),
             scoped=True, revision=True, extra=(Index("ix_jobs_ready", "status", "lease"),))
events = table("events", field("run_id", ForeignKey("runs.id")), field("seq", Integer), field("kind"),
               field("payload", JSON), scoped=True, revision=True, unique=("run_id", "seq"))
findings = table("findings", field("run_id", ForeignKey("runs.id")), field("line_id"),
                 field("status"), field("payload", JSON), scoped=True, revision=True,
                 unique=("run_id", "line_id"), extra=(Index("ix_findings_revision", "revision_id", "status"),))
decisions = table("decisions", field("finding_id", ForeignKey("findings.id")),
                  field("actor_id", ForeignKey("actors.id")), field("version", Integer),
                  field("action"), field("reason", Text), field("outcome"), field("correction", nullable=True),
                  scoped=True, revision=True, unique=("finding_id", "version"))
bids = table("bids", field("supplier"), field("bid_key"), field("superseded_by", ForeignKey("bids.id"), nullable=True),
             field("evidence_ids", JSON), field("payload", JSON), scoped=True, revision=True,
             unique=("revision_id", "supplier", "bid_key"))
group_orders = table("group_orders", field("payload", JSON))
group_grants = table("group_grants", field("actor_id", ForeignKey("actors.id")),
                     field("visible_workspace", ForeignKey("workspaces.id")),
                     unique=("actor_id", "visible_workspace"))
requests = table("requests", field("payload", JSON))
capabilities = table("capabilities", field("run_id", ForeignKey("runs.id")),
                     field("digest", unique=True), field("expires"), field("line_id"),
                     field("tools", JSON), field("scopes", JSON), field("left", Integer),
                     field("revoked", Boolean), scoped=True, revision=True)
tool_calls = table("tool_calls", field("run_id", ForeignKey("runs.id"), nullable=True), field("tool"),
                   field("version"), field("code"), field("elapsed_ms", Integer), field("evidence_ids", JSON),
                   field("line_id", nullable=True))
tool_executions = table("tool_executions", field("run_id", ForeignKey("runs.id")), field("tool"), field("version"),
                        field("status"), field("input_hash"), field("output_hash", nullable=True),
                        field("output", JSON, nullable=True), field("idempotency_key", nullable=True),
                        field("error", nullable=True), field("attempts", Integer), field("finished_at"),
                        scoped=True, revision=True)
platform_audits = table("platform_audits", field("run_id", ForeignKey("runs.id")), field("actor_id"),
                        field("action"), field("resource"), field("policy"), field("details", JSON),
                        scoped=True, revision=True)
skill_versions = table("skill_versions", field("kind"), field("label"), field("content", Text), field("hash"),
                       field("state"), field("origin"), field("parent_id", ForeignKey("skill_versions.id"), nullable=True),
                       field("author"), field("correction_cases", JSON), unique=("workspace", "hash"))
corrections = table("corrections", field("cause"), field("outcome"), field("is_seed", Boolean),
                    scoped=True, unique=("case_id", "cause"))
replay_results = table("replay_results", field("skill_id", ForeignKey("skill_versions.id")), field("mode"),
                       field("status"), field("metrics", JSON))
approvals = table("approvals", field("skill_id", ForeignKey("skill_versions.id")),
                  field("actor_id", ForeignKey("actors.id")), field("action"), field("reason", Text))

# The FPT group intelligence catalogue, acquisition evidence and analyst resolutions.
fpt_sources = table("fpt_sources", field("kind"), field("label"), field("locator"),
                    field("digest"), field("payload", JSON), unique=("workspace", "digest"))
fpt_products = table("fpt_products", field("sku", unique=True), field("source_id", ForeignKey("fpt_sources.id")),
                     field("version"), field("payload", JSON))
fpt_observations = table("fpt_observations", field("record_key"), field("kind"),
                         field("source_id", ForeignKey("fpt_sources.id")), field("document"),
                         field("business_unit"), field("region"), field("day"), field("trusted", Boolean),
                         field("payload", JSON), unique=("workspace", "kind", "business_unit", "document"),
                         extra=(Index("ix_fpt_period", "workspace", "kind", "day"),))
fpt_confirmations = table("fpt_confirmations", field("observation_id", ForeignKey("fpt_observations.id")),
                          field("product_id", ForeignKey("fpt_products.id")), field("version", Integer),
                          field("actor_id", ForeignKey("actors.id")), field("source_id", ForeignKey("fpt_sources.id")),
                          field("reason", Text), field("part_number"), unique=("observation_id", "version"))
fpt_master_drafts = table("fpt_master_drafts", field("digest"), field("payload", JSON), field("locator"),
                          field("created_by", ForeignKey("actors.id")), field("state"),
                          field("decided_by", ForeignKey("actors.id"), nullable=True),
                          field("decided_at", nullable=True),
                          field("product_id", ForeignKey("fpt_products.id"), nullable=True),
                          unique=("workspace", "digest"))
fpt_item_mappings = table("fpt_item_mappings", field("business_unit"), field("code_key"), field("local_code"),
                           field("product_id", ForeignKey("fpt_products.id")),
                           field("source_id", ForeignKey("fpt_sources.id")),
                           field("approved_by", ForeignKey("actors.id")), field("reason", Text),
                           unique=("workspace", "business_unit", "code_key"))
