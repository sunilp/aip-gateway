"""YAML policy loader and evaluator."""
from __future__ import annotations
from dataclasses import dataclass, field
import yaml

from aip_gateway.llm_policy import LLMPolicyConfig


@dataclass
class AgentPolicy:
    name: str
    identity: str
    can_delegate: list[str]
    max_depth: int = 10
    max_budget_usd: float | None = None


@dataclass
class Rule:
    action: str
    requires: list[str] = field(default_factory=list)
    deny_if: list[dict] = field(default_factory=list)
    requires_llm_check: bool = False
    route_intent: str = ""


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str
    rule: str | None = None


@dataclass
class GatewayPolicy:
    gateway_upstream: str
    gateway_port: int
    gateway_host: str
    trust_keys: list[str]
    agents: dict[str, AgentPolicy]
    rules: list[Rule]
    audit_output: str | None
    audit_log_allowed: bool
    audit_log_denied: bool
    llm_policy: LLMPolicyConfig = field(default_factory=LLMPolicyConfig)

    def find_rule_for_action(self, action: str) -> Rule | None:
        for rule in self.rules:
            if rule.action == action:
                return rule
        return None

    def find_agent_by_identity(self, identity: str) -> AgentPolicy | None:
        for agent in self.agents.values():
            if agent.identity == identity:
                return agent
        return None

    def evaluate(
        self,
        subject: str,
        action: str,
        depth: int,
        budget_usd: float | None,
        chain_actions: list[str],
        chain_actors: dict[str, str],
    ) -> PolicyDecision:
        agent = self.find_agent_by_identity(subject)
        if agent is None:
            return PolicyDecision(allowed=False, reason=f"unknown agent: {subject}")

        if action not in agent.can_delegate:
            return PolicyDecision(allowed=False, reason=f"{action} not in can_delegate for {agent.name}")

        effective_max_depth = agent.max_depth if agent.max_depth > 0 else max((a.max_depth for a in self.agents.values()), default=10)
        if depth > effective_max_depth:
            return PolicyDecision(allowed=False, reason=f"depth {depth} exceeds max_depth {effective_max_depth} for {agent.name}")

        if agent.max_budget_usd is not None and budget_usd is not None:
            if budget_usd > agent.max_budget_usd:
                return PolicyDecision(allowed=False, reason=f"budget ${budget_usd} exceeds max_budget_usd ${agent.max_budget_usd} for {agent.name}")

        for rule in self.rules:
            if rule.action != action:
                continue
            if rule.requires:
                missing = [r for r in rule.requires if r not in chain_actions]
                if missing:
                    return PolicyDecision(
                        allowed=False,
                        reason=f"requires_not_met: {', '.join(missing)} missing from chain",
                        rule=f"{action} requires {rule.requires}",
                    )
            for condition in rule.deny_if:
                if "same_actor" in condition:
                    roles = condition["same_actor"]
                    identities = [chain_actors.get(r) for r in roles if r in chain_actors]
                    identities = [i for i in identities if i is not None]
                    if len(identities) >= 2 and len(set(identities)) == 1:
                        return PolicyDecision(
                            allowed=False,
                            reason=f"same_actor: {roles[0]} and {roles[1]} are the same identity",
                            rule=f"deny_if same_actor {roles}",
                        )

        return PolicyDecision(allowed=True, reason="valid_chain_scope_within_policy")


def load_policy(yaml_str: str) -> GatewayPolicy:
    data = yaml.safe_load(yaml_str)
    if not data or "gateway" not in data:
        raise ValueError("Policy must contain a 'gateway' section")
    gateway = data["gateway"]
    trust_keys = data.get("trust_keys")
    if not trust_keys:
        raise ValueError("Policy must contain 'trust_keys' with at least one key")

    agents: dict[str, AgentPolicy] = {}
    for name, agent_data in data.get("agents", {}).items():
        agents[name] = AgentPolicy(
            name=name,
            identity=agent_data.get("identity", ""),
            can_delegate=agent_data.get("can_delegate", []),
            max_depth=agent_data.get("max_depth", 10),
            max_budget_usd=agent_data.get("max_budget_usd"),
        )

    rules: list[Rule] = []
    for rule_data in data.get("rules", []):
        rules.append(Rule(
            action=rule_data["action"],
            requires=rule_data.get("requires", []),
            deny_if=rule_data.get("deny_if", []),
            requires_llm_check=rule_data.get("requires_llm_check", False),
            route_intent=rule_data.get("route_intent", ""),
        ))

    audit = data.get("audit", {})
    llm_data = data.get("llm_policy", {})
    llm_policy = LLMPolicyConfig(
        enabled=llm_data.get("enabled", False),
        model=llm_data.get("model", "gemma4:e2b"),
        endpoint=llm_data.get("endpoint", "http://127.0.0.1:11434"),
        timeout_seconds=float(llm_data.get("timeout_seconds", 5.0)),
        fallback=llm_data.get("fallback", "deny"),
    )
    return GatewayPolicy(
        gateway_upstream=gateway.get("upstream", "http://localhost:8080"),
        gateway_port=gateway.get("port", 8090),
        gateway_host=gateway.get("host", "0.0.0.0"),
        trust_keys=trust_keys,
        agents=agents,
        rules=rules,
        audit_output=audit.get("output"),
        audit_log_allowed=audit.get("log_allowed", True),
        audit_log_denied=audit.get("log_denied", True),
        llm_policy=llm_policy,
    )


def load_policy_file(path: str) -> GatewayPolicy:
    with open(path) as f:
        return load_policy(f.read())
