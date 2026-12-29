#!/bin/sh
# Harbor reference solution: install the AmpCrew reference package into the workspace.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${AMP_APP:-/app}"
rm -rf "$APP/ampcrew"
mkdir -p "$APP/ampcrew"
cp "$HERE"/ampcrew_ref/*.py "$APP/ampcrew/"
AMP_APP="$APP" PYTHONPATH="$APP" python3 -c "import ampcrew.migration, ampcrew.batch, ampcrew.aggregate; print(\"SOLVE_OK reference installed\")"
