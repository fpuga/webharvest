#!/usr/bin/env bash

set -euo pipefail

# ==============================================================================
# CONFIGURATION
# ==============================================================================

SCOPE="changed" # 'changed' (git new / modified / staged) or 'all'
PRETTY=false

# Temp files for capturing output per tool
TMP_EXIT_CODES=$(mktemp)

# Cleanup on exit
trap 'rm -f "$TMP_EXIT_CODES"; tput cnorm 2>/dev/null || true' EXIT INT TERM

# ==============================================================================
# HELP FUNCTION
# ==============================================================================

show_help() {
    cat << EOF
Usage: $0 [OPTIONS]

Lint and type check files in the repository using ruff, ty, shellcheck, and markdownlint,
and check the module map of docs/contributors/architecture.md against src/webharvest/ (always).
By default, only git new (untracked), modified and staged files are linted.

OPTIONS:
    --all        Lint all files in the repository
    --format     Output format (default, github, json, sarif). Experimental.
    --pretty     Show colored output for the wrapper messages. Experimental.
    --help       Show this help message

EXAMPLES:
    $0                    # Lint changed files
    $0 --all --format github     # Lint all files with github format

EOF
}

# ==============================================================================
# PARSE ARGUMENTS
# ==============================================================================

while [[ $# -gt 0 ]]; do
    case $1 in
        --all) SCOPE="all" ;;
        --pretty) PRETTY=true ;;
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

# ==============================================================================
# PROCESS OUTPUTS
# ==============================================================================

# Prints the tools that failed and ends the run with lint's exit code.
report_results() {
    local HAS_LINT_ERRORS=false TOOL EXIT_CODE

    while IFS=: read -r TOOL EXIT_CODE; do
        if [[ "${EXIT_CODE}" != "0" ]]; then
            HAS_LINT_ERRORS=true
            echo "${COLOR_ORANGE}${TOOL} exited with code ${EXIT_CODE}.${COLOR_RESET}" >&2
        fi
    done < "${TMP_EXIT_CODES}"

    if [[ "${HAS_LINT_ERRORS}" == true ]]; then
        echo "${COLOR_RED}Linting failed. Found violations.${COLOR_RESET}"
        exit 1
    else
        echo "${COLOR_GREEN}Linting passed! All clean.${COLOR_RESET}"
        exit 0
    fi
}

# ==============================================================================
# EXECUTION
# ==============================================================================

COLOR_RED=""
COLOR_GREEN=""
COLOR_ORANGE=""
COLOR_RESET=""

if [[ "${PRETTY}" == true ]]; then
    COLOR_RED="$(tput setaf 1)"
    COLOR_GREEN="$(tput setaf 2)"
    COLOR_ORANGE="$(tput setaf 3)"
    COLOR_RESET="$(tput sgr0)"
fi

# --- MODULE MAP ---
# Always runs, on the whole package, before an empty change list ends the run: a module
# added in src/ must appear in the module map of docs/contributors/architecture.md, and a
# module removed must leave it, even when the only change is a deletion or a docs/ edit.
# The map lists one `module.py` per table row, or `subpackage/module.py` for a module of a
# subpackage; `__init__.py` files are left out.

ARCHITECTURE_DOC="docs/contributors/architecture.md"
EXIT_CODE=0
# shellcheck disable=SC2016 # the backticks are Markdown, not a command
DOCUMENTED_MODULES=$(
    awk '/^## Module map/ { in_map = 1; next } /^## / { in_map = 0 } in_map' "${ARCHITECTURE_DOC}" \
        | sed -nE 's/^\| `([a-z0-9_]+\/)?([a-z0-9_]+\.py)`.*/\1\2/p' | sort
)
PACKAGE_MODULES=$(find src/webharvest -name '*.py' ! -name '__init__.py' -printf '%P\n' | sort)
if ! diff <(echo "${DOCUMENTED_MODULES}") <(echo "${PACKAGE_MODULES}") > /dev/null; then
    EXIT_CODE=1
    echo "${COLOR_RED}The module map in ${ARCHITECTURE_DOC} and src/webharvest/ disagree:${COLOR_RESET}" >&2
    comm -23 <(echo "${DOCUMENTED_MODULES}") <(echo "${PACKAGE_MODULES}") | sed 's/^/  only in the map: /' >&2
    comm -13 <(echo "${DOCUMENTED_MODULES}") <(echo "${PACKAGE_MODULES}") | sed 's/^/  only in src: /' >&2
