#!/usr/bin/env python3
"""Milestone check m02_asset (deterministic; writes proof/A4/checks/m02_asset.json)."""
import json
import os
import sys

APP = os.environ.get("AMP_APP")
ROOT = os.environ.get("AMP_ROOT", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if not APP:
    raise SystemExit("AMP_APP is required (workspace with the candidate package)")
if APP not in sys.path:
    sys.path.insert(0, APP)
sys.path.insert(0, os.path.join(APP, "tools"))
EVID = os.path.join(ROOT, "proof", "A4", "checks")


def save(payload):
    os.makedirs(EVID, exist_ok=True)
    with open(os.path.join(EVID, "m02_asset.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew import AmpError
from ampcrew.assets import AssetBook

seed = load(os.path.join("seed", "seed.json"))
book = AssetBook(accounts=seed["accounts"])
for rec in seed["assets"]:
    book.append(rec)
ok = (book.count() == len(seed["assets"]) and book.get("AST-001")["rated_kw"] == 120
      and book.get("AST-001")["version"] == 1 and len(book.history("AST-003")) == 2)
try:
    book.append(dict(seed["assets"][0], version=1))
    dup_ok = False
except AmpError as exc:
    dup_ok = exc.code == "ASSET_DUPLICATE"
save({"ok": ok and dup_ok, "count": book.count(), "assets": len(seed["assets"]), "dup_ok": dup_ok,
      "digest": book.freeze_digest()[:16]})
print("M02_OK count=%d dup_ok=%s" % (book.count(), dup_ok))
raise SystemExit(0 if (ok and dup_ok) else 1)