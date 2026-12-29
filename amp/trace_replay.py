#!/usr/bin/env python3
"""Run the 10 milestone checks twice and record UTC time, wait ms, tokens (0) and artifact hashes per step."""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))


def prepare_app(root):
    work = tempfile.mkdtemp(prefix="amptrace_")
    app = os.path.join(work, "app")
    shutil.copytree(os.path.join(root, "harbor", "ampcrew", "environment", "app"), app)
    pkg = os.path.join(app, "ampcrew")
    if os.path.isdir(pkg):
        shutil.rmtree(pkg)
    shutil.copytree(os.path.join(root, "harbor", "ampcrew", "solution", "ampcrew_ref"), pkg)
    return work, app


def topo(nodes, edges):
    indeg = {n["id"]: 0 for n in nodes}
    adj = {n["id"]: [] for n in nodes}
    for src, dst in edges:
        adj[src].append(dst)
        indeg[dst] += 1
    ready = sorted(nid for nid in indeg if indeg[nid] == 0)
    order = []
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
        ready.sort()
    return order


def run_pass(root, nodes, order):
    work, app = prepare_app(root)
    rows = []
    try:
        env = dict(os.environ)
        env["AMP_APP"] = app
        env["AMP_ROOT"] = root
        env["PYTHONPATH"] = app + os.pathsep + os.path.join(app, "tools")
        for seq, nid in enumerate(order, start=1):
            node = nodes[nid]
            ts = datetime.now(timezone.utc).isoformat()
            t0 = time.perf_counter()
            proc = subprocess.run(shlex.split(node["verify"]), cwd=root, env=env, capture_output=True,
                                  text=True, timeout=120)
            wait_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            evidence_path = os.path.join(root, node["evidence"])
            with open(evidence_path, "rb") as handle:
                artifact_sha256 = hashlib.sha256(handle.read()).hexdigest()
            rows.append({"seq": seq, "node": nid, "verify": node["verify"], "ts_utc": ts,
                         "wait_ms": wait_ms, "duration_ms": wait_ms, "tokens": 0, "exit_code": proc.returncode,
                         "stdout_first_line": proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else "",
                         "artifact": node["evidence"], "artifact_sha256": artifact_sha256})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    with open(os.path.join(root, "plan", "dag.json"), encoding="utf-8") as handle:
        dag = json.load(handle)
    nodes = {n["id"]: n for n in dag["nodes"]}
    order = topo(dag["nodes"], [tuple(e) for e in dag["edges"]])
    first = run_pass(root, nodes, order)
    second = run_pass(root, nodes, order)
    with open(os.path.join(root, "plan", "trace.jsonl"), "w", encoding="utf-8", newline="\n") as handle:
        for row in first:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    first_hashes = {r["node"]: r["artifact_sha256"] for r in first}
    second_hashes = {r["node"]: r["artifact_sha256"] for r in second}
    equal = first_hashes == second_hashes and len(order) == 10
    all_ok = all(r["exit_code"] == 0 for r in first) and all(r["exit_code"] == 0 for r in second)
    summary = {"gate": "A4-trace", "order": order, "steps": len(first), "all_exit_zero": all_ok,
               "replay_equals": equal, "tokens_per_step": 0,
               "first_pass_hashes": first_hashes, "second_pass_hashes": second_hashes,
               "wait_ms_total_first": round(sum(r["wait_ms"] for r in first), 2),
               "wait_ms_total_second": round(sum(r["wait_ms"] for r in second), 2),
               "records_path": "plan/trace.jsonl", "ok": equal and all_ok}
    with open(os.path.join(root, "proof", "A4", "trace_replay.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, indent=1, sort_keys=True)
        handle.write("\n")
    if equal and all_ok:
        print("TRACE_OK steps=%d replay_equals=1 tokens=0" % len(first), flush=True)
        return 0
    print("TRACE_FAIL steps=%d replay_equals=%s all_exit_zero=%s" % (len(first), equal, all_ok), flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
