#!/usr/bin/env bash

set -euo pipefail

ALL=false

show_help() {
    cat << EOF
Usage: $0 [OPTIONS]

Clean build artifacts and caches.

OPTIONS:
    --all        Clean all artifacts (default is standard clean)
    --help       Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --all) ALL=true ;;
        --help)
            show_help
            exit 0
            ;;
        *)
            echo "Unknown option: ${1}" >&2
            echo "Use --help for usage information." >&2
            exit 1
            ;;
    esac
    shift
done

rm -rf ./build
rm -rf ./coverage

# corpus/snapshots/ (gitignored benchmark snapshots) lives outside .cache/ on purpose:
# it is not a disposable cache, so nothing here may touch it.
if [[ "${ALL}" == true ]]; then
    uv run prek cache clean --config .pre-commit-config.yaml
    uv run prek cache gc --config .pre-commit-config.yaml
    rm -rf ./node_modules
    rm -rf .cache
fi

find . -type f -name "*.pyc"
find . -type d -name "__pycache__"
find . -type f -path "*.egg-info*"
find . -type d -path "*.egg-info"

rm -rf .ipynb_checkpoints
rm -rf ./**/.ipynb_checkpoints
rm -rf .coverage

uv venv --clear

if [[ "${ALL}" == true ]]; then
    rm -rf .venv
fi
