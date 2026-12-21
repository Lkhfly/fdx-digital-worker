PYTHON := .venv/bin/python
UV := uv
export PYTHONPATH := $(CURDIR)/apps/api:$(CURDIR)
export PYTHONDONTWRITEBYTECODE := 1
export UV_CACHE_DIR := $(CURDIR)/.cache/uv
export PLAYWRIGHT_BROWSERS_PATH := $(CURDIR)/.cache/playwright
export NEXT_TELEMETRY_DISABLED := 1

.PHONY: doctor setup probe-dat fixtures seed dsh-build dsh-check dev serve test e2e dsh-live qwen-live demo-check stop lint build reset api-types procurement-dsh-live

doctor:
	@if test -x "$(PYTHON)"; then "$(PYTHON)" scripts/doctor.py; else python3.12 scripts/doctor.py; fi

.venv/bin/python:
	python3.12 -m venv .venv

setup: .venv/bin/python
	$(UV) pip sync --python "$(PYTHON)" --require-hashes requirements.lock
	"$(PYTHON)" scripts/configure_dat.py
	pnpm --dir apps/web install --frozen-lockfile
	"$(PYTHON)" -m alembic upgrade head
	$(MAKE) api-types

api-types:
	"$(PYTHON)" scripts/export_openapi.py
	pnpm --dir apps/web api:types

probe-dat:
	"$(PYTHON)" scripts/probe_dat.py
	"$(PYTHON)" -m pytest -q tests/integration/test_gateway.py

fixtures:
	"$(PYTHON)" -m fixtures.generate
	"$(PYTHON)" -m fixtures.fpt

seed:
	"$(PYTHON)" -m fdx.application.seed

dsh-build:
	"$(PYTHON)" scripts/build_dsh.py

dsh-check:
	"$(PYTHON)" -m pytest -q --tb=short tests/dsh_live/check_sdk.py

dev:
	"$(PYTHON)" "$(CURDIR)/scripts/dev.py"

serve:
	"$(PYTHON)" "$(CURDIR)/scripts/dev.py" --production

test:
	"$(PYTHON)" -m pytest -q

e2e:
	pnpm --dir apps/web e2e

dsh-live:
	"$(PYTHON)" scripts/fpt_live.py

qwen-live:
	"$(PYTHON)" scripts/fpt_live.py --provider qwen

procurement-dsh-live:
	"$(PYTHON)" scripts/dsh_live.py

demo-check:
	"$(PYTHON)" scripts/demo_check.py

stop:
	"$(PYTHON)" "$(CURDIR)/scripts/dev.py" --stop

lint:
	.venv/bin/ruff check apps/api scripts fixtures tests migrations runtime/dsh
	pnpm --dir apps/web lint
	pnpm --dir apps/web typecheck

build:
	pnpm --dir apps/web build

reset:
	"$(PYTHON)" scripts/reset_demo.py "$(CONFIRM)"
