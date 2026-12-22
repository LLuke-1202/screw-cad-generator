"""Developer tool (NOT packaged): run the UI in a normal browser at http://127.0.0.1:8765."""
import json, logging, os, sys
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from screwgen.api import ScrewAPI  # noqa: E402

OUT = os.path.join(ROOT, "dev_exports")
os.makedirs(OUT, exist_ok=True)
API = ScrewAPI(save_dialog=lambda fname: os.path.join(OUT, fname))
CALLS = {"catalog", "defaults", "evaluate", "kernel_status", "build", "export"}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=os.path.join(ROOT, "web"), **k)

    def log_message(self, *a):
        pass

    def do_POST(self):
        name = self.path.rsplit("/", 1)[-1]
        args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
        if name == "ping":
            body = b'"pong"'
        elif name in CALLS:
            body = json.dumps(getattr(API, name)(*args)).encode()
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("ScrewGen dev server: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
