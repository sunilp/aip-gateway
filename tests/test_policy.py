import textwrap
import pytest
from aip_gateway.policy import GatewayPolicy, PolicyDecision, load_policy


POLICY_YAML = textwrap.dedent("""\
    gateway:
      upstream: http://localhost:8080
      port: 8090
      host: 0.0.0.0

    trust_keys:
      - z6MkTestKey1

    agents:
      loan-orchestrator:
        identity: "aip:key:ed25519:zOrch"
        can_delegate:
          - tool:check_credit
          - tool:assess_risk
          - tool:approve_loan
          - tool:deny_loan
        max_depth: 3
        max_budget_usd: 5.0

      credit-scorer:
        identity: "aip:key:ed25519:zScorer"
        can_delegate:
          - tool:check_credit
        max_depth: 0

      risk-assessor:
        identity: "aip:key:ed25519:zAssessor"
        can_delegate:
          - tool:assess_risk
        max_depth: 0

      loan-approver:
        identity: "aip:key:ed25519:zApprover"
        can_delegate:
          - tool:approve_loan
          - tool:deny_loan
        max_depth: 0

    rules:
      - action: tool:approve_loan
        requires:
          - tool:check_credit
          - tool:assess_risk
        deny_if:
          - same_actor: [credit-scorer, loan-approver]

      - action: tool:deny_loan
        requires:
          - tool:check_credit

    audit:
      output: ./audit.jsonl
      log_allowed: true
      log_denied: true
""")


class TestLoadPolicy:
    def test_loads_valid_yaml(self):
        policy = load_policy(POLICY_YAML)
        assert policy.gateway_upstream == "http://localhost:8080"
        assert policy.gateway_port == 8090
        assert policy.trust_keys == ["z6MkTestKey1"]
        assert "loan-orchestrator" in policy.agents
        assert len(policy.rules) == 2

    def test_rejects_missing_gateway(self):
        with pytest.raises(ValueError, match="gateway"):
            load_policy("agents: {}")

    def test_rejects_missing_trust_keys(self):
        with pytest.raises(ValueError, match="trust_keys"):
            load_policy("gateway:\n  upstream: http://localhost:8080\n")


class TestPolicyEvaluation:
    def setup_method(self):
        self.policy = load_policy(POLICY_YAML)

    def test_allows_valid_scope(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zScorer", action="tool:check_credit", depth=1, budget_usd=1.0, chain_actions=[], chain_actors={})
        assert decision.allowed is True

    def test_denies_out_of_scope(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zScorer", action="tool:approve_loan", depth=0, budget_usd=None, chain_actions=[], chain_actors={})
        assert decision.allowed is False
        assert "not in can_delegate" in decision.reason

    def test_denies_unknown_agent(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zUnknown", action="tool:check_credit", depth=0, budget_usd=None, chain_actions=[], chain_actors={})
        assert decision.allowed is False
        assert "unknown agent" in decision.reason

    def test_denies_exceeding_depth(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zScorer", action="tool:check_credit", depth=5, budget_usd=None, chain_actions=[], chain_actors={})
        assert decision.allowed is False
        assert "depth" in decision.reason

    def test_denies_exceeding_budget(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zOrch", action="tool:check_credit", depth=0, budget_usd=100.0, chain_actions=[], chain_actors={})
        assert decision.allowed is False
        assert "budget" in decision.reason

    def test_denies_missing_requires(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zApprover", action="tool:approve_loan", depth=1, budget_usd=None, chain_actions=[], chain_actors={})
        assert decision.allowed is False
        assert "requires_not_met" in decision.reason

    def test_allows_with_requires_met(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zApprover", action="tool:approve_loan", depth=1, budget_usd=None, chain_actions=["tool:check_credit", "tool:assess_risk"], chain_actors={})
        assert decision.allowed is True

    def test_denies_same_actor(self):
        decision = self.policy.evaluate(subject="aip:key:ed25519:zApprover", action="tool:approve_loan", depth=1, budget_usd=None, chain_actions=["tool:check_credit", "tool:assess_risk"], chain_actors={"credit-scorer": "aip:key:ed25519:zApprover", "loan-approver": "aip:key:ed25519:zApprover"})
        assert decision.allowed is False
        assert "same_actor" in decision.reason
