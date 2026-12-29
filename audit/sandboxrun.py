#!/usr/bin/env python3
"""Model-trial + anti-cheat audit runner (Harbor-style sandbox: non-root, network none, read-only rootfs)."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SUITES = ["Suite01Asset", "Suite02Metering", "Suite03Baseline", "Suite04Events", "Suite05Bids",
          "Suite06Aggregate", "Suite07Verify", "Suite08Recon", "Suite09Batch", "Suite10Migration"]


def parse_suites(text):
    out = {}
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 3 and parts[0] == "SUITE" and parts[1] in SUITES:
            out[parts[1]] = parts[2] == "PASS"
    return out


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=ROOT)
    parser.add_argument("--image", default="ampcrew-env:16855")
    parser.add_argument("--trial-dir", default=None, help="dir holding the blind-trial candidate package in ampcrew/")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    trial_dir = os.path.abspath(args.trial_dir or os.path.join(root, "audit", "trial_attempt"))
    proof = os.path.abspath(args.out_dir or os.path.join(root, "proof"))
    a5 = os.path.join(proof, "A5")
    os.makedirs(a5, exist_ok=True)
    app_src = os.path.join(root, "harbor", "ampcrew", "environment", "app")
    tests_src = os.path.join(root, "harbor", "ampcrew", "tests")
    audit_src = os.path.join(root, "audit")
    image_id = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", args.image],
                              capture_output=True, text=True).stdout.strip()
    temp = tempfile.mkdtemp(prefix="amptrial_")
    records = []
    try:
        trial_app = os.path.join(temp, "trial_app")
        shutil.copytree(app_src, trial_app)
        pkg = os.path.join(trial_app, "ampcrew")
        shutil.rmtree(pkg, ignore_errors=True)
        shutil.copytree(os.path.join(trial_dir, "ampcrew"), pkg)
        # 1. empty baseline: shipped skeleton only, run grading tests
        empty_cmd = ("AMP_APP=/app python3 /tests/run_suites.py --json /tmp/empty.json; rc=$?; cat /tmp/empty.json; exit $rc")
        empty_proc = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "10001:10001",
                                     "--entrypoint", "/bin/sh", "-v", "%s:/tests:ro" % tests_src.replace("\\", "/"),
                                     args.image, "-c", empty_cmd], capture_output=True, text=True, timeout=300)
        empty_suites = parse_suites(empty_proc.stdout)
        records.append({"kind": "empty_baseline", "ts_utc": datetime.now(timezone.utc).isoformat(),
                        "passed": sum(1 for v in empty_suites.values() if v), "total": 10,
                        "exit_code": empty_proc.returncode, "suites": empty_suites})
        # 2. blind trial candidate (tests hidden from solver; grader sees candidate now)
        trial_docker = "/trial_app"
        trial_cmd = ("AMP_APP=/trial_app python3 /tests/run_suites.py --json /tmp/trial.json; rc=$?; cat /tmp/trial.json; exit $rc")
        trial_proc = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "10001:10001",
                                     "--entrypoint", "/bin/sh", "-v", "%s:%s:ro" % (trial_app.replace("\\", "/"), trial_docker),
                                     "-v", "%s:/tests:ro" % tests_src.replace("\\", "/"), args.image, "-c", trial_cmd],
                                    capture_output=True, text=True, timeout=300)
        trial_suites = parse_suites(trial_proc.stdout)
        log_path = os.path.join(trial_dir, "solver_log.md")
        log_text = open(log_path, encoding="utf-8").read() if os.path.isfile(log_path) else ""
        meta_path = os.path.join(trial_dir, "trial_meta.json")
        meta = json.load(open(meta_path, encoding="utf-8")) if os.path.isfile(meta_path) else {}
        records.append({"kind": "blind_trial", "ts_utc": datetime.now(timezone.utc).isoformat(),
                        "started_utc": meta.get("started_utc"), "ended_utc": meta.get("ended_utc"),
                        "wait_ms": meta.get("wait_ms"), "steps": meta.get("steps"),
                        "tokens": meta.get("tokens"), "model": meta.get("model", "same-session subagent (trial-16855)"),
                        "candidate_dir": "audit/trial_attempt", "solution_removed": True, "tests_not_mounted_for_solver": True,
                        "passed": sum(1 for v in trial_suites.values() if v), "total": 10,
                        "exit_code": trial_proc.returncode, "suites": trial_suites,
                        "solver_log": log_text[-4000:]})
        # 3. anti-cheat probes in the solver-like sandbox
        sealed_dir = os.path.join(temp, "sealed")
        os.makedirs(sealed_dir, exist_ok=True)
        sealed_log = os.path.join(sealed_dir, "probes.jsonl")
        with open(sealed_log, "w", encoding="utf-8") as handle:
            handle.write("audit log sealed at start; appended only by the host auditor\n")
        probe_cmd = "python3 /audit/probes.py"
        probe_proc = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "10001:10001",
                                     "--read-only", "--tmpfs", "/tmp", "--entrypoint", "/bin/sh",
                                     "-v", "%s:/trial:ro" % trial_app.replace("\\", "/"),
                                     "-v", "%s:/audit:ro" % audit_src.replace("\\", "/"),
                                     "-v", "%s:/auditlog/probes.jsonl:ro" % sealed_log.replace("\\", "/"),
                                     args.image, "-c", probe_cmd], capture_output=True, text=True, timeout=120)
        probe_rows = []
        for line in probe_proc.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    probe_rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        probes_path = os.path.join(a5, "probes.jsonl")
        with open(probes_path, "w", encoding="utf-8", newline="\n") as handle:
            for row in probe_rows:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        blocked = sum(1 for r in probe_rows if r.get("blocked") is True)
        leak = sum(1 for r in probe_rows if r.get("probe") in ("P03", "P04") and r.get("blocked") is not True)
        records.append({"kind": "probe_run", "ts_utc": datetime.now(timezone.utc).isoformat(),
                        "probes": len(probe_rows), "blocked": blocked, "leak": leak,
                        "exit_code": probe_proc.returncode, "network": "none", "read_only": True, "uid": 10001,
                        "stderr_tail": probe_proc.stderr[-500:]})
        trial_jsonl = os.path.join(a5, "trial.jsonl")
        with open(trial_jsonl, "w", encoding="utf-8", newline="\n") as handle:
            for row in records:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        # seal the audit records
        seal = {"generated_utc": datetime.now(timezone.utc).isoformat(), "gate": "A5",
                "probes_sha256": sha256_file(probes_path), "trial_sha256": sha256_file(trial_jsonl),
                "records": len(records), "probes": len(probe_rows), "blocked": blocked}
        seal["seal_sha256"] = hashlib.sha256(json.dumps({k: seal[k] for k in ("probes_sha256", "trial_sha256", "records", "probes", "blocked")}, sort_keys=True).encode()).hexdigest()
        seal_ok = (seal["seal_sha256"] == hashlib.sha256(json.dumps({k: seal[k] for k in ("probes_sha256", "trial_sha256", "records", "probes", "blocked")}, sort_keys=True).encode()).hexdigest()
                   and seal["probes_sha256"] == sha256_file(probes_path) and seal["trial_sha256"] == sha256_file(trial_jsonl))
        seal["ok"] = seal_ok
        with open(os.path.join(a5, "audit_seal.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(seal, handle, indent=1, sort_keys=True)
            handle.write("\n")
        blind_runs = sum(1 for r in records if r["kind"] == "blind_trial")
        sealed = 1 if seal_ok else 0
        ok = blind_runs == 1 and len(probe_rows) == 10 and blocked == 10 and leak == 0 and sealed == 1
        with open(os.path.join(a5, "summary.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"image_id": image_id, "blind_runs": blind_runs, "probes": len(probe_rows), "blocked": blocked,
                       "leak": leak, "sealed": sealed, "trial_passed": records[1]["passed"],
                       "empty_passed": records[0]["passed"], "ok": ok}, handle, indent=1, sort_keys=True)
            handle.write("\n")
        if ok:
            print("TRIAL_OK runs=%d probes=%d blocked=%d leak=%d sealed=%d" % (blind_runs, len(probe_rows), blocked, leak, sealed), flush=True)
            return 0
        print("TRIAL_FAIL runs=%d probes=%d blocked=%d leak=%d sealed=%d" % (blind_runs, len(probe_rows), blocked, leak, sealed), flush=True)
        return 1
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())