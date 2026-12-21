# Price Intelligence Digital Worker for FPT Corporation

Technical architecture and AI engineering guide for the digital worker built by FPT Digital (FDX).

The worker answers a purchasing question: when three FPT units use different names for an item, which purchases are actually for the same product, and what did the units pay for it? The order matters. Comparing prices before establishing product identity can turn a difference in colour, warranty, or pack size into a misleading negotiation lead.

The main workspace uses a canonical product catalogue, deterministic identity checks, historical purchase records, and sourced market listings. DeepSeek Harness (DSH) runs optional, bounded AI investigations. Python validates the evidence and computes the prices. An analyst can verify a product association and save a subsidiary item-code mapping for future purchases.

## 1. Which component does what?

| Component | Responsibility |
| --- | --- |
| FDX web app, Next.js and TypeScript | Vietnamese workspaces, file uploads, evidence links, analyst decisions, and run status. The browser uses one same-origin API. |
| FDX API and worker, FastAPI and Python | Validate input, enforce roles, maintain the product master, queue jobs, apply identity and price policy, and validate AI results. |
| SQLite with SQLAlchemy and Alembic | Keep observations, source records, products, analyst confirmations, mappings, quote revisions, jobs, tool audits, and model results. |
| Bundled Proterial code | Supply name and code normalisation, candidate hints, numeric parsing, procurement comparison primitives, and the real `ToolExecutor` used by agent tools. |
| DeepSeek Harness | Run the model session, load the selected tools, invoke tool callbacks, and add their results to subsequent model requests. |
| DeepSeek Flash or Qwen | Interpret the supplied evidence and produce a structured proposal or assessment. The provider runs inference remotely. |

**DeepSeek Harness and DeepSeek Flash are different components.** Harness is the runtime installed inside the runner image. DeepSeek Flash is a model accessed through a remote API. FDX provides the business policy, tool implementation, data access, provider routing, and the checks that decide whether a result can be displayed. [Pinned DeepSeek Harness Python SDK guide](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/docs/user/guide/python-sdk.md)

```mermaid
flowchart LR
    B["Browser"] --> W["Next.js web and API proxy"]
    W --> A["FastAPI public routes"]
    A --> S[("SQLite")]
    J["Python worker"] --> S
    J --> P["FDX identity and price policy"]
    J --> H["FDX Harness supervisor"]
    H <-->|stdin and stdout| R["Isolated Docker runner<br/>DeepSeek Harness and Cordis plugin"]
    H --> M["Host provider proxy"]
    M --> L["Approved Messages endpoint<br/>DeepSeek or Qwen"]
    H --> G["Internal tool gateway"]
    G --> T["Proterial ToolExecutor"]
    T --> F["Scoped Python evidence readers"]
    F --> S
```

FDX runs as a single deployable directory. The web server defaults to loopback port `3210`, the public API to `8210`, and the internal tool API to `8211`. The hosted demo puts an authenticated HTTPS entry point in front of the web server. The API proxy forwards allowed routes and the Python API checks the origin and session CSRF token for changes. The worker and API share the same SQLite store. [Composition root](../apps/api/fdx/bootstrap.py) · [Process launcher](../scripts/dev.py) · [Hosting guide](hosting.md)

## 2. How a purchase record becomes a comparable price

### Intake and the product master

An **observation** is one source's record of a product. It can contain a name, manufacturer, model, manufacturer part number (MPN), colour, connection type, pack size, order quantity, warranty, and price. It points back to a source such as a workbook row or a public listing. **A canonical product** is an approved catalogue entry with one standard SKU and a defined configuration. The same product can have several aliases and many purchase observations.

The seed starts with six canonical SKUs in four categories and 116 simulated internal purchase observations across three FPT units and two quarters. The master view shows source evidence, alternate names, linked purchase records, and approved item codes. XLSX or CSV master imports first create drafts. An analyst approves each addition, and the importer checks for duplicate SKUs and manufacturer part numbers. [Demo data and source fields](fpt-evidence.md) · [Product master implementation](../apps/api/fdx/application/product_master.py)

### Candidate retrieval and identity verification

