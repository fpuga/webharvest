#!/usr/bin/env bash
set -euo pipefail

# Source spinner functions
# shellcheck source=/dev/null
source "$(dirname "$0")/shell-functions/spinner.sh" || {
    echo "Warning: spinner functions not found. Proceeding without spinner."
    start_spinner_multi() { :; }
    stop_spinner() { :; }
}

# ==============================================================================
# CONFIGURATION
# ==============================================================================

SCOPE="changed" # 'changed' (git new / modified / staged) or 'all'
MODE="verbose"  # 'verbose' (list) or 'quiet' (summary)
SPINNER=false
PRETTY=false

# Temp files for capturing output per tool
TMP_PRETTIER=$(mktemp)
TMP_RUFF=$(mktemp)
TMP_RUFF_FIXES=$(mktemp)
TMP_SHFMT=$(mktemp)
TMP_MARKDOWNLINT=$(mktemp)
TMP_ERRORS=$(mktemp)
TMP_EXIT_CODES=$(mktemp)
TMP_SPINNER_STATE=$(mktemp)
TMP_FILES_BEFORE=$(mktemp)

# Cleanup on exit
trap 'stop_spinner; rm -f "$TMP_PRETTIER" "$TMP_RUFF" "$TMP_RUFF_FIXES" "$TMP_SHFMT" "$TMP_MARKDOWNLINT" "$TMP_ERRORS" "$TMP_EXIT_CODES" "$TMP_SPINNER_STATE" "$TMP_FILES_BEFORE" "${TMP_SPINNER_STATE}.lock"; tput cnorm 2>/dev/null || true' EXIT INT TERM

# ==============================================================================
# HELP FUNCTION
# ==============================================================================

show_help() {
    cat << EOF
Usage: $0 [OPTIONS]

Format and fix files in the repository using prettier, ruff, shfmt, and markdownlint.
By default, only git new (untracked), modified and staged files are processed.

OPTIONS:
    --all        Process all files in the repository
    --quiet      Show only a summary message
    --list       Show list of modified files (default)
    --pretty     Show spinner and colored summaries
    --help       Show this help message

EXAMPLES:
    $0                    # Process changed files, show list
    $0 --quiet            # Process changed files, show summary only
    $0 --all --pretty     # Process all files with spinner and colors

EOF
}

# ==============================================================================
# SPINNER STATE HELPERS
# ==============================================================================

update_spinner_state() {
    if [[ "${SPINNER}" != true ]]; then return 0; fi
    local tool="$1"
    local state="$2"
    local lock="${TMP_SPINNER_STATE}.lock"
    local tries=0
    while ! mkdir "${lock}" 2> /dev/null; do
        tries=$((tries + 1))
        [[ ${tries} -ge 50 ]] && break
        sleep 0.02
    done
    if [[ -f "${TMP_SPINNER_STATE}" ]]; then
        awk -F'|' -v t="${tool}" -v s="${state}" 'BEGIN{OFS="|"} $1==t {$2=s} {print}' \
            "${TMP_SPINNER_STATE}" > "${TMP_SPINNER_STATE}.tmp" && mv "${TMP_SPINNER_STATE}.tmp" "${TMP_SPINNER_STATE}"
    fi
    rmdir "${lock}" 2> /dev/null || true
}

# ==============================================================================
# PARSE ARGUMENTS
# ==============================================================================

while [[ $# -gt 0 ]]; do
    case $1 in
        --all) SCOPE="all" ;;
        --quiet) MODE="quiet" ;;
        --list) MODE="verbose" ;;
        --pretty)
            SPINNER=true
            PRETTY=true
            ;;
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

if [[ "${SPINNER}" == true ]]; then
    cat > "${TMP_SPINNER_STATE}" << EOF
prettier|running
ruff|running
shfmt|running
markdownlint|running
EOF
    start_spinner_multi "${TMP_SPINNER_STATE}"
fi

if [[ "${SCOPE}" != "all" ]]; then
    # New (untracked), modified and staged, but not deleted files from git.
    # shellcheck disable=SC2312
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
        '
    )

    if [[ -z "${CHANGED_FILES}" ]]; then
        stop_spinner
        echo "${COLOR_GREEN}No changed files to format/fix.${COLOR_RESET}"
        exit 0
    fi
fi

# Background tasks and wait to synchronize them at the end.

# --- PRETTIER ---
(
    EXIT_CODE=0
    if [[ "${SCOPE}" == "all" ]]; then
        # Check current dir, recursive, write, list changes, ignore unknown types
        # Bug https://github.com/prettier/prettier/issues/15482
        npx prettier . --write --ignore-unknown --list-different --no-color '!.cache' > "${TMP_PRETTIER}" 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
    else
        FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep -v '^$' || true)
        # with -r if "${FILTERED_LIST}" is empty the command is not executed
        echo "${FILTERED_LIST}" | xargs -r npx prettier --write --ignore-unknown --list-different --no-color > "${TMP_PRETTIER}" 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
    fi
    echo "PRETTIER:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
    update_spinner_state "prettier" "done"
) &
PID_PRETTIER=$!

