import json

from fdx.application.investigate import Investigation
from fdx.main import app
from fdx.ports.tools import ToolInput, ToolResult
from fdx.settings import ROOT


def write(name, body):
    (ROOT / "contracts" / name).write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


write("openapi.json", app.openapi())
write("investigation.schema.json", Investigation.model_json_schema())
write("tool-input.schema.json", ToolInput.model_json_schema())
write("tool-result.schema.json", ToolResult.model_json_schema())