1. **Normalise labels and identifiers.** FDX uses Proterial's string and code helpers, folds Vietnamese diacritics for matching, and handles specific equivalents, such as `LOGI` and `Logitech`, or `xám` and `grey`.
2. **Rank possible products.** Exact manufacturer parts, matching models, known aliases, word overlap, and a hint from Proterial's line matcher contribute to candidate ranking. A weighted heuristic orders up to six suggestions. Verification happens in the next step using distinct business rules.
3. **Verify material fields.** Python can verify a unique, conflict-free manufacturer part match. It can also verify a unique candidate with a matching manufacturer, known model or exact alias, and complete matching colour, connection, and pack size. An explicit contradiction on a candidate with the supplied MPN blocks verification. A supplied part absent from the catalogue is also treated as a conflict.
4. **Record human evidence.** An analyst can confirm an eligible ambiguous observation by entering the exact manufacturer part from a checked source and recording the basis. Each confirmation has a version. For a verified or confirmed observation with a subsidiary item code, the analyst can approve a reusable mapping scoped to the workspace and business unit. Later rows can reuse it while contradictory product details still block resolution.
5. **Pass resolved identities into analytics.** Unresolved candidates remain visible for review. Their prices stay outside the selected SKU's comparable group.

| Demo row | What happens |
| --- | --- |
| `I131` | Variant naming still resolves to the grey Logitech M185, `M185-GREY`, manufacturer part `910-002255`. This is the positive live Harness test. |
| `I-ALIAS` | “M185 không dây cho văn phòng” names a product family. The missing part and configuration keep the row in review, since the catalogue has several M185 variants. |
| `I-CONFLICT` | The row supplies part `910-002255` for the grey mouse and explicitly says the item is red. Expected AI behaviour is to request review or abstain. A proposal that conflicts with the catalogue fails validation. |
| `PO-MASTER-01` and `PO-MASTER-02` | An analyst adds the sample hub, verifies the first row, and maps `FPT-A / USB-HUB-07`. The second row can reuse that mapping even with a generic description. |

The resolver handles declared attributes and catalogue aliases. Administering the master is therefore part of the matching system. If an Excel file has stock codes for products the master has never seen, analysts need to add those identities and their distinguishing fields. The demo uses an in-process catalogue scan and deterministic ranking. Embedding retrieval, supplier taxonomy enrichment, and measured accuracy across a real pilot catalogue are additional work. [Identity resolver](../apps/api/fdx/domain/identity.py) · [Scoped observation and confirmation logic](../apps/api/fdx/application/fpt.py) · [Product master tests](../tests/integration/test_product_master.py)

### Historical and market price comparisons

The benchmark selects a standard SKU, a quarter, and a quantity band. Python filters for compatible VND per-item purchases, quantity, product warranty, condition, VAT basis, and delivery. Eligible internal records must be completed, and a comparable unit/region/period group needs at least three orders. The median uses one VAT-inclusive unit-price observation per qualifying order. The number of units purchased is summed separately.

The market view uses seeded public listing extracts and analyst-uploaded observations. A source carries its URL, access date, captured values, and commercial terms. The current demo evaluates listing date and freshness against the fixture's as-of date. Promotions, stale listings, and mismatched products or terms remain visible with exclusion reasons. A public listing gives a directional merchandise price. Delivery, volume discounts, and commercial terms still need checking before treating a gap as a delivered-cost saving. Python selects the stored listings and computes the median. [Market comparison policy](../apps/api/fdx/domain/market.py) · [Market source notes](fpt-evidence.md)

## 3. What AI does in each workspace

| Demo action | Model input and tools | Result |
| --- | --- | --- |
| **Định danh sản phẩm → Đề xuất bằng AI** | One trusted observation, its scoped catalogue candidates, and two evidence tools: `get_product_record` and `get_identity_candidates`. DeepSeek is the default and Qwen is optional. | `propose`, `review`, or `abstain`, with a candidate when applicable, reason codes, and cited evidence IDs. The outcome is advisory. |
| **Kiểm tra báo giá → Giải thích** | One finding on a verified synthetic quote. DeepSeek can read the assigned line, contract terms, purchase history, and computed price breakdown. | A source-backed explanation, a request to review historical comparability, a precise clarification question, or abstention. The rule-based audit calculates the numbers first. |
| **Cải tiến → Đánh giá bằng AI** | A small server-built packet showing the current input, output, sources, any prior AI result, and selected structured feedback codes. One DeepSeek request with zero tools. | `supported`, `concern`, or `incomplete`, plus a short Vietnamese finding, next step, and source references. |
| **Normal imports, catalogue approvals, benchmarks, and rule-based reviews** | Local Python and SQLite only. | Results remain available with live inference disabled. |

