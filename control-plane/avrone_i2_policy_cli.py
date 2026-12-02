#!/usr/bin/env python3
"""Evaluate a batch of AVRONE-I2 capability requests against CONTROL12 policy."""
from __future__ import annotations

import json
import sys

from avrone_i2_sandbox_policy import evaluate_sandbox_request


def main() -> int:
    raw = sys.stdin.read(64 * 1024)
    if not raw or len(raw.encode("utf-8")) > 64 * 1024:
        raise SystemExit("policy request is empty or too large")
    request = json.loads(raw)
    if not isinstance(request, dict) or set(request) != {"agent", "capabilities", "environment"}:
        raise SystemExit("policy request fields do not match schema")
    if not isinstance(request["capabilities"], list) or len(request["capabilities"]) > 32:
        raise SystemExit("capabilities must be a list of at most 32 entries")
    decisions = [
        evaluate_sandbox_request(
            request["agent"],
            capability,
            environment=request["environment"]
        )
        for capability in request["capabilities"]
    ]
    result = {
        "schema": "avrone-i2.policy-batch-decision/v1",
        "allowed": all(item["allowed"] for item in decisions),
        "decisions": decisions
    }
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        sys.stderr.write(type(error).__name__ + ": " + str(error)[:512] + "\n")
        raise SystemExit(1)
