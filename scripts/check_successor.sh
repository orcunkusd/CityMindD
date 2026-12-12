#!/usr/bin/env bash
# Focused private tests from the working tree, with disposable data and loopback only.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
work=$(mktemp -d /tmp/successor.XXXXXXXX)
echo "$work"
mkdir "$work/project" "$work/scratch"
cp -r .streamlit src scripts tests docs requirements "$work/project/"
venv=/workspaces/CityMind/.venv-multiprovider
base=/home/codespace/.local/share/uv/python/cpython-3.12.3-linux-x86_64-gnu
env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 timeout -k 5 300 bwrap --die-with-parent --unshare-user --unshare-net --unshare-pid --unshare-ipc \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /etc/hosts /etc/hosts --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group \
    --symlink /usr/bin/gcc /etc/alternatives/cc --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf --ro-bind /etc/ssl/certs /etc/ssl/certs --ro-bind "$venv" "$venv" --ro-bind "$base" "$base" \
    --dev /dev --proc /proc --bind "$work/scratch" /tmp \
    --ro-bind "$work/project" /project --chdir /project --setenv HOME /tmp --setenv TMPDIR /tmp \
    --setenv PYTHONPATH /project/src:/project/scripts:/project --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv PYTHON_DOTENV_DISABLED 1 --setenv PYTEST_DISABLE_PLUGIN_AUTOLOAD 1 \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
    /bin/bash -ec '"$1" -B -m pytest -q -p no:cacheprovider -W error tests/hardening/test_successor.py tests/hardening/test_advisory_history.py tests/hardening/test_agent_profiles.py tests/unit/test_mcp_stdio_ownership.py
    "$1" -B scripts/check_scenario.py
    "$1" -B scripts/check_workspace.py' _ "$venv/bin/python" > "$work/log" 2>&1 || { tail -35 "$work/log"; exit 1; }
tail -6 "$work/log"
