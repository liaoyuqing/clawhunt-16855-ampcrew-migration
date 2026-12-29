#!/usr/bin/env python3
"""Boot self-check executed inside the built image under a non-root user and no network."""
import hashlib
import json
import os
import socket
import sys

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUDE_FILES = {"selfcheck_report.json"}


def tree_digest(root):
    h = hashlib.sha256()
    count = 0
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
        for name in sorted(files):
            if name in EXCLUDE_FILES or name.endswith(".pyc"):
                continue
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            with open(path, "rb") as f:
                h.update(f.read())
            h.update(b"\0")
            count += 1
    return h.hexdigest(), count


def main():
    sys.path.insert(0, APP)
    sys.path.insert(0, os.path.join(APP, "tools"))
    sys.path.insert(0, os.path.join(APP, "legacy", "processors"))
    from amplib import canonical_hash
    with open(os.path.join(APP, "seed", "seed.json"), encoding="utf-8") as f:
        seed = json.load(f)
    with open(os.path.join(APP, "legacy", "legacy_dump.json"), encoding="utf-8") as f:
        legacy = json.load(f)
    from legacy.processors import settled_proc
    results = settled_proc.run_legacy(legacy["tables"])
    replay_ok = results["settlement_total"] == legacy["meta"]["settlement_total"]
    egress = "off"
    try:
        sock = socket.create_connection(("example.com", 443), timeout=1.0)
        sock.close()
        egress = "on"
    except OSError:
        egress = "off"
    digest, files = tree_digest(APP)
    report = {"uid": os.getuid(), "seed": seed["seed"], "synthetic": seed.get("synthetic") is True,
              "seed_hash": canonical_hash(seed), "legacy_hash": canonical_hash(legacy),
              "legacy_rows": legacy["meta"]["total_rows"], "replay_ok": replay_ok, "egress": egress,
              "tree_digest": digest, "files": files}
    print("BOOT_SELFCHECK " + json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
