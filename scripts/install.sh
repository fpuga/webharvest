#!/usr/bin/env bash

set -euo pipefail

this_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" > /dev/null && pwd)"

bash -i "${this_dir}"/util/check-os-deps.sh

source "${this_dir}"/config/variables.ini
cd "${this_dir}"/..

# Clean up
command -v deactivate && deactivate

: "${PROJECT_NAME}" # checks that project_name exists, if not an unbound variable is raised

# Developer Experience Setup
# Installs the version set in .python-version
# uv python install
uv python install "${PYTHON_VERSION}"

# Removes if exists and creates the virtualenv in .venv
uv venv --clear

# No need to do this here
# source .venv/bin/activate

# python -m pip install --upgrade pip
# python -m pip install --upgrade build

# backend, dev and bench dependencies ([tool.uv] default-groups)
# is editable by default, equivalent to
# python -m pip install --editable '.[all]'
uv sync --all-extras

npm install
uv run prek uninstall --refresh
uv run prek cache clean --config .pre-commit-config.yaml
uv run prek cache gc --config .pre-commit-config.yaml
uv run prek install --install-hooks --overwrite --refresh --config .pre-commit-config.yaml
uv run prek validate-config --verbose .pre-commit-config.yaml

mkdir -p .cache/

# Agent skills: link each folder of skills/ into the user's skills folder. Never replaces a
# real folder with that name, only a previous symlink.
skills_dir="${HOME}/.agents/skills"
mkdir -p "${skills_dir}"
for skill in "${PWD}"/skills/*/; do
    skill="${skill%/}"
    skill_link="${skills_dir}/${skill##*/}"
    if [[ -e "${skill_link}" && ! -L "${skill_link}" ]]; then
        echo "WARNING: ${skill_link} exists and is not a symlink; skill link not created." >&2
    else
        ln -sfn "${skill}" "${skill_link}"
    fi
done

echo "* DONE :)

Activate the virtualenv with:
source .venv/bin/activate
"