fi
echo "MODULE_MAP:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"

if [[ "${SCOPE}" != "all" ]]; then
    # shellcheck disable=SC2312
    # docs/ folder can have messy documents and scripts, as this command is mainly used
    # from the coding agent we don't want to disturb it, with not important things.
    # Porcelain renames look like "oldpath -> newpath" after the status prefix; tools need one path each (use the new name).
    # Deleted files are ignored
    CHANGED_FILES=$(
        git status --porcelain=v1 --untracked-files=all | awk '
            substr($0, 1, 2) !~ /D/ {
                path = substr($0, 4)
                arrow = index(path, " -> ")
                if (arrow > 0) {
                    path = substr(path, arrow + 4)
                }
                print path
            }
        ' | { grep -v '^docs/' || true; }
    )
    if [[ -z "${CHANGED_FILES}" ]]; then
        echo "${COLOR_GREEN}No changed files to lint.${COLOR_RESET}"
        report_results
    fi
fi

# --- RUFF ---

EXIT_CODE=0
if [[ "${SCOPE}" == "all" ]]; then
    uv run ruff check . || EXIT_CODE=$?
else
    FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep -E '\.(py|pyi|pyw|ipynb)$' || true)
    # with -r if "${FILTERED_LIST}" is empty the command is not executed
    echo "${FILTERED_LIST}" | xargs -r uv run ruff check || EXIT_CODE=$?

fi
echo "RUFF:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
if [[ "${EXIT_CODE}" == 2 ]]; then
    echo "${COLOR_RED}ERROR: RUFF exited with code ${EXIT_CODE}.${COLOR_RESET}" >&2
    exit 2
fi

# --- TY ---
# Blocking. Checks the paths in [tool.ty.src] of pyproject.toml (src/, bench/, corpus/)
# as a whole, because a change in one module can break the types of another.

EXIT_CODE=0
TY_PATHS='^(src|bench|corpus)/.*\.py$'
if [[ "${SCOPE}" == "all" ]] || grep -qE "${TY_PATHS}" <<< "${CHANGED_FILES}"; then
    uv run ty check || EXIT_CODE=$?
fi
echo "TY:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
if [[ "${EXIT_CODE}" == 2 ]]; then
    echo "${COLOR_RED}ERROR: TY exited with code ${EXIT_CODE}.${COLOR_RESET}" >&2
    exit 2
fi

# --- SHELLCHECK ---
# Use shfmt -f to filter shell files

EXIT_CODE=0
if [[ "${SCOPE}" == "all" ]]; then
    # shellcheck disable=SC2046,SC2312
    shfmt -f $(git ls-files --cached --others --exclude-standard) | xargs -r shellcheck || EXIT_CODE=$?
else
    FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep -v '^$' || true)
    # with -r if "${FILTERED_LIST}" is empty the command is not executed
    # Use shfmt -f to filter only shell files from the changed files list
    # shellcheck disable=SC2046,SC2312,SC2086
    shfmt -f ${FILTERED_LIST} | xargs -r shellcheck || EXIT_CODE=$?
fi
echo "SHELLCHECK:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
if [[ "${EXIT_CODE}" == 2 ]]; then
    echo "${COLOR_RED}ERROR: SHELLCHECK exited with code ${EXIT_CODE}.${COLOR_RESET}" >&2
    exit 2
fi

# --- MARKDOWNLINT ---

EXIT_CODE=0
if [[ "${SCOPE}" == "all" ]]; then
    npx markdownlint-cli2 "**/*.md" || EXIT_CODE=$?
else
    FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep '\.md$' || true)
    # with -r if "${FILTERED_LIST}" is empty the command is not executed
    echo "${FILTERED_LIST}" | xargs -r npx markdownlint-cli2 || EXIT_CODE=$?
fi
echo "MARKDOWNLINT:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
if [[ "${EXIT_CODE}" == 2 ]]; then
    echo "${COLOR_RED}ERROR: MARKDOWNLINT exited with code ${EXIT_CODE}.${COLOR_RESET}" >&2
    exit 2
fi

report_results
