import os
import tempfile
import textwrap
import pytest
from click.testing import CliRunner
from aip_gateway.cli import cli


VALID_POLICY = textwrap.dedent("""\
    gateway:
      upstream: http://localhost:8080
      port: 8090
    trust_keys:
      - z6MkTestKey
    agents:
      test-agent:
        identity: "aip:key:ed25519:z6MkTestKey"
        can_delegate:
          - tool:test
    rules: []
    audit:
      output: ./audit.jsonl
""")


class TestCLI:
    def test_version(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output

    def test_validate_valid_policy(self):
        runner = CliRunner()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(VALID_POLICY)
            f.flush()
            try:
                result = runner.invoke(cli, ["validate", "--policy", f.name])
                assert result.exit_code == 0
                assert "OK" in result.output or "ok" in result.output.lower()
            finally:
                os.unlink(f.name)

    def test_validate_invalid_policy(self):
        runner = CliRunner()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write("agents: {}")
            f.flush()
            try:
                result = runner.invoke(cli, ["validate", "--policy", f.name])
                assert result.exit_code != 0
            finally:
                os.unlink(f.name)
