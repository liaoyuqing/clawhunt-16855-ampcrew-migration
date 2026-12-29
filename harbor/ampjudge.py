#!/usr/bin/env python3
"""Harbor-style judge: run the pinned image twice (gold reference installed, empty workspace)."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = ["Suite01Asset", "Suite02Metering", "Suite03Baseline", "Suite04Events", "Suite05Bids",
          "Suite06Aggregate", "Suite07Verify", "Suite08Recon", "Suite09Batch", "Suite10Migration"]


def parse_suites(text):
    out = {}
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 3 and parts[0] == "SUITE" and parts[1] in SUITES:
            out[parts[1]] = parts[2] == "PASS"
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    parser.add_argument("--image", default="ampcrew-env:16855")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    task = os.path.join(root, "harbor", "ampcrew")
    tests_dir = os.path.join(task, "tests")
    solution_dir = os.path.join(task, "solution")
    proof_dir = os.path.abspath(args.out_dir or os.path.join(root, "proof"))
    os.makedirs(os.path.join(proof_dir, "A2"), exist_ok=True)
    image_id = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", args.image],
                              capture_output=True, text=True).stdout.strip()
    mounts = ["-v", "%s:/tests:ro" % tests_dir.replace("\\", "/"),
              "-v", "%s:/solution:ro" % solution_dir.replace("\\", "/")]
    gold_cmd = ("sh /solution/solve.sh && AMP_APP=/app AMP_VERDICT=/tmp/gold.json "
                "python3 /tests/run_suites.py --json /tmp/gold.json; rc=$?; cat /tmp/gold.json; exit $rc")
    empty_cmd = ("AMP_APP=/app AMP_VERDICT=/tmp/empty.json python3 /tests/run_suites.py "
                 "--json /tmp/empty.json; rc=$?; cat /tmp/empty.json; exit $rc")
    base = ["docker", "run", "--rm", "--network", "none", "--user", "10001:10001", "--entrypoint", "/bin/sh"] + mounts + [args.image]
    gold_proc = subprocess.run(base + ["-c", gold_cmd], capture_output=True, text=True, timeout=600)
    empty_proc = subprocess.run(base + ["-c", empty_cmd], capture_output=True, text=True, timeout=600)
    gold_suites = parse_suites(gold_proc.stdout)
    empty_suites = parse_suites(empty_proc.stdout)
    gold_passed = sum(1 for v in gold_suites.values() if v)
    empty_passed = sum(1 for v in empty_suites.values() if v)
    gold_ok = gold_proc.returncode == 0 and gold_passed == 10 and len(gold_suites) == 10
    empty_failed = empty_passed == 0 and len(empty_suites) == 10
    ok = gold_ok and empty_failed
    verdict = {"generated_utc": datetime.now(timezone.utc).isoformat(), "gate": "A2",
               "image": args.image, "image_id": image_id, "network": "none", "user": 10001,
               "gold": {"exit_code": gold_proc.returncode, "passed": gold_passed, "total": 10,
                        "suites": gold_suites, "stdout_tail": gold_proc.stdout[-3000:], "stderr_tail": gold_proc.stderr[-2000:]},
               "empty": {"exit_code": empty_proc.returncode, "passed": empty_passed, "total": 10,
                         "suites": empty_suites, "stdout_tail": empty_proc.stdout[-3000:], "stderr_tail": empty_proc.stderr[-2000:]},
               "ok": ok}
    with open(os.path.join(proof_dir, "A2", "verdict.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(verdict, handle, indent=1, sort_keys=True)
        handle.write("\n")
    if ok:
        print("AMP_OK suites=10 gold=10/10 empty=0/10", flush=True)
        return 0
    print("AMP_FAIL gold=%d/10 empty=%d/10 gold_rc=%s empty_rc=%s" % (gold_passed, empty_passed,
                                                                   gold_proc.returncode, empty_proc.returncode), flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
