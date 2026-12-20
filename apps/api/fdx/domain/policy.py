from datetime import date
import hashlib
import json

from fdx.settings import ROOT

POLICY_PATH = ROOT / "policies" / "demo-v1.json"
POLICY = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
AS_OF = date.fromisoformat(POLICY["as_of"])
POLICY_HASH = hashlib.sha256(POLICY_PATH.read_bytes()).hexdigest()
