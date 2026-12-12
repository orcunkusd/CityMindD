#!/usr/bin/env bash
# Compatibility entry for the private host check. Never expose the entire host to tests.
set -euo pipefail
test "$#" -eq 0
exec bash "$(dirname "$0")/private_check.sh"
