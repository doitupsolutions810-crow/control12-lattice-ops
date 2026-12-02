"""Deterministic AVRONE-I2 sandbox capability policy.

This is an additive policy helper. It deliberately does not grant host,
staging, production, account, purchase, or secret-management capabilities.
"""
from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

POLICY_PATH = Path(__file__).with_name("avrone-i2-sandbox-policy.json")


def load_policy(path: Path = POLICY_PATH) -> dict:
    with Path(path).open(encoding="utf-8") as handle:
        policy = json.load(handle)
    if policy.get("schema") != "avrone-i2.sandbox-policy/v1":
        raise ValueError("unsupported AVRONE-I2 sandbox policy schema")
    if policy.get("default_decision") != "deny" or policy.get("autonomy_profile") != "sandbox":
        raise ValueError("AVRONE-I2 policy must be sandbox and deny by default")
    return policy


def _gateway_allowed(destination: str, policy: dict) -> bool:
    if not isinstance(destination, str) or len(destination) > 2048:
        return False
    try:
        parsed = urlsplit(destination)
        if parsed.scheme != "https" or not parsed.hostname:
            return False
        if parsed.username is not None or parsed.password is not None:
            return False
        if parsed.port not in (None, 443):
            return False
        try:
            ipaddress.ip_address(parsed.hostname)
            return False
        except ValueError:
            pass
        origin = f"{parsed.scheme}://{parsed.hostname.lower()}"
        return origin in {item.rstrip("/").lower()
                          for item in policy.get("network", {}).get("allowed_gateways", [])}
    except (ValueError, TypeError):
        return False


def evaluate_sandbox_request(agent: str, capability: str, *,
                             destination: str | None = None,
                             environment: str = "sandbox",
                             policy: dict | None = None) -> dict:
    """Return a deterministic allow/deny decision; all unknowns fail closed."""
    active = policy if policy is not None else load_policy()
    decision = {
        "schema": "avrone-i2.policy-decision/v1",
        "agent": agent if isinstance(agent, str) else None,
        "capability": capability if isinstance(capability, str) else None,
        "environment": environment,
        "allowed": False,
        "reason": "default_deny",
        "policy_schema": active.get("schema"),
    }

    if active.get("schema") != "avrone-i2.sandbox-policy/v1":
        decision["reason"] = "unsupported_policy"
        return decision
    if environment != "sandbox":
        decision["reason"] = "sandbox_only"
        return decision
    if not isinstance(agent, str) or not isinstance(capability, str):
        decision["reason"] = "invalid_request"
        return decision
    if capability in set(active.get("absolute_denials", [])):
        decision["reason"] = "absolute_denial"
        return decision
    if capability.startswith(("production.", "deployment.", "secret.", "policy.modify")):
        decision["reason"] = "protected_capability"
        return decision

    role = active.get("agents", {}).get(agent)
    if not isinstance(role, dict):
        decision["reason"] = "unknown_agent"
        return decision
    if capability in set(role.get("deny", [])):
        decision["reason"] = "role_denial"
        return decision
    if capability not in set(role.get("allow", [])):
        decision["reason"] = "not_in_role_allowlist"
        return decision
    if capability in {"network.search_gateway", "network.fetch_gateway"}:
        if not _gateway_allowed(destination or "", active):
            decision["reason"] = "gateway_not_allowlisted"
            return decision

    decision["allowed"] = True
    decision["reason"] = "sandbox_policy_allow"
    return decision
