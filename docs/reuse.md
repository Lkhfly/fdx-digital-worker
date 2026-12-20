# Proterial reuse

FDX bundles selected files from Proterial commit `f896a493a102bcabae823e4a915c086b86470ac8` in `vendor/proterial`. The original sibling was the read-only source for comparing against the guide snapshot `4ad8dc41f59b871a5cd568e80599ea09824d471f`. The inspected CCDC domain adds error classes and the pricing, notation and executor entry points are unchanged. [Source manifest](proterial-source.json), [Bundled license](../vendor/proterial/LICENSE)

## Direct imports

- CCDC `PurchaseRecord`, `window_start` and `compare` provide historical comparison and its original rounding and verdict.
- CCDC `norm`, `code` and `match_lines` generate candidates. The FDX adapter rejects a positional match without an independently verified SKU and unique identity.
- Platform `read_number`, `is_ambiguous_number` and `notation_of` parse explicit and document-level number conventions.
- CCDC `RequestLine`, `QuoteLine`, `Quotation`, `current`, `ComparisonRules` and `build_table` produce the comparison view after FDX filters commercial terms and confirms full coverage.
- Runtime `RunContext`, `RegisteredTool`, `ToolDefinition`, `ToolRegistry`, `ToolExecutor` and `AutonomyApprovalPolicy` are integrated with FDX's local persistence.

## Adapted design

- Sales skill drafting and replay inspired versioned drafts, frozen held-out cases, measurable comparisons and a separate release decision.
- The original API composition root and worker inspired constructor wiring and lease recovery. They are not imported or started.

## New implementation

- CCDC `read_quote` verifies model-extracted spans against free-form text. Here the inputs are structured rows with exact cell addresses. FDX keeps the text and workbook coordinates captured during bounded intake.
- Sales `open_for_viewing` opens paired value/formula workbooks for document viewing; its RFQ reader expects marked form sections. FDX has a flat, strictly bounded and formula-free template, so it uses a narrow openpyxl adapter.
- Pricing policy, contract eligibility, permissions, storage, Vietnamese screens, evidence, approvals and DSH boundaries are local to FDX.

The source manifest records the exact digests of the bundled files and retains the hashes of the material reviewed for design reference. FDX startup verifies the bundle and checks imported module paths. Setup and deployment use the bundle shipped inside FDX. The upstream proprietary license accompanies the bundle and applies when distributing it.

To restore the bundled files from a local authorized checkout, run `PYTHONPATH="$PWD/apps/api:$PWD" .venv/bin/python scripts/manifest_dat.py --source ../dw-proterial` from FDX. This reads the recorded commit from Git, verifies each file's digest and restores the same bytes. Changes to the selected source require review and the compatibility suite before updating the pinned manifest.

The FPT workspace also calls Dat `match_lines` to retrieve catalogue hints under each observation's naming conventions. Positional candidates receive no verification credit. FPT checks manufacturer part numbers and material configuration independently, and stores the confirmed association. Group and market medians and the source-eligibility policy are implemented in FDX.
