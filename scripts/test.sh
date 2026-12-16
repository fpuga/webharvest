#!/usr/bin/env bash

set -euo pipefail

usage() {
    cat << 'EOF'
Run tests from the repository root.

Syntax: ./scripts/test.sh [options] [-- <pytest args...>]

Options:
      --network  Run only the `network` tier (live internet, coverage disabled).
                 Same as RUN_NETWORK_TESTS=1 ./scripts/test.sh
      --no-cov   Disable coverage
  -h, --help     Show this help

Notes:
  - The default run covers the `unit`, `cli` and `integration` tiers and enforces
    the coverage gate over src/webharvest.
  - Arguments after `--` are passed to pytest only.
EOF
}

die() {
    printf '\n%s\n' "${1}" >&2
    exit 1
}

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

mode="default"
if [[ "${RUN_NETWORK_TESTS:-0}" == "1" ]]; then
    mode="network"
fi
use_cov=1
# Ratchet: only ever raise it (docs/contributors/testing.md)
cov_threshold=96
pytest_args=()

while [[ "${#}" -gt 0 ]]; do
    case "${1}" in
        -h | -\? | --help)
            usage
            exit 0
            ;;
        --network)
            mode="network"
            ;;
        --no-cov)
            use_cov=0
            ;;
        --)
            shift
            pytest_args+=("$@")
            break
            ;;
        *)
            usage
            die "ERROR: Unknown option: ${1}"
            ;;
    esac
    shift
done

cd "${ROOT_DIR}"

case "${mode}" in
    default)
        base_args=(-m "not network")
        if [[ "${use_cov}" -eq 1 ]]; then
            base_args+=(
                --cov=src/webharvest
                --cov-report=term-missing:skip-covered
                --cov-fail-under="${cov_threshold}"
            )
        fi
        uv run pytest "${base_args[@]}" "${pytest_args[@]}"
        ;;
    network)
        # pytest exits 5 when no test is selected: not a failure for an opt-in tier.
        status=0
        RUN_NETWORK_TESTS=1 uv run pytest -m network "${pytest_args[@]}" || status=$?
        if [[ "${status}" -eq 5 ]]; then
            echo "No network tests yet."
            status=0
        fi
        exit "${status}"
        ;;
    *)
        die "ERROR: Unknown test mode: ${mode}"
        ;;
esac
