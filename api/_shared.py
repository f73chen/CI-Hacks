"""Vercel serverless wrapper for the four endpoints in glycoguard-issue-pack/server.py.

Each api/gg_<name>.py file is one Vercel function, and vercel.json sends the page's POST /api/<name> to it.
The gg_ prefix keeps these files from shadowing the backend's own extract.py and predict.py.
Locally, keep using:  python glycoguard-issue-pack/server.py
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "glycoguard-issue-pack"))
import server  # noqa: E402


def endpoint(name):
    fn = getattr(server, name)

    class handler(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
                out, code = fn(body), 200
            except Exception as error:  # the reason goes to the page's console, as server.py does
                out, code = {"error": repr(error)}, 500
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return handler
