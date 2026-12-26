{ pkgs }:

let
  source = name: builtins.readFile (./../config/blix-bin + "/${name}");

  writeScript = name: runtimeInputs: pkgs.writeShellApplication {
    inherit name runtimeInputs;
    text = source name;
  };

  blixLock = writeScript "blix-lock" [
    pkgs.systemd
    pkgs.xset
  ];

  lockService = pkgs.writeShellScript "blix-lock-service" ''
    exec ${pkgs.xss-lock}/bin/xss-lock \
      --transfer-sleep-lock \
      --session "''${XDG_SESSION_ID:?XDG_SESSION_ID is not set}" \
      -- ${pkgs.i3lock}/bin/i3lock --nofork -e -c 285577
  '';

  clipboardTextProbe = pkgs.writeShellScriptBin "xsel" ''
    # Do not ask an image-only selection for text. Large X11 image owners can
    # otherwise make clipmenud block while probing TARGETS.
    set -u

    selection=primary
    output_requested=0
    for arg in "$@"; do
      case "$arg" in
        -o|--output) output_requested=1 ;;
        -p|--primary) selection=primary ;;
        -s|--secondary) selection=secondary ;;
        -b|--clipboard) selection=clipboard ;;
      esac
    done

    if (( output_requested )); then
      targets=$(${pkgs.coreutils}/bin/timeout 1s ${pkgs.xclip}/bin/xclip \
        -selection "$selection" -out -target TARGETS 2>/dev/null) || exit 0

      has_text_target=1
      while IFS= read -r target; do
        case "$target" in
          UTF8_STRING|STRING|TEXT|COMPOUND_TEXT|text/plain|text/plain\;charset=utf-8|text/plain\;charset=UTF-8)
            has_text_target=0
            break
            ;;
        esac
      done <<< "$targets"

      (( has_text_target == 0 )) || exit 0
    fi

    exec ${pkgs.xsel}/bin/xsel "$@"
  '';
in
{
  inherit clipboardTextProbe lockService blixLock;
  stats = writeScript "blix-stats" (with pkgs; [
    coreutils gawk gnugrep mesa-demos procps systemd util-linux xrandr
  ]);
}
