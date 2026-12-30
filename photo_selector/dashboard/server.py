"""Read-only loopback server for one generated report."""

import json
import shutil
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def make_server(output: Path, port: int) -> ThreadingHTTPServer:
    root = output / "report"
    if (
        root.is_symlink()
        or not (root / "index.html").is_file()
        or (root / "data.json").is_symlink()
    ):
        raise ValueError(f"No full dashboard in {output}. Select with --report full first.")
    data = json.loads((root / "data.json").read_text(encoding="utf-8"))
    files = {
        "/": (root / "index.html", "text/html"),
        "/styles.css": (root / "styles.css", "text/css"),
        "/app.js": (root / "app.js", "text/javascript"),
        "/data.json": (root / "data.json", "application/json"),
    }
    files["/index.html"] = files["/"]
    for i, photo in enumerate(data["photos"]):
        name = f"thumbnails/{i}.webp"
        files["/" + name] = (root / name, "image/webp")
        exported = photo.get("export")
        if exported and Path(exported).name == exported:
            ext = Path(exported).suffix.lower()
            if ext in {".jpg", ".jpeg", ".png"}:
                files[f"/original/{i}"] = (
                    output / exported,
                    "image/png" if ext == ".png" else "image/jpeg",
                )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") not in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }:
                return self.send_error(403)
            entry = files.get(self.path.partition("?")[0])
            if not entry:
                return self.send_error(404)
            path, mime = entry
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                return self.send_error(404)
            stat = path.stat()
            etag = f'"{stat.st_ino:x}-{stat.st_mtime_ns:x}-{stat.st_size:x}"'
            if self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("ETag", etag)
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Type", mime)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "private, no-cache")
            self.send_header("Content-Length", str(stat.st_size))
            self.end_headers()
            try:
                with path.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(output: Path, port: int, launch: bool) -> None:
    with make_server(output, port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Dashboard at {url}  •  Press Ctrl+C to stop", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
