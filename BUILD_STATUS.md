# Build status

## Phase 0 — Proterial source check

Completed. Read guide v2.0 in full. The read-only sibling is `../dw-proterial`, at `f896a493a102bcabae823e4a915c086b86470ac8` with a clean initial Git status. The guide snapshot exists in local Git history. The inspected pricing and executor modules are identical to that snapshot, with an additive change in the pricing context's errors module. Python 3.12.15, Node 24.18.0 and pnpm 11.16.0 are available. The Docker client is present but sandbox access to the daemon socket was denied. See [reuse notes](docs/reuse.md).

## Phase 1 — Runtime spike

The isolated runner and SDK protocol checks passed. The live session requires an approved model proxy and budget. Default tests use synthetic internal data and spend nothing.

Phase 0 passed. The local probe exercised Dat's exact source files for prior prices, the bid table and tie, product matching and number formats. It recorded +0.5% for L1 versus the previous order and Supplier B as the cheapest comparable bid. Receipt `artifacts/phase-0.txt`. Dependencies are installed in the project venv under a hashed lock. Docker daemon responded as Linux ARM64 after the authorized version check. Phase 1 in progress.

## Phase 1 checkpoint

Passed SDK installation, frozen image, plugin compilation and effective configuration. Real SDK + Cordis + Dat ToolExecutor + SQLite worked with the test-only provider. It returned server-generated evidence IDs and rejected disabled tools and a missing callback. Four isolated checks and four deterministic integration tests passed. **Live provider blocked** pending approved local settings. See [compatibility notes](docs/dsh-compatibility.md). Phase 2 in progress.

## Phase 2 — synthetic data and storage

Passed six deterministic tests through this phase. Generated reproducible XLSX and CSV samples, including both warranty revisions, bids, peer orders, request clusters and invalid examples. Alembic created the isolated database with WAL and foreign keys. Repeated seeding kept the same records and the second workspace’s lower ceiling remained isolated. Phase 3 in progress.

## Phase 3 — pricing and file intake

Ten deterministic tests passed. Dat’s probe passed again. Verified all four pricing outcomes, both warranty variants, fee/currency review, exact threshold behavior, invalid numbers, duplicate uploads, scope isolation, idempotent rules jobs and XLSX cell evidence. Phase 4 in progress.

## Phase 4 — buyer workflows

Fourteen deterministic tests passed. The 49-unit simulation selects the prior order and 50 restores the contract flag. Both revisions keep L1–L3 intact. Dat's comparison ranks B at ₫995 million, excludes the shorter warranty and shows the revised tie. Regional analysis returns ₫800,000 per unit and +3.96% for authorized analysts. The two open requests create a review candidate without changing case totals. Phase 5 in progress.

## Phase 5 — API and Vietnamese demonstration

Seventeen deterministic tests passed, including sessions, origin and CSRF checks, workspace isolation, event reconnect, export, invalid model output and cancellation. TypeScript and frontend lint passed. Chromium completed the full buyer walkthrough at 1440×900 and 1280×720 using an isolated test database. The printed and exported results show the rule-based evidence. Live DSH remains blocked on provider approval and credentials. Phase 6 in progress.

## Phase 6 — improvement and approval

Twenty-one deterministic tests passed, including the 12 held-out cases, version comparison, independent review and rollback. Chromium opened the three seeded corrections, created a manual draft and ran the offline evidence validator. It reported 12/12 validated fixtures and 0/24 model sessions. The experiment is inconclusive until a live replay runs. The approval test used isolated test measurements to exercise release and rollback. Phase 7 in progress.

## Scope correction — FPT Corporation

The customer is FPT Corporation. Proterial remains the read-only technical foundation. The primary demo now starts with product identity across naming conventions, business units and regions, then compares historical group purchasing and traceable market prices. Contract auditing, RFQ comparison, request clustering and the procurement improvement experiment remain implemented in the secondary procurement workspace. They are outside the primary leadership walkthrough.

The frozen setup, original Dat probe, 22 deterministic procurement checks and seven isolated SDK checks passed before the scope correction. Approved live inference remains pending local provider settings. Release verification now includes the FPT identity and benchmark workflows.

