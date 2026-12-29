#!/usr/bin/env python3
"""Validate plan/dag.json (10 stations, acyclic) and actually execute every station check."""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict, deque
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIRED = ["legacy-freeze", "asset", "metering", "baseline", "events", "aggregate", "verify", "settle", "audit", "cutover"]


def prepare_app(root):
    work = tempfile.mkdtemp(prefix="ampdag_")
    app = os.path.join(work, "app")
    shutil.copytree(os.path.join(root, "harbor", "ampcrew", "environment", "app"), app)
    pkg = os.path.join(app, "ampcrew")
    if os.path.isdir(pkg):
        shutil.rmtree(pkg)
    shutil.copytree(os.path.join(root, "harbor", "ampcrew", "solution", "ampcrew_ref"), pkg)
    return work, app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    with open(os.path.join(root, "plan", "dag.json"), encoding="utf-8") as handle:
        dag = json.load(handle)
    nodes = {n["id"]: n for n in dag["nodes"]}
    problems = []
    if sorted(nodes) != sorted(REQUIRED) or len(dag["nodes"]) != 10:
        problems.append("nodes must be the 10 required station ids")
    adj = defaultdict(list)
    indeg = {nid: 0 for nid in nodes}
    for edge in dag["edges"]:
        src, dst = edge[0], edge[1]
        if src not in nodes or dst not in nodes or src == dst:
            problems.append("bad edge %s->%s" % (src, dst))
            continue
        adj[src].append(dst)
        indeg[dst] += 1
    queue = deque(sorted(nid for nid in nodes if indeg[nid] == 0))
    order = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    cycles = len(nodes) - len(order)
    for nid, node in nodes.items():
        for field in ("verify", "pass_line", "evidence", "station", "summary"):
            if not node.get(field):
                problems.append("node %s missing %s" % (nid, field))
    longest = {}
    for nid in order:
        best = []
        for src in nodes:
            if nid in adj[src] and src in longest and len(longest[src]) > len(best):
                best = longest[src]
        longest[nid] = best + [nid]
    chain = max(longest.values(), key=len) if longest else []
    work, app = prepare_app(root)
    checks = []
    try:
        env = dict(os.environ)
        env["AMP_APP"] = app
        env["AMP_ROOT"] = root
        env["PYTHONPATH"] = app + os.pathsep + os.path.join(app, "tools")
        for nid in order:
            node = nodes[nid]
            if not node.get("verify"):
                continue
            proc = subprocess.run(shlex.split(node["verify"]), cwd=root, env=env, capture_output=True,
                                  text=True, timeout=120)
            stdout = proc.stdout.strip()
            passed = proc.returncode == 0 and node["pass_line"] in stdout
            evidence_ok = os.path.isfile(os.path.join(root, node["evidence"]))
            checks.append({"id": nid, "verify": node["verify"], "exit_code": proc.returncode,
                           "pass_line": node["pass_line"], "stdout_tail": stdout.splitlines()[-1] if stdout else "",
                           "evidence": node["evidence"], "evidence_ok": evidence_ok,
                           "passed": passed and evidence_ok, "stderr_tail": proc.stderr[-500:]})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    passed = sum(1 for c in checks if c["passed"])
    ok = not problems and cycles == 0 and len(nodes) == 10 and passed == 10 and len(checks) == 10
    plan = {"generated_utc": datetime.now(timezone.utc).isoformat(), "gate": "A4", "node_count": len(nodes),
            "edge_count": len(dag["edges"]), "cycles": cycles, "edges": dag["edges"],
            "nodes": [{k: n[k] for k in ("id", "station", "summary", "verify", "pass_line", "evidence")} for n in dag["nodes"]],
            "longest_chain": {"length": len(chain), "path": chain}, "checks_total": len(checks),
            "checks_passed": passed, "checks": checks, "problems": problems, "ok": ok}
    for rel in (os.path.join("plan", "plan.json"), os.path.join("proof", "A4", "plan.json")):
        with open(os.path.join(root, rel), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(plan, handle, indent=1, sort_keys=True)
            handle.write("\n")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(plan, handle, indent=1, sort_keys=True)
            handle.write("\n")
    if ok:
        print("MAP_OK nodes=%d checks=%d/%d cycles=0" % (len(nodes), passed, len(checks)), flush=True)
        return 0
    print("MAP_FAIL nodes=%d checks=%d/%d cycles=%d problems=%d" % (len(nodes), passed, len(checks), cycles, len(problems)), flush=True)
    for check in checks:
        if not check["passed"]:
            print("  FAILED", check["id"], "rc=%s" % check["exit_code"], check["stderr_tail"], flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())