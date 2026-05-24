"""Structured JSONL audit logger for gateway decisions."""
from __future__ import annotations
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class AuditEvent:
    decision: str
    tool: str | None
    issuer: str | None
    subject: str | None
    scope: list[str] | None
    depth: int | None
    request_id: str
    reason: str
    rule: str | None = None
    policy_layer: str = "deterministic"
    llm: dict | None = None

    def to_dict(self) -> dict:
        d: dict = {"ts": datetime.now(timezone.utc).isoformat()}
        d["decision"] = self.decision
        if self.tool is not None: d["tool"] = self.tool
        if self.issuer is not None: d["issuer"] = self.issuer
        if self.subject is not None: d["subject"] = self.subject
        if self.scope is not None: d["scope"] = self.scope
        if self.depth is not None: d["depth"] = self.depth
        d["request_id"] = self.request_id
        d["reason"] = self.reason
        if self.rule is not None: d["rule"] = self.rule
        d["policy_layer"] = self.policy_layer
        if self.llm is not None: d["llm"] = self.llm
        return d


class AuditLogger:
    def __init__(self, output_path: str | None = None, log_allowed: bool = True, log_denied: bool = True):
        self._output_path = output_path
        self._log_allowed = log_allowed
        self._log_denied = log_denied

    def log(self, event: AuditEvent) -> None:
        if event.decision == "allow" and not self._log_allowed: return
        if event.decision == "deny" and not self._log_denied: return
        line = json.dumps(event.to_dict(), separators=(",", ":"))
        print(line, file=sys.stderr)
        if self._output_path:
            with open(self._output_path, "a") as f:
                f.write(line + "\n")
