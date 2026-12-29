"""Frozen asset dossiers: append-only versioned asset records."""
import copy

from . import AmpError
from .common import canonical_hash, is_int

RESOURCE_TYPES = ("solar", "storage", "ev_charger", "flex_load")
REQUIRED_FIELDS = ("asset_id", "account_id", "meter_no", "resource_type", "rated_kw", "version")


class AssetBook:
    def __init__(self, accounts=None):
        self._accounts = set(accounts) if accounts is not None else None
        self._records = []
        self._by_key = {}
        self._versions = {}

    def append(self, record):
        if not isinstance(record, dict):
            raise AmpError("ASSET_INVALID", "record must be a dict")
        for field in REQUIRED_FIELDS:
            if field not in record:
                raise AmpError("ASSET_INVALID", "missing field %s" % field)
        if record["resource_type"] not in RESOURCE_TYPES:
            raise AmpError("ASSET_UNKNOWN_TYPE", str(record["resource_type"]))
        if self._accounts is not None and record["account_id"] not in self._accounts:
            raise AmpError("ASSET_UNKNOWN_ACCOUNT", str(record["account_id"]))
        if not is_int(record["rated_kw"]) or record["rated_kw"] <= 0:
            raise AmpError("ASSET_INVALID", "rated_kw must be a positive int")
        if not is_int(record["version"]) or record["version"] < 1:
            raise AmpError("ASSET_INVALID", "version must be an int >= 1")
        asset_id = record["asset_id"]
        version = record["version"]
        existing = self._versions.get(asset_id, [])
        if (asset_id, version) in self._by_key:
            raise AmpError("ASSET_DUPLICATE", "%s v%s" % (asset_id, version))
        expected = (existing[-1]["version"] + 1) if existing else 1
        if version != expected:
            raise AmpError("ASSET_VERSION_GAP", "expected version %s" % expected)
        stored = copy.deepcopy(record)
        self._records.append(stored)
        self._by_key[(asset_id, version)] = stored
        self._versions.setdefault(asset_id, []).append(stored)
        return copy.deepcopy(stored)

    def get(self, asset_id, version=None):
        records = self._versions.get(asset_id)
        if not records:
            raise AmpError("ASSET_NOT_FOUND", str(asset_id))
        if version is None:
            return copy.deepcopy(records[-1])
        for rec in records:
            if rec["version"] == version:
                return copy.deepcopy(rec)
        raise AmpError("ASSET_NOT_FOUND", "%s v%s" % (asset_id, version))

    def history(self, asset_id):
        return [copy.deepcopy(r) for r in self._versions.get(asset_id, [])]

    def count(self):
        return len(self._records)

    def freeze_digest(self):
        ordered = sorted(self._records, key=lambda r: (r["asset_id"], r["version"]))
        return canonical_hash(copy.deepcopy(ordered))
