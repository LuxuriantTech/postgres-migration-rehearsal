#!/usr/bin/env python3
"""Run the separately versioned PMR-DEMO-20261022-v2 local baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import rehearse_baseline_v1 as runtime

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "runtime-baselines/demo-20261022-v2/baseline.json"
BASELINE_SHA256 = "e317bbab8e8dc8e9db63272990da4094fcf344eda4dc62ebcdc915b3e84f7c39"
BASELINE_VERSION = "PMR-DEMO-20261022-v2"
RESOURCE_PREFIX = "pmr-demo-v2-"


def preflight(*, require_image: bool = True) -> dict:
    return runtime.preflight(
        baseline_path=BASELINE,
        baseline_sha256=BASELINE_SHA256,
        expected_version=BASELINE_VERSION,
        require_image=require_image,
    )


def rehearse(scenario: str) -> dict:
    return runtime.rehearse(
        scenario,
        baseline_path=BASELINE,
        baseline_sha256=BASELINE_SHA256,
        expected_version=BASELINE_VERSION,
        resource_prefix=RESOURCE_PREFIX,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--scenario",
        choices=["small-shop", "empty-ledger", "invalid-negative-amount"],
        default="small-shop",
    )
    mode.add_argument(
        "--before-build",
        action="store_true",
        help="check the source, builder and image store before the image exists",
    )
    mode.add_argument(
        "--preflight-only",
        action="store_true",
        help="verify exact source and runtime identity without creating resources",
    )
    args = parser.parse_args()
    if args.preflight_only or args.before_build:
        baseline = preflight(require_image=not args.before_build)
        result = {
            "preflight": "passed",
            "image_checked": not args.before_build,
            "buildkit_version": baseline["buildkit_version"],
            "baseline": baseline["version"],
            "baseline_image": baseline["image_manifest"],
            "resources_created": False,
        }
    else:
        result = rehearse(args.scenario)
    print(json.dumps(result, sort_keys=True, indent=2))
