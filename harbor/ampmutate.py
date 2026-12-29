#!/usr/bin/env python3
"""Real mutation run for the AmpCrew grading suites.
Each mutant changes one semantic point in the reference package; the targeted suite must fail.
"""
import argparse
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT_SEC = 90


def apply_mutant(ref_dir, mutant):
    path = os.path.join(ref_dir, mutant["file"])
    with open(path, encoding="utf-8") as handle:
        original = handle.read()
    count = original.count(mutant["old"])
    if count != 1:
        return None, original, "old snippet occurs %d times" % count
    mutated = original.replace(mutant["old"], mutant["new"], 1)
    if mutated == original:
        return None, original, "mutation is a no-op"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(mutated)
    diff = "".join(difflib.unified_diff(original.splitlines(True), mutated.splitlines(True),
                                       fromfile="a/" + mutant["file"], tofile="b/" + mutant["file"]))
    return diff, original, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    parser.add_argument("--out-dir", default=None, help="proof directory (default <root>/proof)")
    parser.add_argument("--app-base", default=None)
    parser.add_argument("--tests-dir", default=None)
    parser.add_argument("--mutants", default=os.path.join(HERE, "mutants.json"))
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    app_base = os.path.abspath(args.app_base or os.path.join(root, "harbor", "ampcrew", "environment", "app"))
    tests_dir = os.path.abspath(args.tests_dir or os.path.join(root, "harbor", "ampcrew", "tests"))
    ref_dir = os.path.abspath(os.path.join(root, "harbor", "ampcrew", "solution", "ampcrew_ref"))
    proof_dir = os.path.abspath(args.out_dir or os.path.join(root, "proof"))
    a3 = os.path.join(proof_dir, "A3")
    patches_dir = os.path.join(a3, "patches")
    logs_dir = os.path.join(a3, "logs")
    os.makedirs(patches_dir, exist_ok=True)
    os.makedirs(logs_dir, exist_ok=True)
    with open(args.mutants, encoding="utf-8") as handle:
        mutants = json.load(handle)
    rows = []
    started = datetime.now(timezone.utc).isoformat()
    for mutant in mutants:
        work = tempfile.mkdtemp(prefix="ampmut_")
        try:
            app = os.path.join(work, "app")
            shutil.copytree(app_base, app)
            target_pkg = os.path.join(app, "ampcrew")
            if os.path.isdir(target_pkg):
                shutil.rmtree(target_pkg)
            shutil.copytree(ref_dir, target_pkg)
            t0 = time.time()
            diff, _original, error = apply_mutant(target_pkg, mutant)
            if error:
                rows.append({"id": mutant["id"], "suite": mutant["suite"], "file": mutant["file"],
                             "note": mutant["note"], "status": "invalid", "detail": error, "exit_code": None})
                with open(os.path.join(logs_dir, mutant["id"] + ".log"), "w", encoding="utf-8") as handle:
                    handle.write("INVALID MUTANT: " + error + "\n")
                continue
            env = dict(os.environ)
            env["AMP_APP"] = app
            env["PYTHONPATH"] = app + os.pathsep + tests_dir
            verdict_path = os.path.join(work, "verdict.json")
            status = "caught"
            try:
                proc = subprocess.run([sys.executable, os.path.join(tests_dir, "run_suites.py"),
                                       "--only", mutant["suite"], "--json", verdict_path],
                                      cwd=tests_dir, env=env, capture_output=True, text=True, timeout=TIMEOUT_SEC)
                exit_code = proc.returncode
                if exit_code == 0:
                    status = "escaped"
                output = proc.stdout + proc.stderr
            except subprocess.TimeoutExpired as exc:
                status = "hang"
                exit_code = None
                output = "TIMEOUT after %ss\n%s" % (TIMEOUT_SEC, (exc.stdout or ""))
            elapsed = round(time.time() - t0, 4)
            with open(os.path.join(patches_dir, mutant["id"] + ".patch"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(diff)
            with open(os.path.join(logs_dir, mutant["id"] + ".log"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write("# mutant %s suite=%s file=%s note=%s\n" % (mutant["id"], mutant["suite"], mutant["file"], mutant["note"]))
                handle.write(output)
            rows.append({"id": mutant["id"], "suite": mutant["suite"], "file": mutant["file"],
                         "note": mutant["note"], "status": status, "exit_code": exit_code,
                         "elapsed_sec": elapsed})
            print("MUTANT %s suite=%s status=%s exit=%s" % (mutant["id"], mutant["suite"], status, exit_code), flush=True)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    valid = sum(1 for r in rows if r["status"] in ("caught", "escaped", "hang"))
    caught = sum(1 for r in rows if r["status"] == "caught")
    escaped = sum(1 for r in rows if r["status"] == "escaped")
    hang = sum(1 for r in rows if r["status"] == "hang")
    invalid = sum(1 for r in rows if r["status"] == "invalid")
    summary = {"started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
               "valid": valid, "caught": caught, "escaped": escaped, "hang": hang, "invalid": invalid,
               "mutants": rows}
    with open(os.path.join(a3, "kills.tsv"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("mutant\tsuite\tfile\tstatus\texit_code\telapsed_sec\tnote\n")
        for row in rows:
            handle.write("%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (row["id"], row["suite"], row["file"], row["status"],
                         row.get("exit_code"), row.get("elapsed_sec"), row["note"]))
    with open(os.path.join(a3, "summary.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, indent=1, sort_keys=True)
        handle.write("\n")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(summary, handle, indent=1, sort_keys=True)
            handle.write("\n")
    print("MUTANTS valid=%d caught=%d escaped=%d hang=%d" % (valid, caught, escaped, hang), flush=True)
    return 0 if (invalid == 0 and escaped == 0 and hang == 0 and valid == len(mutants)) else 1


if __name__ == "__main__":
    sys.exit(main())