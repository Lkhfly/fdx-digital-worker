"""One SDK process per job, with strictly local HTTP-to-stdio relays."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from uuid import UUID

from deepseek_harness import DeepSeekHarness

MAX_MESSAGE = 512 * 1024
WRITE = Lock()
TOOLS = {"get_line", "get_contract_terms", "get_purchase_history", "get_price_breakdown",
         "get_product_record", "get_identity_candidates"}


def receive():
    return json.loads(sys.stdin.buffer.readline(MAX_MESSAGE + 1))


def send(payload):
    print(json.dumps(payload, ensure_ascii=True, separators=(",", ":")), flush=True)


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        tool = self.path.removeprefix("/internal/v1/tools/")
        if self.path == "/v1/messages":
            route = "model"
            credential = self.headers.get("x-api-key", "")
        elif tool in TOOLS and self.path == f"/internal/v1/tools/{tool}":
            route = tool
            credential = self.headers.get("authorization", "").removeprefix("Bearer ")
        else:
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("content-length", "0"))
            if not 0 < length <= 96 * 1024:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(length))
            with WRITE:
                send({"kind": route, "credential": credential, "body": payload,
                      "session": self.headers.get("x-deepseek-harness-session-id")})
                response = receive()
            body = base64.b64decode(response["body_b64"], validate=True)
            content_type = "text/event-stream" if route == "model" and response["status"] == 200 else "application/json"
            self.send_response(response["status"])
            self.send_header("content-type", content_type)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (OSError, ValueError, KeyError, TypeError):
            self.send_error(502)


def work(request):
    logging.disable(logging.CRITICAL)
    session = str(UUID(request["session"]))
    tools = request["tools"]
    if len(set(tools)) != len(tools) or not set(tools) <= TOOLS:
        raise ValueError("Invalid tool set")
    relay = ThreadingHTTPServer(("127.0.0.1", 8611), Relay)
    Thread(target=relay.serve_forever, daemon=True).start()
    with TemporaryDirectory(prefix="fdx-") as temp:
        private = Path(temp)
        home = private / "home"
        shutil.copytree("/opt/fdx-home-template", home, symlinks=True)
        work_dir = private / "work"
        work_dir.mkdir(mode=0o700)
        env = {
            "HOME": str(private), "DSH_HOME": str(home),
            "DSH_SYSTEM_PROMPT": request["system"],
            "FDX_ALLOWED_TOOLS": ",".join(tools),
            "FDX_LOOKUP_TOKEN": request["lookup_token"],
        }
        with DeepSeekHarness(
            profile="sdk-minimal", provider="deepseek-official", model=request["model"],
            cwd=str(work_dir), dsh_home=str(home), env=env, base_url="http://127.0.0.1:8611/v1",
            api_key=request["proxy_token"], max_tokens=768, reasoning_effort="off",
            initialize_timeout_seconds=12, request_timeout_seconds=45,
        ) as harness:
            result = harness.run(request["task"], session_id=session, time_zone="Asia/Ho_Chi_Minh")
        if len(result.final_response) > 4096:
            raise ValueError("Oversize finding")
        return {
            "kind": "finish", "session": result.session_id, "finish_reason": result.finish_reason,
            "event_count": len(result.events), "final": result.final_response,
        }


if __name__ == "__main__":
    try:
        send(work(receive()))
    except Exception as exc:
        send({"kind": "error", "code": type(exc).__name__})
        sys.exit(1)
