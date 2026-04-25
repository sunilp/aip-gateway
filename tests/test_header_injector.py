import pytest
from aip_gateway.header_injector import inject_aip_headers, strip_aip_headers


class TestStripHeaders:
    def test_strips_all_aip_verification_headers(self):
        headers = {"X-AIP-Verified": "true", "X-AIP-Issuer": "spoofed", "X-AIP-Subject": "spoofed", "X-AIP-Scope": "spoofed", "X-AIP-Depth": "99", "X-AIP-Budget-USD": "999", "X-AIP-Request-ID": "fake", "Content-Type": "application/json", "X-AIP-Token": "real-token"}
        cleaned = strip_aip_headers(headers)
        assert "X-AIP-Verified" not in cleaned
        assert "X-AIP-Issuer" not in cleaned
        assert "X-AIP-Subject" not in cleaned
        assert cleaned["Content-Type"] == "application/json"
        assert cleaned["X-AIP-Token"] == "real-token"

    def test_case_insensitive_strip(self):
        headers = {"x-aip-verified": "true", "x-aip-issuer": "spoofed"}
        cleaned = strip_aip_headers(headers)
        assert len([k for k in cleaned if "aip-verified" in k.lower()]) == 0

    def test_preserves_empty_headers(self):
        assert strip_aip_headers({}) == {}


class TestInjectHeaders:
    def test_injects_verified_headers(self):
        headers = {"Content-Type": "application/json"}
        result = inject_aip_headers(headers, issuer="aip:key:ed25519:zIssuer", subject="aip:key:ed25519:zSubject", scope=["tool:check_credit", "tool:assess_risk"], depth=1, budget_usd=5.0, request_id="req-123")
        assert result["X-AIP-Verified"] == "true"
        assert result["X-AIP-Issuer"] == "aip:key:ed25519:zIssuer"
        assert result["X-AIP-Subject"] == "aip:key:ed25519:zSubject"
        assert result["X-AIP-Scope"] == "tool:check_credit,tool:assess_risk"
        assert result["X-AIP-Depth"] == "1"
        assert result["X-AIP-Budget-USD"] == "5.00"
        assert result["X-AIP-Request-ID"] == "req-123"

    def test_omits_budget_when_none(self):
        result = inject_aip_headers({}, issuer="a", subject="b", scope=["tool:x"], depth=0, budget_usd=None, request_id="r")
        assert "X-AIP-Budget-USD" not in result
        assert result["X-AIP-Verified"] == "true"
