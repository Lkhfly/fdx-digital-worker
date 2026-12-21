# Architecture

```mermaid
flowchart LR
  UI[Next.js · same origin] --> API[FastAPI · loopback]
  API --> DB[(SQLite · WAL)]
  JOB[Worker · durable jobs] --> DB
  JOB --> RULE[FDX policy + Dat pricing and RFQ]
  JOB --> SUP[FDX session supervisor]
  SUP <-->|stdio| SDK[Isolated SDK + Cordis]
  SUP --> PROXY[Approved Messages endpoint]
  SUP --> GW[Internal loopback gateway]
  GW --> DAT[Dat ToolExecutor]
  DAT --> DB
```

The composition root verifies Proterial imports by absolute package source and SHA-256, then wires one store, the Dat rules adapter, the tool gateway and the runner launcher. The API never imports the sibling application startup. The worker atomically claims jobs under short SQLite write transactions and renews a lease during long jobs. An expired rules lease is recoverable. A paid attempt interrupted mid-run must be started again explicitly, with a fresh session and credential. Progress events have monotonic IDs and can be replayed after reconnect.

Quote bytes live in the private database by workspace and content digest. Each revision records its parent, policy hash and scoped reference snapshot. Evidence IDs point to sanitized workbook excerpts, rows and columns. A new revision revokes the preceding live lookup capabilities. Historic findings remain readable, with current versions required for new decisions. Role and workspace come from a short-lived HttpOnly demo session. The Next proxy forwards only declared public routes. State changes require the configured loopback Origin and a CSRF token.

The deterministic policy uses exact Decimal comparisons after eligibility and VAT normalization. Dat's rounded history verdict is retained for context. The ceiling gap and historical negotiation amount have separate totals. Bid eligibility precedes Dat's ranking and requires full basket coverage. The group benchmark and request review use separate seeded data.

An SDK job receives only the assigned line, versioned skill and its scoped credentials. The runner has no network route outside its own namespace. HTTP on its loopback reaches two bounded relays supervised over stdio. The host proxy checks the exact declared tool set and approved model per request, enforces a request and cost ceiling and permits only the configured HTTPS Messages endpoint. The internal tool gateway binds credential, actor, line, case, revision, expiry and permissions. Dat’s ToolExecutor audits every accepted execution and scope denial. The worker checks the provider selection, matching callback, next model request and citations before accepting a finding. It writes a sanitized receipt, then discards the runner home.

The improvement workspace reviews recorded quote findings and current FPT identity results against their source evidence. Rule-based checks show the inputs, output, reasons, references and an actionable next step. Existing buyer decisions and analyst confirmations supply feedback. An optional one-request DeepSeek Harness job compares a trusted synthetic result to its evidence. The interface previews the exact input packet and displays the validated source references returned by the model. Free-text feedback stays in SQLite. The assessment is advisory and uses its own scoped run record.

The local accounts, loopback access and immutable demonstration policy are intended for synthetic walkthroughs.

## FPT intelligence workspace

The primary route is `/`. It serves the group product catalogue, identity review, historical purchase comparisons and external market evidence. Both workspaces link to `/help` for the Vietnamese walkthrough. The procurement UI at `/procurement` has its own workspace view.

The FPT migration adds separate observation, source, catalogue and confirmation tables. Group analyst grants resolve accessible business scope before querying purchases. The verifier retains incompatible candidates for review and limits analytics to confirmed or verified product identities and comparable terms. The benchmark separates records by units per order and catalogue-specific warranty. Python computes medians from one VAT-inclusive unit price per qualifying order, sums purchased units separately and calculates directional price gaps. The Vietnamese screen presents known differences and questions to confirm with purchasing teams.

The FPT DSH session gets exactly `get_product_record` and `get_identity_candidates`, under a separate read scope. The two tools use the same Dat ToolExecutor, local persistence, gateway and isolated runner. The server binds the job to the original observation, acting analyst and candidate snapshot. A recommendation needs both tool receipts and matching source IDs. A separate analyst action confirms a match. The four procurement tools remain available only in the secondary flow.

Shared HTTPS demos use an access-controlled reverse proxy to the same loopback web listener. The optional `FDX_PUBLIC_ORIGIN` enables writes from the exact HTTPS page origin and issues Secure session cookies there. Origin matching and the session CSRF check still apply. [Hosting steps](hosting.md)
