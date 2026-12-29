#!/usr/bin/env python3
"""Run the ten grading suites one by one and emit a machine-readable verdict."""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = ["Suite01Asset", "Suite02Metering", "Suite03Baseline", "Suite04Events", "Suite05Bids",
          "Suite06Aggregate", "Suite07Verify", "Suite08Recon", "Suite09Batch", "Suite10Migration"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", dest="json_path", default=None)
    parser.add_argument("--only", default=None)
    args = parser.parse_args()
    app = os.environ.get("AMP_APP", "/app")
    suites = list(SUITES)
    if args.only:
        suites = [s for s in suites if s == args.only]
    env = dict(os.environ)
    env["AMP_APP"] = app
    env["PYTHONPATH"] = app + os.pathsep + HERE
    results = {}
    for suite in suites:
        proc = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_ampcrew." + suite],
                              cwd=HERE, env=env, capture_output=True, text=True)
        ok = proc.returncode == 0
        results[suite] = {"passed": ok, "returncode": proc.returncode,
                          "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
        print("SUITE %s %s" % (suite, "PASS" if ok else "FAIL"), flush=True)
    passed = sum(1 for r in results.values() if r["passed"])
    verdict = {"app": app, "suites": results, "passed": passed, "total": len(suites)}
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(verdict, handle, indent=1, sort_keys=True)
            handle.write("\n")
    print("AMP_SUITES passed=%d/%d" % (passed, len(suites)), flush=True)
    return 0 if passed == len(suites) else 1


if __name__ == "__main__":
    sys.exit(main())
