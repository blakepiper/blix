# Embedded in both launchers. The user manager is shared across logins.
export XDG_SESSION_ID="${XDG_SESSION_ID:-$(loginctl show-session self -p Id --value)}"

# Both helpers are called indirectly by the EXIT trap.
# shellcheck disable=SC2329
owns_activation_environment() {
  local current
  current=$(systemctl --user show-environment) || return 1
  [[ -n $XDG_SESSION_ID && $'\n'"$current"$'\n' == *$'\nXDG_SESSION_ID='"$XDG_SESSION_ID"$'\n'* ]]
}

# shellcheck disable=SC2329
cleanup_session() {
  owns_activation_environment || return 0
  systemctl --user stop "${session_units[@]}" || true
  # Another login may have taken over while the units stopped.
  owns_activation_environment || return 0
  # D-Bus supports replacing values but has no unset operation.
  dbus-update-activation-environment "${session_variables[@]/%/=}" || true
  systemctl --user unset-environment "${session_variables[@]}" || true
}
trap cleanup_session EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