### FPT implementation checkpoint

The default application now opens on FPT product identity with separate internal and market price screens. Added source-specific product observations, verified versus ambiguous states, versioned analyst confirmation, group aggregation by unit/region/quarter, and retail listing evidence for the exact grey Logitech M185 variant. The synthetic Quarter IV median is ₫290,000 and the included BCA listing is ₫255,000, a directional ₫35,000 difference. Promotional pricing and ambiguous variant observations stay visible as exclusions.

Twenty-seven deterministic tests and frontend lint/type checks passed. The standalone SDK image was rebuilt with the dedicated identity read tools. Browser, production startup and isolated identity evidence are being reverified for the corrected scope.

### Corrected scope verification

- PASS · FPT identity and group/market workflow. The complete deterministic suite passed 27 tests. The browser suite passed all three checks, including the FPT identity review, historical periods, traceable listing and offline handling.
- PASS · Eight SDK checks. The FPT two-tool roster reached the real Proterial executor and produced source-grounded output with the simulated provider. Procurement test coverage remains available.
- PASS · Production build and startup. The supported webpack build resolved the local compiler port restriction. Browser smoke checks confirmed the persistent source ID and price results after restart.
- BLOCKED · Approved-provider DSH output. `make dsh-live` refused to start a paid run with the local provider settings missing. The secondary skill experiment remains inconclusive.
- The FPT app is available at `http://127.0.0.1:3210`. See [acceptance](docs/acceptance.md), [FPT evidence](docs/fpt-evidence.md) and the [Vietnamese walkthrough](docs/demo.vi.md).

### Expanded leadership demo

- PASS · Generated 116 synthetic internal purchase rows across four product categories, six catalogue identities, three regions and two quarters. Order quantities reach 245 units. Kept the original Logitech M185 evidence and three public listings. The revised price policy separates purchases by order size, uses catalogue-specific warranty and shows quantities and line totals alongside unit prices.
- PASS · Added `/help` and the **Trợ giúp** icon in both workspaces. The Vietnamese guide covers FPT and secondary procurement features, with working quantity and evidence examples.
- PASS · Added an explicit HTTPS origin for access-controlled hosting, including a Secure session cookie and exact-origin and CSRF checks. The preview instructions cover sharing from a laptop and a persistent host. Remote deployment remains unprovisioned. [Hosting guide](docs/hosting.md)
- PASS · 29 deterministic tests, four Chromium tests, eight isolated SDK tests with the simulated provider, lint, TypeScript, OpenAPI generation and production build. Reopened the upgraded local database with the same BCA citation and mouse medians. A production Chromium check opened Help, checked the ₫198,000 keyboard median and ₫10,528,000 order, and downloaded the XLSX.
- The updated production demo is running at `http://127.0.0.1:3210`. Real DeepSeek inference still requires approved provider settings and budget. [Acceptance results](docs/acceptance.md)

### Live provider troubleshooting

