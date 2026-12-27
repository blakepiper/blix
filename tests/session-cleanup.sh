#!/usr/bin/env bash
set -euo pipefail
helper=$1
log=$(mktemp)
trap 'rm -f "$log"' EXIT

systemctl() {
  if [[ $2 == show-environment ]]; then
    printf 'OTHER=1\nXDG_SESSION_ID=%s\n' "$owner"
  else
    echo "$*" >> "$log"
    if [[ $2 == stop ]]; then owner=$after; fi
  fi
}
dbus-update-activation-environment() { echo "$*" >> "$log"; }

run_session() {
  local owner=$1 after=$2
  : > "$log"
  (
    export XDG_SESSION_ID=12
    session_units=(test.service)
    session_variables=(DISPLAY WAYLAND_DISPLAY)
    # shellcheck disable=SC1090
    source "$helper"
    exit 0
  )
}
run_session 12 12
[[ $(<"$log") == $'--user stop test.service\nDISPLAY= WAYLAND_DISPLAY=\n--user unset-environment DISPLAY WAYLAND_DISPLAY' ]]
run_session 123 123
[[ ! -s $log ]]
run_session 12 13
[[ $(<"$log") == '--user stop test.service' ]]