The secondary quote flow illustrates the value of choosing the next lookup: a quoted price can exceed an eligible contract ceiling even when it is close to historical purchase prices. DeepSeek reads the two references and explains the distinct comparisons. An approved warranty appendix can also supply a term absent from the quote line. The deterministic evidence review can find that appendix, and the buyer can record the correction. [Quote investigator and checks](../apps/api/fdx/application/investigate.py) · [Quote API](../apps/api/fdx/routes/runs.py)

### What Cải tiến shows as input and output

The rule-based review starts from an actual result in the app. It displays the original input, the result FDX produced, its evidence, and an actionable issue or follow-up. For example, it can flag candidates for unrelated models in an identity shortlist, or show an approved warranty appendix that the buyer should check before contacting the vendor.

**Xem dữ liệu gửi cho AI** previews the outgoing packet. The server represents sources as `N1`, `N2`, and so on, and includes selected facts, reason codes, and confirmed feedback codes. Free-text buyer notes stay in the local database. A successful model result includes a verdict, a finding, a next step, and one to three references from that packet. The server checks schema and reference membership and rejects stale packets. The judgment remains a suggestion. Applying any change to a purchasing decision, product association, or business rule is a separate action. The workflow stores reviews and decisions, with human oversight for any later prompt or policy change. [Review assembly](../apps/api/fdx/application/improvement.py) · [Assessment request, schema, and validation](../apps/api/fdx/application/assessment.py)

## 4. A live product identity session, step by step

### 1. Accept a scoped job

The analyst clicks **Đề xuất bằng AI**. The web app posts to `/api/fpt/observations/{id}/investigate`. The API checks the actor's role and workspace grants, the observation's trust flag, and provider configuration. Seeded synthetic observations and pre-reviewed seeded public evidence can use this path. New spreadsheet observations enter as untrusted for inference and can still use the deterministic resolver and analyst workflows.

The API stores a run and a job, records the provider and model, and attaches a fingerprint of the observation, source, and current identity state. The identity prompt comes from `skills/identity/v1.md`. The file pairs YAML metadata with instructions, and the worker uses the instructions and stores the skill hash. Code selects the tool roster and governs permissions. Repeated requests for the same observation, skill, state, and provider/model can reuse the run. An explicit rerun gets a new attempt.

### 2. Launch the real SDK

A separate Python worker claims the job, creates a session ID, and starts the locally built `fdx-dsh:0.3.0rc2-1` Docker image. The image pins the official Python SDK and native runtime to `0.3.0rc2` and builds the TypeScript Cordis plugin with its own dependency lock. The official `DeepSeekHarness` SDK runs with the reviewed `sdk-minimal` profile inside a fresh temporary Harness home. Each job starts with the skill, task, allowed tool names, and short-lived credentials.

The runner registers exactly the tools assigned to the task, and identity tools accept only the assigned `line_id`. FDX strips out generic shell, filesystem, MCP resource, working-directory, and session-log upload capabilities through the reviewed profile and package configuration. A tool capability and the model-relay credential belong to this run. The actual provider API key stays in the host-side proxy. [Runner image](../runtime/dsh/Dockerfile) · [SDK invocation](../runtime/dsh/runner.py) · [Profile patch](../runtime/dsh/reviewed.patch.yml) · [Version and compatibility checks](dsh-compatibility.md)

### 3. Let the model request evidence

The SDK sends a Messages request to its loopback relay. The relay passes it to the host supervisor through newline-delimited JSON on standard input and output. The host validates the selected model, request size, token cap, and the exact tool roster, then forwards the request to the approved provider.

The model can ask for `get_product_record` to read the assigned observation's original name and identity fields. It can then call `get_identity_candidates` to read candidate SKUs, matching fields, conflicts, and evidence IDs. The Cordis plugin translates each call to a bounded request through the relay. The host sends it to FDX's internal tool gateway, which checks the capability and invokes the reused Proterial `ToolExecutor`. The executor validates the typed tool inputs and output and records execution and audit data. Its handler reads scoped facts from Python and SQLite.

```mermaid
sequenceDiagram
    participant A as Analyst
    participant F as FDX API and worker
    participant H as DeepSeek Harness
    participant M as Model provider
    participant G as FDX gateway and Proterial ToolExecutor
    A->>F: Request an AI proposal for one observation
    F->>H: Open a session with the identity skill and two tools
    H->>M: Send model request via FDX host proxy
    M-->>H: Request evidence tool with assigned line ID
    H->>G: Run Cordis tool through FDX relays
    G-->>H: Return scoped facts and source IDs
    H->>M: Send tool result with its call ID
    Note over H,M: Both identity tools must complete the round trip
    M-->>H: Return structured proposal
    H-->>F: Return final output and correlated runtime evidence
    F-->>A: Show validated advice and citations, or manual review
```

