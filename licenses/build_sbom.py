#!/usr/bin/env python3
"""Regenerate licenses/sbom.json from the current first-party tree and third-party inventory."""
import hashlib
import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE_DIGEST = "sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d"

COMPONENTS = [
    {"name": "python:3.11-slim", "version": "3.11-slim", "license": "Python-2.0+Debian-DFSG",
     "source": "https://hub.docker.com/_/python", "sha256": BASE_DIGEST, "bundled": True, "scope": "base-image"},
    {"name": "Python", "version": "3.11.18", "license": "PSF-2.0", "source": "https://www.python.org/",
     "sha256": "92d7e40ec50be176cb1b790c7568b7e08cd862137b5aa69f1413ba1967886b79", "bundled": True, "scope": "base-image-runtime"},
    {"name": "SQLite", "version": "3.40.1", "license": "Public-Domain", "source": "https://www.sqlite.org/",
     "sha256": "317d80bf5d592f98a71e14d2330591d6a339f631f37c5977835af748a1f26715", "bundled": True, "scope": "base-image-runtime"},
    {"name": "Debian GNU/Linux", "version": "13-trixie-slim", "license": "Debian-DFSG", "source": "https://www.debian.org/legal/licenses/",
     "sha256": BASE_DIGEST, "bundled": True, "scope": "base-image-os"},
    {"name": "MySQL 5.7", "version": "5.7", "license": "GPL-2.0", "source": "https://dev.mysql.com/doc/refman/5.7/en/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "RabbitMQ", "version": "3.x", "license": "MPL-2.0", "source": "https://www.rabbitmq.com/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "FastAPI", "version": "0.x", "license": "MIT", "source": "https://fastapi.tiangolo.com/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "PostgreSQL 18", "version": "18", "license": "PostgreSQL", "source": "https://www.postgresql.org/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "TimescaleDB", "version": "2.x", "license": "Apache-2.0", "source": "https://www.timescale.com/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "Apache Kafka 3.7", "version": "3.7", "license": "Apache-2.0", "source": "https://kafka.apache.org/",
     "sha256": "not-bundled", "bundled": False, "scope": "design-reference"},
    {"name": "ampcrew-benchmark", "version": "1.0.0", "license": "Apache-2.0",
     "source": "first-party-repository", "sha256": "per-file", "bundled": True, "scope": "first-party"},
]

SCAN_ROOTS = ["harbor/ampcrew/environment/app", "harbor/ampcrew/solution", "harbor/ampcrew/tests"]


def main():
    files = []
    for rel_root in SCAN_ROOTS:
        base = os.path.join(ROOT, *rel_root.split("/"))
        for cur, dirs, names in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".pytest_cache"))
            for name in sorted(names):
                if name.endswith(".pyc") or name.endswith(".pyo"):
                    continue
                path = os.path.join(cur, name)
                rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
                with open(path, "rb") as handle:
                    data = handle.read()
                files.append({"path": rel, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    files.sort(key=lambda f: f["path"])
    sbom = {"format": "AMPCREW-SBOM-1.0", "generated_utc": datetime.now(timezone.utc).isoformat(),
            "project": {"name": "ampcrew-benchmark", "version": "1.0.0", "license": "Apache-2.0",
                        "spdx": "Apache-2.0", "seed": 20261229},
            "components": COMPONENTS, "files": files, "file_count": len(files)}
    with open(os.path.join(HERE, "sbom.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(sbom, handle, indent=1, sort_keys=True)
        handle.write("\n")
    print("SBOM_OK files=%d components=%d" % (len(files), len(COMPONENTS)))


if __name__ == "__main__":
    main()