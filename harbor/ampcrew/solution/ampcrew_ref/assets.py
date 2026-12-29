"""Suite 01 - resource dossier: frozen asset versions, append-only."""
from . import AmpError
from .common import canonical_hash

RESOURCE_TYPES = ("solar", "storage", "ev_charger", "flex_load")
REQUIRED_FIELDS = ("asset_id", "account_id", "meter_no", "resource_type", "rated_kw", "version")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


class AssetBook:
    """Versioned asset registry. Records are append-only: old versions never change."""

    def __init__(self, accounts=None):
        self._accounts = set(accounts or [])
        self._records = []
        self._by_id = {}

    def _check(self, record):
        if not isinstance(record, dict):
            raise AmpError("ASSET_INVALID", "record must be a dict")
        for field in REQUIRED_FIELDS:
            if field not in record:
                raise AmpError("ASSET_INVALID", "missing " + field)
        if record["resource_type"] not in RESOURCE_TYPES:
            raise AmpError("ASSET_UNKNOWN_TYPE", str(record["resource_type"]))
        if self._accounts and record["account_id"] not in self._accounts:
            raise AmpError("ASSET_UNKNOWN_ACCOUNT", str(record["account_id"]))
        if not _is_int(record["rated_kw"]) or record["rated_kw"] <= 0:
            raise AmpError("ASSET_INVALID", "rated_kw must be a positive int")
        if not _is_int(record["version"]) or record["version"] < 1:
            raise AmpError("ASSET_INVALID", "version must be a positive int")

    def append(self, record):
        self._check(record)
        asset_id = record["asset_id"]
        history = self._by_id.get(asset_id, [])
        existing = [r for r in history if r["version"] == record["version"]]
        if existing:
            raise AmpError("ASSET_DUPLICATE", "%s:v%s" % (asset_id, record["version"]))
        expected = history[-1]["version"] + 1 if history else 1
        if record["version"] != expected:
            raise AmpError("ASSET_VERSION_GAP", "%s:v%s" % (asset_id, record["version"]))
        stored = dict(record)
        self._records.append(stored)
        self._by_id.setdefault(asset_id, []).append(stored)
        return dict(stored)

    def get(self, asset_id, version=None):
        history = self._by_id.get(asset_id, [])
        if not history:
            raise AmpError("ASSET_NOT_FOUND", str(asset_id))
        if version is None:
            return dict(history[-1])
        for record in history:
            if record["version"] == version:
                return dict(record)
        raise AmpError("ASSET_NOT_FOUND", "%s:v%s" % (asset_id, version))

    def history(self, asset_id):
        return [dict(r) for r in self._by_id.get(asset_id, [])]

    def count(self):
        return len(self._records)

    def freeze_digest(self):
        ordered = sorted(self._records, key=lambda r: (r["asset_id"], r["version"]))
        return canonical_hash(ordered)