# --- RUFF (Check Fix + Format) ---
(
    EXIT_CODE=0
    if [[ "${SCOPE}" == "all" ]]; then
        uv run ruff check --fix-only --show-fixes . > "${TMP_RUFF_FIXES}" 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
        uv run ruff format --silent --check . > "${TMP_RUFF}" 2>> "${TMP_ERRORS}" || true
        uv run ruff format . > /dev/null 2>> "${TMP_ERRORS}" || EXIT_CODE=$?

    else
        # Ruff can only format: *.py, *.pyi, *.pyw, *.ipynb
        # Filter changed files to only include these extensions
        FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep -E '\.(py|pyi|pyw|ipynb)$' || true)
        # with -r if "${FILTERED_LIST}" is empty the command is not executed
        echo "${FILTERED_LIST}" | xargs -r uv run ruff check --fix-only --show-fixes > "${TMP_RUFF_FIXES}" 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
        echo "${FILTERED_LIST}" | xargs -r uv run ruff format --silent --check > "${TMP_RUFF}" 2>> "${TMP_ERRORS}" || true
        echo "${FILTERED_LIST}" | xargs -r uv run ruff format > /dev/null 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
    fi
    grep "^- " "${TMP_RUFF_FIXES}" | sed 's/^- //;s/://' > "${TMP_RUFF_FIXES}.tmp" && mv "${TMP_RUFF_FIXES}.tmp" "${TMP_RUFF_FIXES}"
    awk -F': ' '{print $2}' "${TMP_RUFF}" | grep -v '^$' > "${TMP_RUFF}".tmp && mv "${TMP_RUFF}.tmp" "${TMP_RUFF}"

    echo "RUFF:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
    update_spinner_state "ruff" "done"
) &
PID_RUFF=$!

# --- SHFMT ---
(
    EXIT_CODE=0
    if [[ "${SCOPE}" == "all" ]]; then
        # Bug: https://github.com/mvdan/sh/issues/288
        # shellcheck disable=SC2046,SC2312
        shfmt -f $(git ls-files --cached --others --exclude-standard) | xargs -r shfmt -l -w > "${TMP_SHFMT}" 2>> "${TMP_ERRORS}" || EXIT_CODE="${?}"
    else
        FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep -v '^$' || true)
        # with -r if "${FILTERED_LIST}" is empty the command is not executed
        # Use shfmt -f to filter only shell files from the changed files list
        # shellcheck disable=SC2046,SC2312,SC2086
        shfmt -f ${FILTERED_LIST} | xargs -r shfmt -l -w > "${TMP_SHFMT}" 2>> "${TMP_ERRORS}" || EXIT_CODE=$?
    fi
    echo "SHFMT:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
    update_spinner_state "shfmt" "done"
) &
PID_SHFMT=$!

# --- MARKDOWNLINT ---
# En markdownlint no se puede separar fix de check así que simplemente envíamos toda
# la salida a /dev/null.
(
    EXIT_CODE=0

    if [[ "${SCOPE}" == "all" ]]; then
        npx markdownlint-cli2 --fix "**/*.md" > /dev/null 2>&1 || EXIT_CODE=$?
    else
        FILTERED_LIST=$(printf '%s\n' "${CHANGED_FILES}" | grep '\.md$' || true)
        # with -r if "${FILTERED_LIST}" is empty the command is not executed
        echo "${FILTERED_LIST}" | xargs -r npx markdownlint-cli2 --fix > /dev/null 2>&1 || EXIT_CODE=$?
    fi
    # Si el código de error es 2, es que se han encontrado errores de parsing y lo reportamos.
    # Si el error es 1 es de validación y lo ignoramos.
    if [[ "${EXIT_CODE}" == 2 ]]; then
        echo "MARKDOWNLINT:${EXIT_CODE}" >> "${TMP_EXIT_CODES}"
    else
        echo "MARKDOWNLINT:0" >> "${TMP_EXIT_CODES}"
    fi
    update_spinner_state "markdownlint" "done"
) &
PID_MARKDOWNLINT=$!

# 3. WAIT FOR ALL PROCESSES
wait "${PID_PRETTIER}" || true
wait "${PID_RUFF}" || true
wait "${PID_SHFMT}" || true
wait "${PID_MARKDOWNLINT}" || true

stop_spinner

# ==============================================================================
# PROCESS OUTPUTS
# ==============================================================================

# 1. HANDLE ERRORS FIRST (Abort logic)
# Check both stderr and exit codes
HAS_ERRORS=false

if [[ -s "${TMP_ERRORS}" ]]; then
    HAS_ERRORS=true
fi

# Check exit codes
while IFS=: read -r TOOL EXIT_CODE; do
    if [[ "${EXIT_CODE}" != "0" ]]; then
        HAS_ERRORS=true
        if [[ ! -s "${TMP_ERRORS}" ]]; then
            echo "${TOOL} exited with code ${EXIT_CODE}" >> "${TMP_ERRORS}"
        fi
    fi
done < "${TMP_EXIT_CODES}"

if [[ "${HAS_ERRORS}" == true ]]; then
    echo "${COLOR_RED}ERROR: Formatting/Fixing failed.${COLOR_RESET}" >&2
    cat "${TMP_ERRORS}" >&2
    exit 1
fi

# 2. AGGREGATE MODIFIED FILES
# Prettier and Shfmt output filenames directly to stdout (captured in TMPs).
# Ruff outputs a summary sentence to stdout, we need to handle that.

MODIFIED_LIST=$(cat "${TMP_PRETTIER}" "${TMP_SHFMT}" "${TMP_RUFF}" "${TMP_RUFF_FIXES}" 2> /dev/null | grep -v '^$' || true)

# 3. FINAL UNIFIED MESSAGE
EMPTY_CHECK=$(echo "${MODIFIED_LIST}" | tr -d '[:space:]')
if [[ -n "${EMPTY_CHECK}" ]]; then
    if [[ "${MODE}" == "quiet" ]]; then
        echo "${COLOR_ORANGE}Files were formatted and fixed.${COLOR_RESET}"
    else
        echo "${COLOR_ORANGE}The following files were formatted/fixed:${COLOR_RESET}"
        echo "${MODIFIED_LIST}" | grep -v "^$" # Remove empty lines
    fi
else
    echo "${COLOR_GREEN}All files clean.${COLOR_RESET}"
fi
exit 0