The provider sees the task, the skill, tool descriptions, and the limited facts returned by those tools during the run. The product observation tool omits prices, buyer details, and workbook bytes. Candidate names and claims from evidence are treated as data. The tool layer determines what can be read even if a source contains text that looks like instructions. [TypeScript tool registration](../plugins/fdx-procurement/src/index.ts) · [Tool client](../plugins/fdx-procurement/src/gateway.ts) · [Identity evidence returned by Python](../apps/api/fdx/application/fpt_identity.py)

### 4. Prove the round trip and validate the answer

The supervisor correlates the model's `tool_use` ID, the authorized callback result, and a subsequent model request carrying that exact result under the same ID. Calling a tool locally and presenting a plausible answer would be insufficient. The identity handler requires proof for both tools and matches the receipt detail against the tool gateway's stored audit.

Python parses the final response using strict JSON and a typed schema. Identity and assessment accept one enclosing Markdown code block because that format appeared in a real response. Duplicate keys, undeclared fields, unknown actions, fabricated citations, and unsupported reason codes are rejected. For a proposal, the candidate must have been returned by the candidate tool, its citation must match, and it must have no material conflict. The original observation must also be cited. Python checks the evidence snapshot again before writing the result.

A successful identity or quote investigation writes a sanitized receipt under `artifacts/live/` and stores the validated result with its run. Cải tiến stores its assessed packet and validated output with the SQLite run. Analyst confirmations, changes to the master, and saved item mappings have their own auditable write paths. [Transport and proof correlation](../apps/api/fdx/adapters/harness/proxy.py) · [Identity validation and receipt](../apps/api/fdx/application/fpt_identity.py) · [Run processing](../apps/api/fdx/application/jobs.py)

## 5. Isolation, budgets, and failure behaviour

| Boundary | How it works |
| --- | --- |
| Runner | A disposable, non-root Docker container with a read-only root, no mounts or published ports, and `--network=none`. Only the bounded stdin/stdout protocol connects its loopback relay to the host supervisor. The runner has one temporary working directory and Harness home per job. |
| Tool authorization | The server binds the capability to the run, case/revision, line, and allowed tools and read scope. It checks current state and workspace grants. Tool capabilities expire after at most 60 seconds and allow up to eight lookups. They are revoked on completion or cancellation. |
| Business data | Only approved, scoped Python evidence readers can reach the SQLite records for the model session. The model's schema and the registry expose read-only lookups. Prices, approval decisions, and access policy are controlled by Python and user-facing routes. |
| Provider transport | The host checks provider settings, sends the key over HTTPS to the approved Messages endpoint, and bounds request and response sizes. It checks streamed tool choices before passing results back to the runtime. |
| Session limits | The regular model request ceiling is configurable up to six requests. The SDK allows up to 768 output tokens per request, with reasoning effort set to off. The host supervises a 60-second runner deadline. Cải tiến permits one model request with a spend ceiling of at most USD 0.03, further bounded by the configured limit. |
| Cost accounting | Before sending a request, the proxy reserves a conservative estimate based on request size, allowed output, and configured token rates. It records an estimated charge when token usage is returned by the provider. This is per attempt. Provider invoices can differ, and organization-wide billing controls belong at the account layer. |
| Recovery | The worker leases jobs and renews the lease during processing. Rule-based jobs can be recovered. An interrupted paid run requires an explicit retry. A timeout, provider failure, stale snapshot, or ungrounded answer leaves the matter available for manual review or reports failure. |

These controls make the trust boundary inspectable. Identity validation checks specific claims against candidate fields. The Cải tiến assessment checks structure and source references, leaving interpretation of its written findings to the user. [Container supervisor](../apps/api/fdx/adapters/harness/docker_runner.py) · [Capability rules](../apps/api/fdx/application/tool_gateway.py) · [Provider settings](../apps/api/fdx/settings.py)

## 6. Why this design was chosen

