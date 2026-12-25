"""A stand-in OpenAI-compatible model API for the golden-path browser test (no network, no
real AI). It lists one model and answers every chat completion with a fixed summary as JSON.

    python fake_llm.py   # prints "port <n>" once it listens on 127.0.0.1
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

SUMMARY = {
    "title": "Quarterly budget review",
    "summary": "The team reviewed the budget and agreed to cut travel costs.",
    "key_points": ["Travel costs go down 20%", "Hiring stays on plan"],
    "actions": ["Send the new travel policy by Friday"],
}
RECEIPT = "Maple Bakery\nTOTAL | 12.40"
MODELS = [{"id": "anthropic/claude-haiku-5.5", "name": "Claude Haiku 5.5"}]


RULE = "Write 'percent', never the sign."


def answer(said: str) -> dict[str, Any]:
    if "A person corrected a text that an AI step wrote" in said:  # agentline.teach
        return {"rule": RULE}
    if "Make it shorter" in said:
        return {**SUMMARY, "summary": "Travel costs are cut."}
    return SUMMARY


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:  # skip socket.getfqdn(): slow on some Macs
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, body: Any) -> None:
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path.rstrip("/").endswith("/models"):
            return self._send({"object": "list", "data": MODELS})
        self.send_error(404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self.send_error(404)
        content = body["messages"][-1]["content"]
        said = json.dumps(body["messages"])
        picture = isinstance(content, list) and any(p.get("type") == "image_url" for p in content)
        self._send(
            {
                "id": "chatcmpl-e2e",
                "object": "chat.completion",
                "created": 0,
                "model": body.get("model", "fake"),
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": RECEIPT if picture else json.dumps(answer(said)),
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            }
        )


def main() -> None:
    server = Server(("127.0.0.1", 0), Handler)
    print(f"port {server.server_address[1]}", flush=True)
    server.serve_forever(0.02)  # stopped with SIGTERM by global-setup.ts


if __name__ == "__main__":
    main()
