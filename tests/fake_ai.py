"""Servidor local que imita los contratos HTTP de Ollama y OpenAI. No hay ningún modelo detrás."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


class FakeAi:
    def __init__(self, port=0):
        self.requests, self.reply, self.status, self.finish, self.gate = [], "", 200, "stop", None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, body):
                raw = json.dumps(body).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                ollama = {"models": [{"name": "grande:7b"}, {"name": "chico:3b"}]}
                self.send(ollama if self.path == "/api/tags" else {"data": [{"id": "modelo-x"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append({"path": self.path, "body": body, "auth": self.headers.get("Authorization")})
                if fake.gate:
                    fake.gate.wait(10)
                reply = fake.reply(body) if callable(fake.reply) else fake.reply
                message = {"role": "assistant", "content": reply}
                if self.path == "/api/chat":
                    self.send({"message": message, "done": True, "done_reason": fake.finish})
                else:
                    self.send({"choices": [{"message": message, "finish_reason": fake.finish}]})

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, daemon=True).start()

    def prompt(self):
        return self.requests[-1]["body"]["messages"][1]["content"]
