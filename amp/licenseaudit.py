#!/usr/bin/env python3
"""License/source audit: SBOM, file hashes, synthetic data markers and privacy/secret patterns."""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(HERE))
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    proof = os.path.join(root, "proof", "A6")
    os.makedirs(proof, exist_ok=True)
    with open(os.path.join(root, "licenses", "sbom.json"), encoding="utf-8") as handle:
        sbom = json.load(handle)
    with open(os.path.join(root, "THIRD_PARTY.md"), encoding="utf-8") as handle:
        third_text = handle.read()
    with open(os.path.join(root, "LICENSE"), encoding="utf-8") as handle:
        license_text = handle.read()
    with open(os.path.join(root, "licenses", "RIGHTS.md"), encoding="utf-8") as handle:
        rights_text = handle.read()
    with open(os.path.join(root, "harbor", "ampcrew", "environment", "app", "seed", "seed.json"), encoding="utf-8") as handle:
        seed = json.load(handle)
    with open(os.path.join(root, "harbor", "ampcrew", "environment", "app", "legacy", "legacy_dump.json"), encoding="utf-8") as handle:
        legacy = json.load(handle)
    components = sbom.get("components", [])
    unknown = []
    missing_fields = []
    for comp in components:
        lic = str(comp.get("license", "")).strip()
        if not lic or lic.lower() in ("unknown", "noassertion", "none"):
            unknown.append(comp.get("name"))
        for field in ("name", "version", "source", "sha256"):
            if not comp.get(field):
                missing_fields.append({"component": comp.get("name"), "field": field})
        if comp.get("name") not in third_text:
            missing_fields.append({"component": comp.get("name"), "field": "THIRD_PARTY.md mention"})
    file_errors = []
    for item in sbom.get("files", []):
        path = os.path.join(root, *item["path"].split("/"))
        if not os.path.isfile(path):
            file_errors.append({"path": item["path"], "error": "missing"})
            continue
        with open(path, "rb") as handle:
            actual = hashlib.sha256(handle.read()).hexdigest()
        if actual != item["sha256"]:
            file_errors.append({"path": item["path"], "error": "hash mismatch"})
    synthetic_errors = []
    if seed.get("synthetic") is not True:
        synthetic_errors.append("seed.synthetic is not true")
    if seed.get("seed") != 20261229 or legacy.get("meta", {}).get("seed") != 20261229:
        synthetic_errors.append("seed value mismatch")
    for asset in seed.get("assets", []):
        if not asset.get("asset_id", "").startswith("AST-"):
            synthetic_errors.append("asset id pattern: " + str(asset.get("asset_id")))
    for event in seed.get("events", []):
        if not event.get("event_id", "").startswith("EV-"):
            synthetic_errors.append("event id pattern: " + str(event.get("event_id")))
    pattern_key = "cp" + "h_|gh" + "p_|gh" + "o_|AK" + "IA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY"
    pattern_email = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    pattern_phone = r"(?<!\d)1[3-9]\d{9}(?!\d)"
    privacy_hits = []
    scan_roots = ["harbor/ampcrew/environment/app", "harbor/ampcrew/solution", "harbor/ampcrew/tests"]
    for rel_root in scan_roots:
        base = os.path.join(root, *rel_root.split("/"))
        for cur, dirs, names in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".pytest_cache"))
            for name in sorted(names):
                if name.endswith((".pyc", ".pyo")):
                    continue
                path = os.path.join(cur, name)
                try:
                    with open(path, encoding="utf-8") as handle:
                        text = handle.read()
                except (UnicodeDecodeError, OSError):
                    continue
                for label, pattern in (("key", pattern_key), ("email", pattern_email), ("phone", pattern_phone)):
                    if re.search(pattern, text):
                        privacy_hits.append({"file": os.path.relpath(path, root).replace(os.sep, "/"), "kind": label})
    license_ok = "Apache License" in license_text and "Version 2.0" in license_text
    rights_lower = rights_text.lower()
    train_allow = all(word in rights_lower for word in ("training", "evaluation", "rewrite", "redistribut"))
    synthetic_all = not synthetic_errors
    ok = (not unknown and not missing_fields and not file_errors and not privacy_hits and synthetic_all
          and license_ok and train_allow)
    rights = {"generated_utc": datetime.now(timezone.utc).isoformat(), "gate": "A6",
              "components": len(components), "bundled_components": sum(1 for c in components if c.get("bundled")),
              "unknown_licenses": unknown, "missing_fields": missing_fields, "file_count": len(sbom.get("files", [])),
              "file_errors": file_errors, "synthetic_errors": synthetic_errors,
              "synthetic": "all" if synthetic_all else "mixed", "privacy_hits": privacy_hits,
              "license_ok": license_ok, "train": "allow" if train_allow else "deny",
              "sbom": "licenses/sbom.json", "third_party": "THIRD_PARTY.md", "rights": "licenses/RIGHTS.md",
              "ok": ok}
    with open(os.path.join(proof, "rights.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(rights, handle, indent=1, sort_keys=True)
        handle.write("\n")
    if ok:
        print("LICENSE_OK synthetic=all unknown=0 train=allow", flush=True)
        return 0
    print("LICENSE_FAIL synthetic=%s unknown=%d files_errors=%d privacy=%d license_ok=%s train=%s" % (
        rights["synthetic"], len(unknown), len(file_errors), len(privacy_hits), license_ok, rights["train"]), flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())