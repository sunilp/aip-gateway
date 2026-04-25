import json
import pytest
from aip_gateway.request_parser import ParsedRequest, parse_request


class TestMCPParsing:
    def test_parses_tools_call(self):
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "check_credit", "arguments": {"applicant": "A1"}}, "id": 1}).encode()
        result = parse_request(body, "application/json")
        assert result.tool_name == "check_credit"
        assert result.action == "tool:check_credit"
        assert result.method == "tools/call"

    def test_parses_other_method(self):
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/list", "params": {}, "id": 2}).encode()
        result = parse_request(body, "application/json")
        assert result.tool_name is None
        assert result.method == "tools/list"

    def test_handles_missing_params_name(self):
        body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {}, "id": 3}).encode()
        result = parse_request(body, "application/json")
        assert result.tool_name is None
        assert result.method == "tools/call"


class TestA2AParsing:
    def test_extracts_token_from_metadata(self):
        body = json.dumps({"task": {"id": "t1", "metadata": {"aip_token": "eyJhbGciOiJFZERTQSJ9.xxx.yyy"}, "message": {"role": "user", "parts": [{"text": "hello"}]}}}).encode()
        result = parse_request(body, "application/json")
        assert result.metadata_token == "eyJhbGciOiJFZERTQSJ9.xxx.yyy"
        assert result.task_id == "t1"

    def test_no_token_in_metadata(self):
        body = json.dumps({"task": {"id": "t2", "metadata": {}, "message": {"role": "user", "parts": []}}}).encode()
        result = parse_request(body, "application/json")
        assert result.metadata_token is None
        assert result.task_id == "t2"


class TestEdgeCases:
    def test_empty_body(self):
        result = parse_request(b"", "application/json")
        assert result.tool_name is None
        assert result.metadata_token is None

    def test_non_json_content_type(self):
        result = parse_request(b"not json", "text/plain")
        assert result.tool_name is None

    def test_invalid_json(self):
        result = parse_request(b"{invalid", "application/json")
        assert result.tool_name is None
