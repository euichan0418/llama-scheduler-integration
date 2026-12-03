#!/usr/bin/env bash
# Normal-user single terminal. No experiments are started by --check.
set -euo pipefail
umask 077
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
cd -- "$root"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$root/new-a-workspace/tools/integration_v2:$root/new-a-workspace/tools"
protocol=
args=()
while (($#)); do
    case "$1" in
        --protocol) [[ $# -ge 2 ]] || exit 64; protocol=$2; shift 2 ;;
        *) args+=("$1"); shift ;;
    esac
done
[[ -n $protocol && -f $protocol ]] || { printf '%s\n' 'Use --protocol /absolute/path/protocol.json [--check | --resume]'; exit 64; }
console=$(dirname -- "$protocol")/console
mkdir -p -- "$console"
log=$(mktemp -- "$console/console.XXXXXXXX.log")
printf 'RESEARCH_CONSOLE=%s\n' "$log"
set +e
/usr/bin/python3 -B -m policy_research.cli run --protocol "$protocol" "${args[@]}" 2>&1 | tee --ignore-interrupts "$log"
codes=("${PIPESTATUS[@]}")
set -e
printf 'RESEARCH_COMMAND_EXIT cli=%s tee=%s\n' "${codes[0]}" "${codes[1]}" | tee -a "$log"
(( codes[0] == 0 )) || exit "${codes[0]}"
(( codes[1] == 0 )) || exit "${codes[1]}"
