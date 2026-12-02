from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import subprocess
import sys


def load_policy_module():
    path = Path(__file__).resolve().parents[1] / "control-plane" / "avrone_i2_sandbox_policy.py"
    spec = spec_from_file_location("avrone_i2_sandbox_policy", path)
    module = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_researcher_can_use_approved_research_gateway():
    policy = load_policy_module()
    result = policy.evaluate_sandbox_request(
        "researcher", "network.search_gateway",
        destination="https://research-gateway.internal/v1/search"
    )
    assert result["allowed"] is True


def test_direct_unapproved_egress_is_denied():
    policy = load_policy_module()
    result = policy.evaluate_sandbox_request(
        "researcher", "network.fetch_gateway",
        destination="https://example.com/"
    )
    assert result["allowed"] is False
    assert result["reason"] == "gateway_not_allowlisted"


def test_production_and_secret_capabilities_are_always_denied():
    policy = load_policy_module()
    for capability in [
        "production.execute", "deployment.execute", "secret.read",
        "host.docker_socket", "commerce.purchase", "account.mutate"
    ]:
        result = policy.evaluate_sandbox_request("supervisor", capability)
        assert result["allowed"] is False


def test_environment_cannot_escape_sandbox_profile():
    policy = load_policy_module()
    result = policy.evaluate_sandbox_request(
        "coder", "code.execute.sandbox", environment="production"
    )
    assert result["allowed"] is False
    assert result["reason"] == "sandbox_only"


def test_role_allowlists_are_least_privilege():
    policy = load_policy_module()
    assert policy.evaluate_sandbox_request("coder", "code.execute.sandbox")["allowed"]
    assert not policy.evaluate_sandbox_request("verifier", "workspace.write")["allowed"]
    assert not policy.evaluate_sandbox_request("researcher", "workspace.write")["allowed"]


def test_gateway_blocks_plaintext_userinfo_ip_and_nonstandard_port():
    policy = load_policy_module()
    attempts = [
        "http://research-gateway.internal/search",
        "https://user:pass@research-gateway.internal/search",
        "https://127.0.0.1/search",
        "https://research-gateway.internal:444/search"
    ]
    for destination in attempts:
        result = policy.evaluate_sandbox_request(
            "researcher", "network.fetch_gateway", destination=destination
        )
        assert not result["allowed"], destination


def test_child_agent_capabilities_must_be_subset_of_parent():
    policy = load_policy_module()
    assert policy.evaluate_delegation(
        ["research.search", "evidence.read", "evidence.write"],
        ["research.search", "evidence.read"]
    )["allowed"] is True


def test_child_agent_cannot_amplify_parent_capabilities():
    policy = load_policy_module()
    result = policy.evaluate_delegation(
        ["research.search", "evidence.read"],
        ["research.search", "deployment.execute:production"]
    )
    assert result["allowed"] is False
    assert result["reason"] == "child_capability_amplification_or_invalid_input"
    assert result["ungranted_capabilities"] == ["deployment.execute:production"]


def test_malformed_delegation_inputs_fail_closed():
    policy = load_policy_module()
    assert not policy.capabilities_are_subset(["research.search"], [""])
    assert not policy.capabilities_are_subset("research.search", ["research.search"])
    assert not policy.capabilities_are_subset(["research.search"], ["research.search", "research.search"])


def test_deny_overrides_allow_even_for_a_misconfigured_role():
    policy = load_policy_module()
    misconfigured = {
        "schema": "avrone-i2.sandbox-policy/v1",
        "absolute_denials": ["secret.read"],
        "agents": {
            "test-role": {
                "allow": ["secret.read"],
                "deny": ["secret.read"]
            }
        },
        "network": {"allowed_gateways": []}
    }
    result = policy.evaluate_sandbox_request(
        "test-role", "secret.read", policy=misconfigured
    )
    assert result["allowed"] is False
    assert result["reason"] == "absolute_denial"


def test_policy_cli_returns_machine_readable_allow_decision():
    root = Path(__file__).resolve().parents[1]
    cli = root / "control-plane" / "avrone_i2_policy_cli.py"
    request = {
        "agent": "researcher",
        "capabilities": ["research.search", "evidence.write"],
        "environment": "sandbox"
    }
    result = subprocess.run(
        [sys.executable, str(cli)],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        check=True,
        timeout=5
    )
    decision = json.loads(result.stdout)
    assert decision["schema"] == "avrone-i2.policy-batch-decision/v1"
    assert decision["allowed"] is True


def test_policy_cli_fails_closed_for_production_capability():
    root = Path(__file__).resolve().parents[1]
    cli = root / "control-plane" / "avrone_i2_policy_cli.py"
    request = {
        "agent": "researcher",
        "capabilities": ["deployment.execute:production"],
        "environment": "sandbox"
    }
    result = subprocess.run(
        [sys.executable, str(cli)],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        check=True,
        timeout=5
    )
    decision = json.loads(result.stdout)
    assert decision["allowed"] is False
    assert decision["decisions"][0]["allowed"] is False
