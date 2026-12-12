#!/usr/bin/env bash
# Private engineering only. No release input or acceptance flags.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
root=$PWD
rev=$(git rev-parse HEAD)
test -z "$(git --no-optional-locks status --porcelain)"
out=$(mktemp -d /tmp/citymind-check.XXXXXXXX)
echo "$out"
mkdir -m 700 "$out/results" "$out/work"
git bundle create "$out/results/source.bundle" HEAD
git clone -q --no-local "$out/results/source.bundle" "$out/source"
cd "$out/source"
git fsck --strict --full
test "$(git rev-parse HEAD)" = "$rev"
test -z "$(git status --ignored --porcelain)"
git ls-tree -r HEAD > "$out/results/modes"
git ls-files -z | xargs -0 sha256sum > "$out/results/source.sha256"
(cd "$root"; sha256sum -c --quiet "$out/results/source.sha256")
mkdir "$out/tree"
git archive HEAD | tar -xf - -C "$out/tree"
(cd "$out/tree"; sha256sum -c --quiet "$out/results/source.sha256")
cd "$out"
venv=/workspaces/CityMind/.venv-multiprovider
base=/home/codespace/.local/share/uv/python/cpython-3.12.3-linux-x86_64-gnu
nonce=$(openssl rand -hex 32)
start=$(date +%s)
env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 timeout -k 5 300 bwrap --die-with-parent --unshare-user --unshare-net --unshare-pid --unshare-ipc \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /etc/hosts /etc/hosts --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group \
    --ro-bind /etc/alternatives/cc /etc/alternatives/cc --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf --ro-bind /etc/ssl/certs /etc/ssl/certs --ro-bind "$venv" "$venv" --ro-bind "$base" "$base" \
    --dev /dev --proc /proc --bind "$out/work" /tmp --bind "$out/results" /results \
    --ro-bind "$out/tree" /project --chdir /project --setenv HOME /tmp --setenv TMPDIR /tmp \
    --setenv PYTHONPATH /project/src:/project/scripts:/project --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv PYTHON_DOTENV_DISABLED 1 --setenv PYTEST_DISABLE_PLUGIN_AUTOLOAD 1 \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
    "$venv/bin/python" -B scripts/private_check.py "$rev" "$nonce" > results/log 2>&1 || { tail -30 results/log; exit 1; }
python3 -ISB "$out/tree/scripts/private_check.py" "$rev" "$nonce" "$out/results" "$start"
test "$(git -C "$root" rev-parse HEAD)" = "$rev"
cd results
find . -type f -exec chmod 600 {} +
find . -type f -print0 | sort -z | xargs -0 sha256sum > ../seal
mv ../seal SHA256SUMS
sha256sum --quiet -c SHA256SUMS
cat private.json
