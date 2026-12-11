#!/usr/bin/env bash
# Install the benchmark's non-Python extractors (see bench/README.md).
#
# Python extractors come with `uv sync` (the `bench` dependency group). This adds:
# - the Node extractors pinned in bench/node/package-lock.json;
# - htmd-cli, built into the gitignored .cache/bench-tools/;
# - the pinned trafilatura in uv's cache, so the benchmark runs offline.
# Needs node/npm and cargo. Versions live in the lockfile and in HTMD_CLI_VERSION.

set -euo pipefail

HTMD_CLI_VERSION="0.5.6"

this_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" > /dev/null && pwd)"
root_dir="$(cd "${this_dir}/.." && pwd)"

npm ci --prefix "${this_dir}/node"

cargo install --locked --root "${root_dir}/.cache/bench-tools" htmd-cli --version "${HTMD_CLI_VERSION}"

# The pinned trafilatura (bench/configs.py) runs with `uv run --offline`: fill uv's cache now.
(cd "${root_dir}" && uv run python -c 'from bench.configs import PINNED; [e.install() for e in PINNED]')

echo "* Benchmark extractors installed. Run: uv run python -m bench run"
