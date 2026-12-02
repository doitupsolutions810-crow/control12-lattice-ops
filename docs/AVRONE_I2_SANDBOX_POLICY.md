# AVRONE-I2 sandbox policy

`control-plane/avrone-i2-sandbox-policy.json` defines a separate, versioned
least-privilege profile. It does not modify the existing CONTROL12 v5 release
planner or existing agent capability profile.

The helper `avrone_i2_sandbox_policy.py` evaluates role/capability pairs with
default-deny semantics. Production/staging deployment, secret access, policy
mutation, purchases, account changes, host Docker socket access, direct
internet egress, and sandbox escape are prohibited.

Network-enabled research workers must use the two explicitly configured HTTPS
gateways. This helper checks the destination origin; the actual gateway must
also enforce DNS/IP resolution controls, redirect checks, destination allowlists,
response-size limits, and SSRF defenses. A policy decision is not a network
firewall.

Run the policy tests with the repository's configured pytest workflow:

```bash
python -m pytest tests/test_avrone_i2_sandbox_policy.py -q
```

The policy is intended for sandbox task admission only. It is not a substitute
for the runtime's filesystem, container/microVM, egress firewall, identity, or
secret-management controls.
