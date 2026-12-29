"""Bulk import engine with idempotent staging, confirm and rollback."""
import copy

from . import AmpError
from .common import is_int


class ImportEngine:
    def __init__(self):
        self._seq = 1
        self._version = 0
        self._staged = {}
        self._confirmed = {}

    def stage(self, batch_id, seq, rows):
        if not isinstance(rows, list) or any(
                not isinstance(row, dict) or "id" not in row for row in rows):
            raise AmpError("BATCH_BAD_ROWS")
        if not is_int(seq):
            raise AmpError("SEQ_INVALID", str(seq))
        if batch_id in self._staged:
            entry = self._staged[batch_id]
            if entry["seq"] == seq and entry["rows"] == rows:
                return {"batch_id": batch_id, "replayed": True, "version": entry["version"]}
            raise AmpError("BATCH_CONFLICT", str(batch_id))
        if batch_id in self._confirmed:
            raise AmpError("BATCH_CONFLICT", str(batch_id))
        if seq < self._seq:
            raise AmpError("SEQ_STALE", "%s < %s" % (seq, self._seq))
        if seq != self._seq:
            raise AmpError("SEQ_GAP", "expected %s got %s" % (self._seq, seq))
        self._version += 1
        self._staged[batch_id] = {"seq": seq, "rows": copy.deepcopy(rows),
                                  "version": self._version}
        return {"batch_id": batch_id, "replayed": False, "version": self._version}

    def confirm(self, batch_id):
        if batch_id not in self._staged:
            raise AmpError("BATCH_NOT_STAGED", str(batch_id))
        entry = self._staged.pop(batch_id)
        self._seq += 1
        self._confirmed[batch_id] = entry
        return {"batch_id": batch_id, "confirmed": True}

    def rollback(self, batch_id):
        if batch_id not in self._staged:
            raise AmpError("BATCH_NOT_STAGED", str(batch_id))
        self._staged.pop(batch_id)
        return {"batch_id": batch_id, "rolled_back": True}

    def snapshot(self):
        return {"seq": self._seq, "version": self._version,
                "staged": sorted(self._staged),
                "confirmed": sorted(self._confirmed)}

    def confirmed_count(self):
        return len(self._confirmed)