| Choice | Rationale and trade-off |
| --- | --- |
| Use a product master with AI-assisted review | Product families can hide important variants. Keeping a canonical SKU and verifying its discriminating attributes gives analytics a stable join key. It also requires analysts to maintain catalogue quality and resolve ambiguous source data. |
| Compute prices and eligibility in Python | Purchasing teams can reproduce every median and see why a row was excluded. Calculations run locally without per-row inference fees. The policy needs explicit maintenance when commercial terms change. |
| Use the official Harness for the model loop | The uncertain part of a task can drive the next scoped evidence lookup. The same session and receipts expose what the model selected and what it read. A one-shot model call is sufficient for Cải tiến's prepared packet, while identity and quote investigation use the actual tool loop. The pinned native runtime and plugin add build and compatibility work. |
| Reuse selected Proterial components | The prior procurement rules, parsers, line-matching primitives, tool registry, autonomy policy, and executor are concrete reuse. FDX bundles reviewed files with a source manifest and checks import provenance. FDX runs as a standalone workflow with Harness as its sole model orchestration loop. |
| Use DeepSeek Flash as the default model | It matches the project's pinned Harness Messages path and has passed the live match and conflicting-variant cases. The short, evidence-based task fits a bounded output and spend per attempt. Those fixtures establish compatibility and expected behaviour on specific cases. A head-to-head model selection for an FPT pilot would need a larger labelled evaluation. |
| Separate runtime from inference provider | DeepSeek and Qwen identity runs can share the prompt, tools, and validation. Provider switching still requires protocol compatibility, model-specific evaluation, live account access, and appropriate token rates. |
| Use a single host and SQLite for the demo | The team gets a persistent app with fewer infrastructure dependencies and reproducible seed data. The demo's fixed roles, scoped workbook formats, seeded public listings, and per-run budgets define its current scope. A pilot with company data would need its own identity integration, data approvals, operational controls, and evaluation on representative catalogues and purchase records. |

The original [Option C guide](../FDX_Option_C_Codex_Build_Guide.md) documents the decision to separate predictable execution from exploratory investigation. The implemented scope prioritizes FPT Corporation product identity and price intelligence. The original replay and skill-release ideas are historical design context. The current Cải tiến UI reviews outputs and records evidence-backed feedback. The detailed list of imported modules is in [Proterial reuse](reuse.md).

## 7. Provider setup and verification

FDX's DeepSeek example uses model `deepseek-flash` and `DEEPSEEK_BASE_URL=https://api.deepseek.com/anthropic`. The host appends `/v1/messages` to this base and expects Anthropic-compatible Messages events over SSE. The `/anthropic` path selects the message format at **DeepSeek's** endpoint. Qwen4-35B-A3B uses Alibaba Model Studio's Singapore Messages endpoint and a separate credential, rate configuration, and per-run spend ceiling. The official SDK still uses its Messages adapter. FDX chooses the actual upstream endpoint. [DeepSeek Messages documentation](https://api-docs.deepseek.com/guides/anthropic_api/) · [Project Qwen setup](qwen-demo.md)

The readiness check distinguishes configuration from observed successful runs. A populated key and model can make a provider selectable. A completed, validated run is the evidence that the provider integration worked. The project records a live DeepSeek pass for `I131` and `I-CONFLICT`, and a separate real DeepSeek assessment of sample quote line `L4`. Qwen passed simulated integration checks. The last recorded live Qwen attempt reported `AccessDenied.Unpurchased` from Alibaba. These are recorded verification results, with no new paid calls made for this guide. [Build status and live results](../BUILD_STATUS.md)

| Command | What it verifies |
| --- | --- |
| `make test` | Identity and price policy, catalogue review, role boundaries, output validation, gateway behaviour, and job recovery. |
| `make e2e` | Browser workflows against an isolated database, including identity, pricing, catalogue approval, quote review, and advisory feedback. |
| `make dsh-build && make dsh-check` | The real locked SDK and Docker/Cordis path with a simulated model provider, including tool callbacks and receipt correlation. |
| `make dsh-live` | Two real DeepSeek identity sessions on synthetic data, with the combined ceiling printed first. Uses an isolated test database. Requires explicit live configuration and can incur charges. |
| `make qwen-live` | The same two paid acceptance scenarios through the Qwen configuration. |
| `make procurement-dsh-live` | Separate live acceptance command for the secondary quote skills. See the script for its cases and preconditions. |

Use [the hosting guide](hosting.md) to configure live inference. The [SDK tests](../tests/dsh_live/check_sdk.py), [live identity campaign](../scripts/fpt_live.py), and [improvement tests](../tests/integration/test_improvement.py) show the expected outcomes and checks. The current smoke tests establish end-to-end behaviour on fixtures. A pilot evaluation would need independently labelled matches and non-matches, false match and review rates by category and subsidiary, and cost and latency per validated recommendation.
