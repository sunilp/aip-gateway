import json
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler

import httpx
import pytest

from aip_core import KeyPair
from aip_token import CompactToken, AipClaims
from aip_gateway.gateway import AipGateway
from aip_gateway.policy import load_policy


def make_policy_yaml(trust_key: str, upstream_port: int, gateway_port: int) -> str:
    return f"""\
gateway:
  upstream: http://127.0.0.1:{upstream_port}
  port: {gateway_port}
  host: 127.0.0.1

trust_keys:
  - {trust_key}

agents:
  test-agent:
    identity: "aip:key:ed25519:{trust_key}"
    can_delegate:
      - tool:allowed_tool
    max_depth: 3

rules: []

audit:
  log_allowed: true
  log_denied: true
"""


class MockMCPHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""
        response = {
            "verified": self.headers.get("X-AIP-Verified"),
            "issuer": self.headers.get("X-AIP-Issuer"),
            "subject": self.headers.get("X-AIP-Subject"),
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode())

    def log_message(self, format, *args):
        pass


@pytest.fixture
def setup_servers():
    kp = KeyPair.generate()
    trust_key = kp.public_key_multibase()

    upstream = HTTPServer(("127.0.0.1", 14001), MockMCPHandler)
    upstream_thread = threading.Thread(target=upstream.serve_forever)
    upstream_thread.daemon = True
    upstream_thread.start()

    policy_yaml = make_policy_yaml(trust_key, 14001, 14002)
    policy = load_policy(policy_yaml)
    gateway = AipGateway(policy)
    gateway.start()
    time.sleep(0.3)

    yield kp, trust_key, gateway

    gateway.stop()
    upstream.shutdown()


def make_token(kp: KeyPair, scope: list[str]) -> str:
    now = int(time.time())
    claims = AipClaims(
        iss=f"aip:key:ed25519:{kp.public_key_multibase()}",
        sub=f"aip:key:ed25519:{kp.public_key_multibase()}",
        scope=scope,
        max_depth=0,
        iat=now,
        exp=now + 3600,
    )
    return CompactToken.create(claims, kp)


class TestGateway:
    def test_rejects_missing_token(self, setup_servers):
        kp, trust_key, gateway = setup_servers
        resp = httpx.post("http://127.0.0.1:14002/test", content=b"{}")
        assert resp.status_code == 401

    def test_rejects_invalid_signature(self, setup_servers):
        kp, trust_key, gateway = setup_servers
        other_kp = KeyPair.generate()
        token = make_token(other_kp, ["tool:allowed_tool"])
        resp = httpx.post("http://127.0.0.1:14002/test", headers={"X-AIP-Token": token}, content=b"{}")
        assert resp.status_code == 401

    def test_forwards_valid_request_with_injected_headers(self, setup_servers):
        kp, trust_key, gateway = setup_servers
        token = make_token(kp, ["tool:allowed_tool"])
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "allowed_tool"}, "id": 1})
        resp = httpx.post("http://127.0.0.1:14002/test", headers={"X-AIP-Token": token, "Content-Type": "application/json"}, content=body.encode())
        assert resp.status_code == 200
        data = resp.json()
        assert data["verified"] == "true"
        assert data["subject"] == f"aip:key:ed25519:{trust_key}"

    def test_denies_out_of_scope_tool(self, setup_servers):
        kp, trust_key, gateway = setup_servers
        token = make_token(kp, ["tool:allowed_tool"])
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "forbidden_tool"}, "id": 1})
        resp = httpx.post("http://127.0.0.1:14002/test", headers={"X-AIP-Token": token, "Content-Type": "application/json"}, content=body.encode())
        assert resp.status_code == 403

    def test_strips_spoofed_headers(self, setup_servers):
        kp, trust_key, gateway = setup_servers
        token = make_token(kp, ["tool:allowed_tool"])
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "allowed_tool"}, "id": 1})
        resp = httpx.post("http://127.0.0.1:14002/test", headers={"X-AIP-Token": token, "X-AIP-Verified": "true", "X-AIP-Subject": "spoofed-identity", "Content-Type": "application/json"}, content=body.encode())
        assert resp.status_code == 200
        data = resp.json()
        assert data["subject"] == f"aip:key:ed25519:{trust_key}"
