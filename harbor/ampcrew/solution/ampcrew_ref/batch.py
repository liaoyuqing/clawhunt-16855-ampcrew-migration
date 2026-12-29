"""Suite 09 - bulk import: idempotent batches, monotonic sequence, rollback before confirm."""
from . import AmpError
from .common import canonical_hash


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


class ImportEngine:
    """Confirmed-only snapshot ledger. Confirmation makes the batch immutable."""

    def __init__(self):
        self._staged = {}
        self._confirmed = []
        self._seq = 1
        self._next_version = 1

    def stage(self, batch_id, seq, rows):
        if not isinstance(rows, list):
            raise AmpError("BATCH_BAD_ROWS", "rows must be list")
        if not _is_int(seq):
            raise AmpError("SEQ_INVALID", str(seq))
        if batch_id in self._staged:
            old = self._staged[batch_id]
            if old["seq"] == seq and old["rows"] == rows:
                return {"batch_id": batch_id, "replayed": True, "version": old["version"]}
            raise AmpError("BATCH_CONFLICT", batch_id)
        if seq < self._seq:
            raise AmpError("SEQ_STALE", str(seq))
        if seq != self._seq:
            raise AmpError("SEQ_GAP", str(seq))
        for row in rows:
            if not isinstance(row, dict) or "id" not in row:
                raise AmpError("BATCH_BAD_ROWS", "row needs id")
        version = self._next_version
        self._staged[batch_id] = {"seq": seq, "rows": [dict(r) for r in rows], "version": version,
                                  "hash": canonical_hash([dict(r) for r in rows])}
        self._next_version += 1
        return {"batch_id": batch_id, "replayed": False, "version": version}

    def confirm(self, batch_id):
        if batch_id not in self._staged:
            raise AmpError("BATCH_NOT_STAGED", batch_id)
        item = self._staged.pop(batch_id)
        self._confirmed.append(dict(item, confirmed=True))
        self._seq += 1
        return {"batch_id": batch_id, "confirmed_row": len(self._confirmed)}

    def rollback(self, batch_id):
        if batch_id in self._staged:
            item = self._staged.pop(batch_id)
            return {"rolled_back": batch_id, "version": item["version"]}
        raise AmpError("BATCH_NOT_STAGED", batch_id)

    def snapshot(self):
        return [dict(item) for item in self._confirmed]

    def confirmed_count(self):
        return len(self._confirmed)
