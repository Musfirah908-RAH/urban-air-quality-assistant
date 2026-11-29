"""Zero-dependency HTTP server for Urban Air Quality Assistant."""

from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlparse

from air_quality_engine import (
    DEFAULT_GEMINI_MODEL,
    generate_recommendations,
    get_config_value,
    load_knowledge_base,
)

ROOT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT_DIR / "public"
MAX_BODY_BYTES = 32_768
CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


class UrbanAirHandler(BaseHTTPRequestHandler):
    """Serve static frontend assets and JSON recommendation endpoints."""

    server_version = "UrbanAirQualityAssistant/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if getattr(self.server, "quiet", False):
            return
        super().log_message(format, *args)

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP_POLICY)

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(encoded)

    def _serve_static(self, raw_path: str) -> None:
        decoded_path = unquote(raw_path)
        if "\x00" in decoded_path:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid path."})
            return

        posix_parts = PurePosixPath(decoded_path).parts
        if ".." in posix_parts:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden."})
            return

        clean_path = decoded_path.lstrip("/") or "index.html"
        public_root = PUBLIC_DIR.resolve()
        target = (public_root / clean_path).resolve()

        if public_root not in target.parents and target != public_root:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden."})
            return

        if target.is_dir():
            target = target / "index.html"

        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            return

        mime_type, _ = mimetypes.guess_type(str(target))
        content_type = mime_type or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type = f"{content_type}; charset=utf-8"

        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._send_security_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _handle_get_or_head(self) -> None:
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/api/health":
                has_key = bool(get_config_value("GEMINI_API_KEY", ""))
                model = get_config_value("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "genaiConfigured": has_key,
                        "model": model if has_key else None,
                        "mode": "gemini" if has_key else "fallback",
                        "modeLabel": "Live GenAI Mode" if has_key else "Demo / Fallback Mode",
                    },
                )
                return

            if parsed.path == "/api/metadata":
                kb = load_knowledge_base()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "scenarioPresets": kb.get("scenarioPresets", []),
                        "cityPresets": kb["cityPresets"],
                        "profiles": kb["profiles"],
                        "severities": kb["severities"],
                    },
                )
                return

            self._serve_static(parsed.path)
        except Exception:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error."})

    def do_GET(self) -> None:  # noqa: N802
        self._handle_get_or_head()

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_get_or_head()

    def do_POST(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if parsed.path != "/api/recommendations":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
                return

            if content_length <= 0 or content_length > MAX_BODY_BYTES:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request body is empty or too large."})
                return

            raw_body = self.rfile.read(content_length)
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return

            status_code, response_payload = generate_recommendations(payload)
            self._send_json(status_code, response_payload)
        except Exception:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error."})


def create_server(host: str = "0.0.0.0", port: int = 8000, quiet: bool = False) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer instance."""
    httpd = ThreadingHTTPServer((host, port), UrbanAirHandler)
    httpd.quiet = quiet  # type: ignore[attr-defined]
    return httpd


def main() -> None:
    """Run the Urban Air Quality Assistant web server."""
    raw_port = os.environ.get("PORT") or get_config_value("PORT", "8000")
    try:
        port = int(str(raw_port))
    except (TypeError, ValueError):
        port = 8000

    host = os.environ.get("HOST") or get_config_value("HOST", "0.0.0.0")
    httpd = create_server(host=host, port=port)
    has_key = bool(get_config_value("GEMINI_API_KEY", ""))
    mode_label = "Live GenAI Mode + offline fallback" if has_key else "Demo / Fallback Mode"
    print(f"Urban Air Quality Assistant running at http://{host}:{port} ({mode_label})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
