from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from typing import Any
from urllib.parse import parse_qs, urlparse

from lyotrace.application import LyophilizationApplication


class LyotraceHandler(BaseHTTPRequestHandler):
    application: LyophilizationApplication
    server_version = "Lyotrace/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict[str, Any]:
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or size > 2_000_000:
            raise ValueError("a bounded JSON body is required")
        value = json.loads(self.rfile.read(size).decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("body must be an object")
        return value

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/healthz":
                current = self.application.current()
                self._send(HTTPStatus.OK, {"status": "ok", "diagnosis": None if current is None else current["version"]})
            elif parsed.path == "/routes":
                self._send(HTTPStatus.OK, {"routes": self.application.routes()})
            elif parsed.path == "/v1/diagnoses/current":
                self._send(HTTPStatus.OK, {"current": self.application.current()})
            elif parsed.path == "/v1/diagnoses/history":
                self._send(HTTPStatus.OK, {"history": self.application.diagnosis_history()})
            elif parsed.path == "/v1/evidence":
                self._send(HTTPStatus.OK, self.application.assess())
            elif parsed.path == "/v1/audit":
                self._send(HTTPStatus.OK, self.application.audit())
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not-found", "path": parsed.path})
        except (ValueError, KeyError) as error:
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(error)})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/v1/readings":
                rows = body["readings"]
                if not isinstance(rows, list):
                    raise ValueError("readings must be a list")
                self._send(HTTPStatus.CREATED, self.application.ingest(str(body["batch_id"]), rows))
            elif path == "/v1/diagnoses":
                self._send(HTTPStatus.OK, self.application.settle(body.get("batch_id")))
            elif path == "/v1/certificates":
                self._send(HTTPStatus.CREATED, self.application.issue_certificate(str(body["certificate_id"])))
            elif path == "/v1/claims":
                self._send(
                    HTTPStatus.CREATED,
                    self.application.claim(str(body["claim_id"]), str(body["certificate_id"]), body.get("zones", [])),
                )
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not-found", "path": path})
        except (ValueError, KeyError, json.JSONDecodeError) as error:
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(error)})


def build_server(application: LyophilizationApplication, host: str, port: int) -> ThreadingHTTPServer:
    handler = type("BoundLyotraceHandler", (LyotraceHandler,), {"application": application})
    return ThreadingHTTPServer((host, port), handler)
