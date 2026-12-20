"""Verify the production FPT API before and after restarting local processes."""
import argparse
import json
from pathlib import Path

import httpx

from fdx.settings import ROOT, Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("before", "after"))
    args = parser.parse_args()
    target = ROOT / "artifacts" / "restart-receipt.json"
    dash = f"http://127.0.0.1:{Settings().web_port}"
    with httpx.Client(base_url=dash, timeout=10, trust_env=False) as client:
        assert client.get("/").status_code == 200
        health = client.get("/api/capabilities").json()
        assert health["db_ready"] and health["synthetic"] and health["dat_commit"]
        response = client.post("/api/session", json={"identity": "analyst"},
                               headers={"Origin": dash, "x-fdx-intent": "open-demo-session"})
        response.raise_for_status()
        result = client.get("/api/fpt/benchmarks").json()
        assert result["internal_median_vnd"] == "290000" and result["market_median_vnd"] == "255000"
        data = dict(
            dat_commit=health["dat_commit"], internal_median=result["internal_median_vnd"],
            market_median=result["market_median_vnd"], market_source_id=result["market"][0]["source_id"],
            internal_count=result["internal_count"],
        )
    checks = {} if args.stage == "before" else json.loads(Path(target).read_text(encoding="utf-8"))
    if args.stage == "after":
        assert checks["before"] == data
    checks[args.stage] = data
    target.write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    print(f"PASS production FPT web and persistent evidence ({args.stage} restart)")


if __name__ == "__main__":
    main()
