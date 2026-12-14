#!/usr/bin/env bash
set -euo pipefail

# QueueLab.science — One-Command Open-Science Reproducibility Verification
# Zero third-party dependencies (Python >= 3.11 stdlib only)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== [1/3] Running automated unit & statistical verification tests ==="
python3 -m unittest discover -s tests -v

echo ""
echo "=== [2/3] Reproducing 2,400 Monte Carlo runs (200 seeds x 4 policies x 3 scenarios) ==="
python3 -m sim.experiment --seeds 200 --output-dir results

echo ""
echo "=== [3/3] Verifying Open-Science .science package artifacts ==="
for f in package.science.json README.md SUBMISSION_FORM.md RESEARCH_FILM_SCRIPT.md web/index.html results/experiment_summary.json results/experiment_report.md; do
  if [[ ! -f "$f" ]]; then
    echo "ERROR: Missing required artifact: $f" >&2
    exit 1
  fi
  echo "  OK  $f"
done

python3 -c 'import json; json.load(open("package.science.json", encoding="utf-8")); json.load(open("results/experiment_summary.json", encoding="utf-8")); print("  OK  JSON schema syntax valid")'

echo ""
echo "SUCCESS: QueueLab.science fully reproduced and verified."
echo "Launch interactive lab: python3 -m http.server 8000  ->  http://localhost:8000/web/"
