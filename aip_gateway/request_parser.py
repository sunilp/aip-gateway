"""Parse MCP JSON-RPC and A2A task request bodies."""
from __future__ import annotations
import json
from dataclasses import dataclass


@dataclass
class ParsedRequest:
    tool_name: str | None = None
    action: str | None = None
    method: str | None = None
    task_id: str | None = None
    metadata_token: str | None = None
    arguments: dict | None = None


def parse_request(body: bytes, content_type: str) -> ParsedRequest:
    if not body:
        return ParsedRequest()
    if "json" not in content_type.lower():
        return ParsedRequest()
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return ParsedRequest()
    if not isinstance(data, dict):
        return ParsedRequest()
    if "jsonrpc" in data:
        return _parse_mcp(data)
    if "task" in data:
        return _parse_a2a(data)
    return ParsedRequest()


def _parse_mcp(data: dict) -> ParsedRequest:
    method = data.get("method")
    tool_name = None
    action = None
    arguments = None
    if method == "tools/call":
        params = data.get("params", {})
        tool_name = params.get("name")
        raw_args = params.get("arguments")
        if isinstance(raw_args, dict):
            arguments = raw_args
        if tool_name:
            action = f"tool:{tool_name}"
    return ParsedRequest(
        tool_name=tool_name,
        action=action,
        method=method,
        arguments=arguments,
    )


def _parse_a2a(data: dict) -> ParsedRequest:
    task = data.get("task", {})
    task_id = task.get("id")
    metadata = task.get("metadata", {})
    metadata_token = metadata.get("aip_token")
    return ParsedRequest(task_id=task_id, metadata_token=metadata_token)
