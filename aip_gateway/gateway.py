"""AIP Gateway: HTTP reverse proxy with token verification, policy enforcement, and header injection."""
from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from aip_core import KeyPair
from aip_token import CompactToken, TokenError
from aip_mcp.middleware import extract_token

from aip_gateway.audit_logger import AuditEvent, AuditLogger
from aip_gateway.header_injector import inject_aip_headers, strip_aip_headers
from aip_gateway.llm_policy import evaluate as evaluate_llm
from aip_gateway.policy import GatewayPolicy
from aip_gateway.request_parser import parse_request


def _make_handler(policy: GatewayPolicy, audit_logger: AuditLogger):
    """Factory function to create a handler class with policy and logger in closure."""

    class AipGatewayHandler(BaseHTTPRequestHandler):
        def _handle_request(self, method: str) -> None:
            request_id = str(uuid.uuid4())
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else b""
            headers = dict(self.headers)

            # Extract token
            token_str = extract_token(headers)
            if not token_str:
                self._deny(401, "missing_token", "No AIP token provided", request_id, None, None, None, None)
                return

            # Verify token against trust keys
            verified_token = None
            for trust_key in policy.trust_keys:
                try:
                    pub_bytes = KeyPair.decode_multibase(trust_key)
                    verified_token = CompactToken.verify(token_str, pub_bytes)
                    break
                except (TokenError, Exception):
                    continue

            if verified_token is None:
                self._deny(401, "invalid_token", "Token verification failed", request_id, None, None, None, None)
                return

            claims = verified_token.claims
            iss = claims.iss
            sub = claims.sub
            scope = claims.scope or []
            depth = claims.max_depth or 0
            budget_usd = claims.budget_usd if hasattr(claims, "budget_usd") else None

            # Parse request body
            content_type = headers.get("Content-Type", headers.get("content-type", ""))
            parsed = parse_request(body, content_type)

            llm_audit: dict | None = None
            policy_layer = "deterministic"

            # Policy evaluation if tool found
            if parsed.action:
                decision = policy.evaluate(sub, parsed.action, depth, budget_usd, [], {})
                if not decision.allowed:
                    self._deny(
                        403,
                        "policy_denied",
                        decision.reason,
                        request_id,
                        parsed.tool_name,
                        iss,
                        sub,
                        scope,
                        depth=depth,
                    )
                    return

                # Optional LLM-backed policy check for routes that opt in.
                rule = policy.find_rule_for_action(parsed.action)
                if (
                    policy.llm_policy.enabled
                    and rule is not None
                    and rule.requires_llm_check
                ):
                    llm_decision = evaluate_llm(
                        config=policy.llm_policy,
                        route_intent=rule.route_intent or "(no intent declared)",
                        tool_name=parsed.tool_name or "",
                        arguments=parsed.arguments,
                        scope=scope,
                    )
                    llm_audit = llm_decision.to_dict()
                    policy_layer = "llm"
                    if llm_decision.decision == "deny":
                        self._deny(
                            403,
                            "llm_policy_denied",
                            llm_decision.reason,
                            request_id,
                            parsed.tool_name,
                            iss,
                            sub,
                            scope,
                            depth=depth,
                            policy_layer="llm",
                            llm=llm_audit,
                        )
                        return

            # Log allow
            audit_logger.log(AuditEvent(
                decision="allow",
                tool=parsed.tool_name,
                issuer=iss,
                subject=sub,
                scope=scope,
                depth=depth,
                request_id=request_id,
                reason="valid_token_policy_passed",
                policy_layer=policy_layer,
                llm=llm_audit,
            ))

            # Strip spoofed headers, inject verified headers
            clean_headers = strip_aip_headers(headers)
            forwarded_headers = inject_aip_headers(
                clean_headers, iss, sub, scope, depth, budget_usd, request_id
            )

            # Remove headers that httpx will set automatically
            forwarded_headers.pop("Host", None)
            forwarded_headers.pop("host", None)
            forwarded_headers.pop("Content-Length", None)
            forwarded_headers.pop("content-length", None)
            forwarded_headers.pop("Transfer-Encoding", None)
            forwarded_headers.pop("transfer-encoding", None)

            # Forward to upstream
            upstream_url = policy.gateway_upstream.rstrip("/") + self.path
            try:
                upstream_resp = httpx.request(
                    method=method,
                    url=upstream_url,
                    headers=forwarded_headers,
                    content=body,
                    follow_redirects=False,
                )
            except Exception as exc:
                self._send_json(502, {"error": "bad_gateway", "message": str(exc)})
                return

            self.send_response(upstream_resp.status_code)
            for k, v in upstream_resp.headers.items():
                if k.lower() in ("transfer-encoding", "connection"):
                    continue
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(upstream_resp.content)

        def _deny(
            self,
            status: int,
            reason: str,
            message: str,
            request_id: str,
            tool: str | None,
            issuer: str | None,
            subject: str | None,
            scope: list[str] | None,
            depth: int | None = None,
            policy_layer: str = "deterministic",
            llm: dict | None = None,
        ) -> None:
            audit_logger.log(AuditEvent(
                decision="deny",
                tool=tool,
                issuer=issuer,
                subject=subject,
                scope=scope,
                depth=depth,
                request_id=request_id,
                reason=reason,
                policy_layer=policy_layer,
                llm=llm,
            ))
            self._send_json(status, {"error": reason, "message": message})

        def _send_json(self, status: int, body: dict) -> None:
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self) -> None:
            self._handle_request("POST")

        def do_GET(self) -> None:
            self._handle_request("GET")

        def do_PUT(self) -> None:
            self._handle_request("PUT")

        def do_DELETE(self) -> None:
            self._handle_request("DELETE")

        def do_PATCH(self) -> None:
            self._handle_request("PATCH")

        def log_message(self, format, *args) -> None:
            pass  # Suppress default logging

    return AipGatewayHandler


class AipGateway:
    """HTTP reverse proxy that enforces AIP token verification and policy."""

    def __init__(self, policy: GatewayPolicy) -> None:
        self._policy = policy
        self._audit_logger = AuditLogger(
            output_path=policy.audit_output,
            log_allowed=policy.audit_log_allowed,
            log_denied=policy.audit_log_denied,
        )
        handler_class = _make_handler(policy, self._audit_logger)
        self._server = HTTPServer(
            (policy.gateway_host, policy.gateway_port),
            handler_class,
        )
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the gateway in a daemon thread."""
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.daemon = True
        self._thread.start()

    def stop(self) -> None:
        """Shut down the gateway server."""
        self._server.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def serve_forever(self) -> None:
        """Block and serve requests (for CLI/production use)."""
        self._server.serve_forever()
