#!/usr/bin/env bash
# Reproduces every number, table input and figure of Sections 5, 6.1 and 6.2 (Milestone 3), and of the
# contributor, test-update and RQ2 results (Milestone 4).
# Run from the repository root:  ./analysis/run_all.sh [clone_dir]
# Needs git, Python 3.10+ and matplotlib (pip install matplotlib).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
A="$ROOT/analysis"; S="$A/scripts"
CLONES=${1:-"$A/.cache/clones"}; WORK="$A/.cache/git"
DS="$ROOT/refactoring-extraction/datasets"; REL="$ROOT/release-dates"
"$A/export_git_history.sh" "$CLONES" "$WORK"
mkdir -p "$A/data/section5" "$A/data/section6_1_rq1" "$A/data/section6_2_rq2" "$A/data/m4_contributors" "$A/data/m4_tests"
python3 -I "$S/section5_stats.py"   "$DS" "$WORK" "$A/data/section5"        > /dev/null
python3 -I "$S/section5_figures.py" "$A/data/section5"
python3 -I "$S/section5_activity.py" "$DS" "$A/data/section5" > /dev/null
python3 -I "$S/rq1_data.py"         "$DS" "$REL" "$WORK" "$A/data/section6_1_rq1" > /dev/null
python3 -I "$S/rq1_figure.py"       "$A/data/section6_1_rq1"
python3 -I "$S/rq2_data.py"         "$DS" "$WORK" "$A/data/section6_2_rq2"  > /dev/null
# Milestone 4
python3 -I "$S/m4_contributors.py"  "$DS" "$WORK" "$A/data/m4_contributors" > /dev/null
python3 -I "$S/m4_tests.py"         "$DS" "$WORK" "$A/data/m4_tests"        > /dev/null
# RQ2 results need both labelers' files (and, for the final numbers, the resolved disagreements)
L="$A/data/rq2_labels"
if [ -f "$L/rq2_labels_labelerA.xlsx" ] && [ -f "$L/rq2_labels_labelerB.xlsx" ]; then
  python3 -I "$S/rq2_results.py"    "$L" "$DS" "$L"
fi
echo "Done. Outputs are in analysis/data/."
