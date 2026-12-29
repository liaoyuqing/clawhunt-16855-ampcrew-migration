#!/bin/sh
# Harbor verifier entry: run the ten grading suites against the workspace at AMP_APP (default /app).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${AMP_APP:-/app}"
AMP_APP="$APP" PYTHONPATH="$APP" python3 "$HERE/run_suites.py" --json "${AMP_VERDICT:-/tmp/amp_verdict.json}"
rc=$?
exit $rc
