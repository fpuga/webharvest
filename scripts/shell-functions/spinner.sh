#!/usr/bin/env bash

# ==============================================================================
# SPINNER FUNCTIONS
# ==============================================================================
# Functions to display a spinner while a long-running task executes.
# Usage:
#   SPINNER=true  # Set this variable before sourcing
#   source "$(dirname "$0")/shell-functions/spinner.sh"
#   start_spinner
#   # ... do work ...
#   stop_spinner
#
# Note: SPINNER variable must be set by the calling script.

start_spinner() {
    if [[ "${SPINNER:-false}" != true ]]; then
        return 0
    fi

    tput civis 2> /dev/null || true # Hide cursor
    {
        local delay=0.1
        local -a frames=("|" "/" "-" "\\")
        local i=0
        while true; do
            printf " [%s] Working..." "${frames[$((i % 4))]}" >&2
            i=$((i + 1))
            sleep "${delay}"
            printf "\r" >&2 # Return to start of line
        done
    } &
    SPINNER_PID=$!
}

# Multi spinner renderer.
# Reads state lines as: "<tool>|<running|done>" from a state file.
start_spinner_multi() {
    if [[ "${SPINNER:-false}" != true ]]; then
        return 0
    fi

    local state_file="$1"
    if [[ -z "${state_file}" || ! -f "${state_file}" ]]; then
        return 0
    fi

    tput civis 2> /dev/null || true # Hide cursor
    {
        local -a frames=("|" "/" "-" "\\")
        local i=0
        local color_reset=""
        local color_running=""
        local color_done=""
        local color_unknown=""

        color_reset="$(tput sgr0 2> /dev/null || true)"
        color_running="$(tput setaf 3 2> /dev/null || true)" # yellow
        color_done="$(tput setaf 2 2> /dev/null || true)"    # green
        color_unknown="$(tput setaf 1 2> /dev/null || true)" # red

        while true; do
            local line=""
            local first=true
            local tool=""
            local state=""
            local frame_char="${frames[$((i % 4))]}"

            while IFS='|' read -r tool state; do
                [[ -z "${tool}" ]] && continue
                [[ -z "${state}" ]] && continue

                local indicator="?"
                local status_color="${color_unknown}"
                if [[ "${state}" == "running" ]]; then
                    indicator="${frame_char}"
                    status_color="${color_running}"
                elif [[ "${state}" == "done" ]]; then
                    indicator="OK"
                    status_color="${color_done}"
                fi

                if [[ "${first}" == true ]]; then
                    line="${tool} [${status_color}${indicator}${color_reset}]"
                    first=false
                else
                    line="${line}  ${tool} [${status_color}${indicator}${color_reset}]"
                fi
            done < "${state_file}"

            printf "\r%s" "${line}" >&2
            i=$((i + 1))
            sleep 0.1
        done
    } &
    SPINNER_PID=$!
}

stop_spinner() {
    if [[ "${SPINNER:-false}" != true ]]; then
        return 0
    fi

    local pid="${SPINNER_PID:-}"
    if [[ -n "${pid}" ]]; then
        kill -TERM "${pid}" 2> /dev/null || true
        wait "${pid}" 2> /dev/null || true

        if kill -0 "${pid}" 2> /dev/null; then
            kill -KILL "${pid}" 2> /dev/null || true
            wait "${pid}" 2> /dev/null || true
        fi

        SPINNER_PID=""
    fi

    printf "\r" >&2
    tput el 2> /dev/null || true
    tput cnorm 2> /dev/null || true # Show cursor
}
