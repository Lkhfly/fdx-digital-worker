# FDX Digital Worker for FPT Corporation

A Vietnamese purchasing intelligence demo. It starts by matching product names from FPT business units to evidence-backed catalogue identities. It then compares historical internal prices across regions and quarters and checks them against traceable public listings. The internal FPT orders are synthetic.

## Open the demo

From this directory on macOS, with Python 3.12, uv, Node 24.18.0 and pnpm 11.16.0 available:

```sh
make doctor
make setup
make fixtures
make seed
make dev
```

Open FDX Digital Worker at `http://127.0.0.1:3210` and choose **Trợ giúp** in the top bar for the Vietnamese walkthrough. The default comparison uses Logitech M185 grey, manufacturer part **910-002255**. The 116 synthetic purchase rows also cover keyboards, headsets and monitors, with orders up to 245 units. Analysts can view group evidence and import XLSX or CSV observations. Use Ctrl+C or `make stop` to stop the project. [Open FDX](http://127.0.0.1:3210), [Open Help](http://127.0.0.1:3210/help), [API health](http://127.0.0.1:8210/health)

The `fdx-digital-worker` directory is the deployment unit. It includes the reviewed Proterial files at `vendor/proterial`. Setup registers those paths in the FDX environment and startup verifies their hashes against the pinned source manifest. To run the compiled app, use `make build` followed by `make serve`. Loopback ports have `FDX_WEB_PORT`, `FDX_API_PORT` and `FDX_INTERNAL_PORT` overrides. [Source reuse and license](docs/reuse.md)

## Verify the build

| Command | What it checks |
| --- | --- |
| `make probe-dat` | Original Proterial rules, source origin and scoped ToolExecutor persistence |
| `make test` | FPT identity and prices, permission boundaries, secondary workflows and restart recovery |
| `make lint && make build` | Python lint, frontend lint, TypeScript and the production frontend |
| `make e2e` | Browser walkthrough against an isolated SQLite database |
| `make dsh-build && make dsh-check` | Official SDK, isolated Cordis plugin and a simulated provider |
| `make demo-check` | Readiness and prerequisites for a live test |

Install Playwright's Chromium once for browser tests.

```sh
PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/playwright" pnpm --dir apps/web exec playwright install chromium
make e2e
```

`make seed` is idempotent. To recreate the default synthetic database, stop the app and use `make reset CONFIRM=RESET_SYNTHETIC`. This removes the demo database's uploaded observations, cases and decisions.

## Share the demo

Use a private HTTPS preview from your laptop or an access-controlled HTTPS reverse proxy on a single persistent host. The page, dataset and rule-based tools work independently of the paid DeepSeek connection. [Hosting and live inference instructions](docs/hosting.md)

## Enable live identity recommendations

1. Start Docker Desktop and run `make dsh-build && make dsh-check`.
2. Copy `.env.example` to a new local `.env`. Set `FDX_DSH_ENABLED=1`, `FDX_DSH_LIVE_OPT_IN=1`, `FDX_SYNTHETIC=1` and the approved provider details. Use an HTTPS DeepSeek Messages endpoint in `DEEPSEEK_BASE_URL`, its exact hostname in `FDX_APPROVED_PROVIDER_HOST`, the model ID in `FDX_MODEL` and the credential in `DEEPSEEK_API_KEY`.
3. Set `FDX_DSH_MAX_SPEND_USD` per session and the two conservative USD-per-million-token rates. Use a positive `FDX_DSH_MAX_REQUESTS` of at most six. The FPT acceptance campaign runs two synthetic sessions.
4. Run `make dsh-live`. Restart FDX to load the settings and open a seeded observation. Use **Đề xuất bằng AI**. Analyst confirmation is a separate action with its own evidence and audit record.

The [FPT leadership walkthrough](docs/demo.vi.md), [identity and market evidence](docs/fpt-evidence.md), [acceptance results](docs/acceptance.md), [architecture](docs/architecture.md), [Proterial reuse](docs/reuse.md) and [DSH compatibility](docs/dsh-compatibility.md) describe the implementation.

The [AI engineering and DeepSeek Harness guide](docs/ai-architecture.md) explains the architecture, traces a real model session, and records why each part was chosen.

The procurement workspace provides contract audits, RFQ and request review. **Cải tiến** checks the evidence and follow-up options for actual quote and product-identity results. [Procurement](http://127.0.0.1:3210/procurement), [Improvement review](http://127.0.0.1:3210/procurement#cai-tien)
