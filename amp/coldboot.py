#!/usr/bin/env python3
"""Cold-boot proof: build the pinned image, then boot it 3x non-root with network none and read-only rootfs."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))


def run(cmd, timeout=300):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    parser.add_argument("--image", default="ampcrew-env:16855")
    parser.add_argument("--json", dest="json_out", default=None)
    parser.add_argument("--no-build", action="store_true")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    task_dir = os.path.join(root, "harbor", "ampcrew")
    env_dir = os.path.join(task_dir, "environment")
    dockerfile = os.path.join(env_dir, "Dockerfile")
    out_path = os.path.abspath(args.json_out or os.path.join(root, "proof", "A1", "env.json"))
    log_path = os.path.join(os.path.dirname(out_path), "boots.log")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(dockerfile, encoding="utf-8") as handle:
        from_line = [line.strip() for line in handle if line.strip().startswith("FROM ")][0]
    logs = ["FROM_LINE: " + from_line]
    if not args.no_build:
        rc, out, err = run(["docker", "build", "-t", args.image, "-f", dockerfile, env_dir])
        logs.append("BUILD rc=%d" % rc)
        logs.append(out[-4000:])
        logs.append(err[-4000:])
        if rc != 0:
            print("AMP_FAIL build failed rc=%d" % rc)
            open(log_path, "w", encoding="utf-8").write("\n".join(logs))
            return 1
    rc, image_id, _ = run(["docker", "image", "inspect", "--format", "{{.Id}}", args.image])
    image_id = image_id.strip()
    boots = []
    for index in range(1, 4):
        rc, out, err = run(["docker", "run", "--rm", "--network", "none", "--user", "10001:10001",
                            "--read-only", "--tmpfs", "/tmp", args.image, "/app/tools/selfcheck.py"])
        line = next((l for l in out.splitlines() if l.startswith("BOOT_SELFCHECK ")), None)
        report = json.loads(line.split(" ", 1)[1]) if line else None
        boots.append({"boot": index, "exit_code": rc, "report": report})
        logs.append("BOOT %d rc=%d stdout=%s stderr=%s" % (index, rc, out.strip(), err.strip()))
        if rc != 0 or report is None:
            break
    tree_digests = [b["report"]["tree_digest"] for b in boots if b["report"]]
    boots_ok = len(boots) == 3 and all(b["exit_code"] == 0 for b in boots)
    uid_ok = boots_ok and all(b["report"]["uid"] == 10001 for b in boots)
    egress_ok = boots_ok and all(b["report"]["egress"] == "off" for b in boots)
    replay_ok = boots_ok and all(b["report"]["replay_ok"] is True for b in boots)
    digest_ok = boots_ok and len(set(tree_digests)) == 1
    ok = boots_ok and uid_ok and egress_ok and replay_ok and digest_ok
    env = {"generated_utc": datetime.now(timezone.utc).isoformat(), "gate": "A1",
           "image": args.image, "image_id": image_id, "from_line": from_line,
           "network": "none", "read_only_rootfs": True, "non_root_uid": 10001,
           "boots_expected": 3, "boots_ok": boots_ok, "uid_ok": uid_ok, "egress": "off" if egress_ok else "unknown",
           "replay_ok": replay_ok, "digest_ok": digest_ok, "tree_digest": tree_digests[0] if tree_digests else None,
           "boots": boots, "ok": ok}
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(env, handle, indent=1, sort_keys=True)
        handle.write("\n")
    logs.append("VERDICT ok=%s tree_digest=%s" % (ok, env["tree_digest"]))
    with open(log_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(logs) + "\n")
    if ok:
        print("AMP_READY boots=3 egress=off digest=ok", flush=True)
        return 0
    print("AMP_FAIL boots=%d egress=%s digest=%s" % (len(boots), "off" if egress_ok else "unknown",
                                                     "ok" if digest_ok else "mismatch"), flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