- FDX reached the configured DeepSeek Messages endpoint on the first synthetic case and received HTTP 402. DeepSeek's read-only account endpoint confirmed that the configured account balance is unavailable for inference. Completing the two-case campaign requires an available balance for that account.
- `make dsh-live` now shows the case and safe failure code, including an explanation for HTTP 402. Provider response bodies and credentials stay out of the diagnostic report. [DeepSeek error codes](https://api-docs.deepseek.com/quick_start/error_codes/)
- After API credit became available, DeepSeek returned a JSON object inside a Markdown code block. Identity validation now accepts one optional enclosing code block while retaining strict schema and evidence checks. The skill also specifies which reason code to use when a part number matches but an attribute conflicts.
- PASS · The real DeepSeek Flash campaign verified `I131` as a match and kept `I-CONFLICT` in review, with both tool receipts validated. The 29 deterministic tests passed. The local demo was restarted with live DeepSeek configured. [Acceptance receipt](artifacts/live/fpt-acceptance.json)

### Single-directory distribution

- PASS · The EC2 demo is online. Both paid identity cases passed on EC2. After fixing the web readiness route, both services started and were enabled at boot. The HTTPS link returned 401 before authentication, and an authenticated check verified Help, analyst sign-in, and the benchmark API.

- PASS · FDX now bundles 40 reviewed Proterial files and the upstream license is among them. Setup registers five package paths inside `fdx-digital-worker`. Startup validates source hashes and import paths without a Git checkout. The sibling repository remains clean at the original commit.
- PASS · A fresh copy with no sibling checkout, existing environment or credentials passed setup, 29 deterministic tests, four Chromium tests, eight Docker Harness tests with the simulated provider, and a production build. `make serve` opened Help, started an analyst session and loaded the K120 benchmark from the fresh database. The web dependency store is fixed inside FDX so the production command also starts without an interactive terminal.
- The existing demo was restarted from the bundled setup. Its local data and live DeepSeek configuration remain available. The prior paid acceptance receipt still passes readiness checks. Cloud provisioning remains separate. [Single-folder deployment](docs/hosting.md)
- Added a copy-paste AWS EC2 runbook for the consolidated project, including the VM setup, live DeepSeek check and two services that start on reboot. Shell syntax and the service and authentication examples were checked locally. AWS provisioning and cloud validation are pending. [AWS runbook](docs/deploy-aws.md)
- Added a guided AWS installer to run those steps from one Mac command after the VM exists. It uploads only FDX source, gathers secrets on the VM, and verifies that the HTTPS endpoint requires a password before enabling it at boot. Shell syntax and mocked upload, credential reuse and access checks passed. The installer has yet to run against a provisioned EC2 instance.
- Adapted the installer to support an existing Amazon Linux 2023 x86-64 EC2 instance via `ec2-user`, with architecture-specific Node verification and the AWS Docker package. The instance was reachable by SSH. It has approximately 1 GiB RAM and an 8 GiB root disk, so the installer adds swap if needed. Hosted startup and live inference remain to be verified on that instance.
- Fixed the Amazon Linux Docker startup failure caused by `/opt/runner.py` inheriting private permissions from the installer's umask. The rebuilt EC2 image passed non-root runner file access and all eight simulated-provider SDK tests. The local application suite passed 29 tests. DeepSeek returned HTTP 401 for the key configured on EC2, while the Mac's key passed the read-only balance check. The EC2 installer can resume from the existing builds once the server key is updated.

## Qwen Flash alongside DeepSeek

- Added a provider selector to the Vietnamese product identity flow. DeepSeek is the default. The selected provider is part of the run identity and the evidence receipt. Both providers use the same Harness, tool gateway, and review rules.
- Passed 31 deterministic tests, lint, type checking, a production build, and four Chromium tests. Tests cover provider selection, per-provider deduplication, and the Qwen Messages endpoint using a simulated response.
- Passed all nine isolated Harness SDK tests on EC2 with simulated providers, including the two providers' product identity tool calls and evidence receipts.
- Deployed on the existing EC2 demo. Verified HTTPS authentication, Vietnamese Help, analyst sign-in, the provider list, and the K120 benchmark. DeepSeek is available. Qwen is shown as unconfigured, and the app rejects Qwen requests before dispatch while it has no key.
- Live Qwen validation requires the Singapore Model Studio key. [Sign-up and activation](docs/qwen-demo.md)

## Qwen4 open-weight model

- Selected `qwen4-35b-a3b` for the Qwen option in product identity through Model Studio Singapore. Updated the model and token prices in the sample configuration and setup guide. The published free quota is controlled through Model Studio.
- Passed 31 application tests, lint, type checking, four browser tests against the production build, and nine isolated Harness tests. The Harness test exercises the Qwen4 model ID and identity evidence using a simulated provider.
- Updated local and hosted settings. Verified the EC2 capability response and password-protected HTTPS link after restarting FDX. DeepSeek is available. Live Qwen4 awaits the Singapore Model Studio key.
- Retried Qwen4 after the key was added. Alibaba returned `AccessDenied.Unpurchased` on the Harness request and on minimal synthetic requests sent through both Messages and Chat Completions. Live validation is blocked on Singapore Model Studio account activation or eligibility. The test failure prevented a demo restart.

## Product selection in procurement analytics

- Added a product selector to **Phân tích tập đoàn → Giá theo vùng**. The existing Laptop A sample retains its net-price benchmark. Choosing an FPT catalogue product reuses the internal purchase benchmark with periods, order-size bands, and source documents.
- Passed 31 application tests, lint, type checking, the production build, and four browser tests. The procurement browser test switches products, opens a source order, and checks the recalculated medians after changing the order size and quarter.
- Deployed the selector and updated Vietnamese Help to the EC2 demo. Verified the authenticated HTTPS page, the Laptop A and K120 benchmarks, and source document access.

## Workspace navigation and improvement walkthrough

- Added a shared workspace switch to both dashboards. The current demo role carries between pages, with an explicit buyer shortcut on the quote and improvement screens.
- Added a warranty example and next steps to **Cải tiến**, and clarified the distinction between checking prepared answers and running DeepSeek against both instruction versions.
- Passed 31 application tests, lint, type checking, a production build, and four browser tests. The buyer workflow checks the offline result and switches workspaces and roles at a 390-pixel viewport.
- Deployed to EC2 and verified both navigation links, the Vietnamese Help page, and the buyer improvement data through HTTPS.

## Evidence discovery and feedback walkthrough

- Added a separate synthetic quote for finding approved warranty evidence, checking a genuinely missing warranty, rejecting a mismatched reference, and explaining a contract ceiling.
- Connected evidence lookup and buyer-confirmed feedback to **Cải tiến**, with links back to the original quote line and the approved appendix.
- Passed 31 application tests, lint, type checking, a production build, and five browser tests. The new browser test checks all four source outcomes and follows an L4 correction into the draft and offline replay, then opens the original quote line.
- Deployed to EC2 and verified the authenticated procurement and Help pages, sample download, new evidence endpoint, and improvement API over HTTPS.

## Cải tiến · Review actual outputs

- Replaced the sample-feedback and prompt-replay workflow with evidence reviews for real application outputs from demo quotes and FPT product identity. Each review shows the source data, the output, a rule-based diagnosis, an actionable next step, and any applicable buyer decision or analyst confirmation.
- Added an opt-in DeepSeek assessment for approved demo inputs. It shows the outgoing data and returns an advisory judgment, suggested action, and validated source references. Historic decisions and stored skill records are preserved.
- Passed 31 application tests, five browser tests, lint, type checking, and production build. Checked quote arithmetic and warranty evidence, catalogue shortlist noise even after analyst confirmation, cross-workspace access, missing evidence, feedback scoping, stale inputs, and grounded AI output using a simulated provider.
- Deployed to EC2 and verified the new review list, source-linked I-ALIAS assessment, and exact model-input preview over HTTPS. The old prompt controls return 404.
- Ran one real DeepSeek review of the L4 warranty result in an isolated synthetic database. The worker accepted the structured result and its source references. Reported model cost was USD 0.0003765.

## FPT product master

- Added a canonical catalogue view, analyst-reviewed Excel/CSV additions, and evidence-linked subsidiary item mappings reused by purchase identity and benchmarks. Added two synthetic workbooks to demonstrate adding a product and reusing a local code.
- Branded both workspaces as Price Intelligence Digital Worker for FPT Corporation and credited FPT Digital below the name. Added the FPT logo to the navigation and browser tab.
- Passed 33 Python tests, six Chromium tests, lint, type checking, and the production build. The browser tests approved the sample hub, linked its first PO, and checked that the second PO reused the approved subsidiary item code.
- Deployed to EC2. Verified the password prompt, both branded workspaces, the logo, the six existing catalogue entries, historical purchase links, both Excel downloads, and Cải tiến over HTTPS.

## AI architecture guide

- Documented identity resolution, product master maintenance, price comparisons, the three AI workflows, the isolated Harness and Proterial tool path, provider verification, and design trade-offs. [AI architecture guide](docs/ai-architecture.md)
- Checked the guide's relative links and reran the 33 Python tests. The guide references the recorded live-provider tests.
