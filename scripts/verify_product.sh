#!/usr/bin/env bash
# Host engineering verification. Requires isolated loopback and existing local packages.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
p=/workspaces/CityMind/.venv-multiprovider/bin/python
d=$(mktemp -d /tmp/cm-product-final.XXXXXXXX)
echo "Evidence in $d"
export PYTHONPATH="$PWD/src:$PWD/scripts:$PWD" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHON_DOTENV_DISABLED=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
timeout -k 5 300 bwrap --unshare-user --unshare-net --die-with-parent --ro-bind / / --dev /dev --proc /proc \
    --bind "$d" "$d" --setenv TMPDIR "$d" --setenv HOME "$d" bash -ec '
p=$1
d=$2
"$p" -B -m pytest tests --rootdir=tests --ignore=tests/evidence --ignore=tests/hardening -p no:cacheprovider \
    -p anyio.pytest_plugin -p ci_offline_regression -q --tb=short -W error -o junit_family=xunit1 \
    --basetemp="$d/release" --citymind-ci-inventory="$d/inventory" --junitxml="$d/release.xml"
"$p" -B -m pytest -p no:cacheprovider -q -W error tests/hardening --junitxml="$d/hard.xml"
"$p" -B scripts/check_workspace.py
"$p" -B scripts/check_scenario.py
' _ "$p" "$d" >"$d/log" 2>&1 || { tail -25 "$d/log"; exit 1; }
grep -E 'passed in|^Empty |^(Overview|Air Quality|Anomalies|Incidents|Investigations|Observability|Multi-City) |^insufficient_evidence' "$d/log"
