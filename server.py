import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def load(path):
    with path.open(encoding="utf-8") as source:
        records = [json.loads(line) for line in source]
    records.sort(key=lambda record: (-record["score"], record["id"]))
    return records


def search(records, query):
    query = query.lower()
    matches = []
    for record in records:
        if query in record["title"].lower():
            matches.append(record)
    return {"total": len(matches), "items": matches[:10]}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = 5

    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/search":
            self.reply(404, {"error": "not found"})
            return
        params = parse_qs(url.query, keep_blank_values=True)
        queries = params.get("q", [])
        if set(params) != {"q"} or len(queries) != 1 or not 1 <= len(queries[0]) <= 64:
            self.reply(400, {"error": "expected one q, 1..64 characters"})
            return
        try:
            info = self.server.data_path.stat()
            stamp = (info.st_mtime_ns, info.st_size)
            if stamp != self.server.stamp:
                self.server.records = load(self.server.data_path)
                self.server.stamp = stamp
            result = search(self.server.records, queries[0])
        except (OSError, ValueError, KeyError, TypeError):
            self.reply(500, {"error": "cannot read catalog"})
            return
        self.reply(200, result)


def main():
    parser = argparse.ArgumentParser(description="Single-threaded catalog search")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--data", type=Path, default=Path("data/catalog.jsonl"))
    args = parser.parse_args()
    if not args.data.is_file():
        parser.error(f"catalog does not exist: {args.data}")
    with HTTPServer((args.host, args.port), Handler) as server:
        server.data_path = args.data
        server.records = None
        server.stamp = None
        print(f"listening on http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()