"""Sirve la V2 y comunica su botón de consulta con Ollama local.

Abre http://127.0.0.1:8765/panel-v2/ después de iniciar este proceso.
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json

RAIZ = Path(__file__).resolve().parent
PUERTO = 8765
ORIGENES = {"null", f"http://127.0.0.1:{PUERTO}", f"http://localhost:{PUERTO}"}


class PanelHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(RAIZ), **kwargs)

    def end_headers(self):
        origin = self.headers.get("Origin")
        if origin in ORIGENES:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        super().end_headers()

    def do_OPTIONS(self):
        if self.path != "/api/generate":
            self.send_error(404)
            return
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/generate":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError("Tamaño de solicitud inválido")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload.get("prompt"), str) or not isinstance(payload.get("model"), str):
                raise ValueError("Faltan prompt o model")
            request = Request("http://127.0.0.1:11434/api/generate",
                              data=json.dumps(payload).encode("utf-8"),
                              headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=70) as result:
                body, status = result.read(), result.status
        except (ValueError, KeyError) as error:
            body, status = json.dumps({"error": str(error)}).encode("utf-8"), 400
        except (HTTPError, URLError, TimeoutError) as error:
            body, status = json.dumps({"error": str(error)}).encode("utf-8"), 502
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PUERTO), PanelHandler)
    print(f"Panel V2: http://127.0.0.1:{PUERTO}/panel-v2/", flush=True)
    server.serve_forever()
