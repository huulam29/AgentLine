"""A stand-in OpenAI-compatible model API for the demo studio: no network, no real AI.

It answers with a canned, believable result picked by the words in the prompt, or by the JSON
example in the prompt when no canned answer fits. A little random delay makes runs visible.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from demo.studio.examples import answer_for

MODELS = [
    {"id": "demo/swift", "name": "Demo Swift"},
    {"id": "demo/careful", "name": "Demo Careful"},
]

SUMMARIES = [
    {
        "title": "Q4 travel budget",
        "summary": "Travel spending is 18% over plan. The team agreed to move two on-site"
        " visits to video calls and to book earlier.",
        "key_points": ["Travel is 18% over plan", "Two visits become video calls"],
        "actions": ["Send the new travel rules by Friday", "Rebook the Austin visit"],
    },
    {
        "title": "Office move timeline",
        "summary": "The new office opens on March 2. Internet and access cards are the only"
        " open items.",
        "key_points": ["Move-in is March 2", "Internet is installed the week before"],
        "actions": ["Confirm the internet date"],
    },
    {
        "title": "Customer interview: Maple Bakery",
        "summary": "The bakery wants orders and invoices in one place. Price matters less than"
        " getting set up in a day.",
        "key_points": ["Orders and invoices in one place", "Setup must take under a day"],
        "actions": ["Share the setup checklist with the bakery"],
    },
]


RECEIPT = """\
Maple Bakery, 14 Mill Lane
Sourdough | 2 | 7.60
Cinnamon buns | 6 | 15.00
TOTAL | | 22.60
Paid by card, [unreadable]"""


CHAT = {
    "id": "call_demo",
    "type": "function",
    "function": {
        "name": "reply",
        "arguments": json.dumps(
            {
                "message": "This is a demo with a stand-in for the AI, so I can't really answer."
                " In your own Agentline, I can build and change pipelines, start runs and"
                " explain what went wrong.\n\nTry a template here: every one of them runs.",
                "choices": [],
                "actions": [],
            }
        ),
    },
}


def _skeleton(prompt: str) -> Any:
    """The JSON example at the end of a prompt, filled with its own hints."""
    m = re.findall(r"\{\n.*?\n\}", prompt, re.S)
    for block in reversed(m):
        try:
            return json.loads(block)
        except ValueError:
            continue
    return None


def answer(prompt: str) -> Any:
    pick = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
    if "A person corrected a text that an AI step wrote" in prompt:  # agentline.teach
        return {"rule": "Keep the title under six words and leave out filler words."}
    if (known := answer_for(prompt)) is not None:
        return known
    low = prompt.lower()
    if "summarize the text" in low:
        return SUMMARIES[pick % len(SUMMARIES)]
    return _skeleton(prompt) or {"text": "This is a demo answer from a stand-in model."}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    delay = (0.0, 0.0)

    def server_bind(self) -> None:  # skip socket.getfqdn(): slow on some Macs
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    server: Server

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
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self.send_error(404)
        time.sleep(random.uniform(*self.server.delay))
        prompt = "\n".join(str(m.get("content") or "") for m in body.get("messages") or [])
        # a picture (vision.READ_PROMPT): always the same made-up receipt
        text = RECEIPT if "'image_url'" in prompt else json.dumps(answer(prompt))
        message: dict[str, Any] = {"role": "assistant", "content": text}
        if any(t.get("function", {}).get("name") == "reply" for t in body.get("tools") or []):
            message = {"role": "assistant", "content": None, "tool_calls": [CHAT]}  # the Chat
        tokens_in, tokens_out = len(prompt) // 4, len(text) // 4
        self._send(
            {
                "id": "chatcmpl-demo",
                "object": "chat.completion",
                "created": 0,
                "model": body.get("model", "demo/swift"),
                "choices": [
                    {
                        "index": 0,
                        "message": message,
                        "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": tokens_in,
                    "completion_tokens": tokens_out,
                    "total_tokens": tokens_in + tokens_out,
                },
            }
        )


def start(port: int = 0, delay: tuple[float, float] = (0.0, 0.0)) -> Server:
    """Serve in a background thread; `server.server_port` is the port."""
    server = Server(("127.0.0.1", port), Handler)
    server.delay = delay
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    return server
