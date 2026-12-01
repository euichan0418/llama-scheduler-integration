#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ "${1:-}" == "--h-prefill-gate" ]]; then
    shift
    exec bash "$root/scripts/integration_v2.sh" h-run "$@"
fi
exec bash "$root/scripts/integration_v2.sh" run "$@"
