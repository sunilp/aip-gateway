import json
import os
import tempfile
import pytest
from aip_gateway.audit_logger import AuditEvent, AuditLogger


class TestAuditEvent:
    def test_to_dict(self):
        event = AuditEvent(decision="allow", tool="tool:check_credit", issuer="aip:key:ed25519:zIssuer", subject="aip:key:ed25519:zSubject", scope=["tool:check_credit"], depth=1, request_id="req-123", reason="valid_chain_scope_within_policy")
        d = event.to_dict()
        assert d["decision"] == "allow"
        assert d["tool"] == "tool:check_credit"
        assert d["request_id"] == "req-123"
        assert "ts" in d

    def test_to_dict_with_rule(self):
        event = AuditEvent(decision="deny", tool="tool:approve_loan", issuer=None, subject=None, scope=None, depth=None, request_id="req-456", reason="requires_not_met", rule="approve_loan requires [check_credit, assess_risk]")
        d = event.to_dict()
        assert d["rule"] == "approve_loan requires [check_credit, assess_risk]"


class TestAuditLogger:
    def test_logs_to_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            path = f.name
        try:
            logger = AuditLogger(output_path=path)
            event = AuditEvent(decision="allow", tool="tool:check_credit", issuer="aip:key:ed25519:zIss", subject="aip:key:ed25519:zSub", scope=["tool:check_credit"], depth=1, request_id="req-1", reason="valid")
            logger.log(event)
            with open(path) as f:
                line = f.readline()
            parsed = json.loads(line)
            assert parsed["decision"] == "allow"
            assert parsed["tool"] == "tool:check_credit"
            assert "ts" in parsed
        finally:
            os.unlink(path)

    def test_skips_allowed_when_disabled(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            path = f.name
        try:
            logger = AuditLogger(output_path=path, log_allowed=False)
            event = AuditEvent(decision="allow", tool="tool:x", issuer=None, subject=None, scope=None, depth=None, request_id="req-2", reason="valid")
            logger.log(event)
            with open(path) as f:
                content = f.read()
            assert content == ""
        finally:
            os.unlink(path)

    def test_logs_denied_by_default(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            path = f.name
        try:
            logger = AuditLogger(output_path=path)
            event = AuditEvent(decision="deny", tool="tool:x", issuer=None, subject=None, scope=None, depth=None, request_id="req-3", reason="scope_insufficient")
            logger.log(event)
            with open(path) as f:
                line = f.readline()
            parsed = json.loads(line)
            assert parsed["decision"] == "deny"
        finally:
            os.unlink(path)

    def test_no_file_logs_to_stderr(self, capsys):
        logger = AuditLogger(output_path=None)
        event = AuditEvent(decision="deny", tool="tool:x", issuer=None, subject=None, scope=None, depth=None, request_id="req-4", reason="denied")
        logger.log(event)
        captured = capsys.readouterr()
        assert "deny" in captured.err
