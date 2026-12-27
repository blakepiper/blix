{ lib, pkgs, fixture }:
let
  workstation = (fixture {
    profile = ../profiles/laptop.nix;
    system = pkgs.stdenv.hostPlatform.system;
  }).config;
  home = workstation.home-manager.users.przvl;
  config = home.xdg.configFile."hypr/hyprland.lua".text;
  barComponents = builtins.filter
    (lib.hasSuffix ".qml")
    (builtins.attrNames (builtins.readDir ../home/przvl/config/quickshell));
  bar = lib.concatStringsSep "\n" (map
    (name: builtins.readFile (../home/przvl/config/quickshell + "/${name}"))
    barComponents);
  monitorPolicy = pkgs.writeText "hyprland-monitors.lua" (builtins.replaceStrings
    [ "@primary-output@" ] [ "eDP-1" ]
    (builtins.readFile ../home/przvl/config/hyprland-monitors.lua));
in
assert workstation.programs.hyprland.enable;
assert lib.any (package: lib.getName package == "start-blix-hyprland") home.home.packages;
assert lib.any (package: lib.getName package == "blix-hyprland-session-start") home.home.packages;
assert lib.hasInfix ''layout = "dwindle"'' config;
assert lib.hasInfix ''hl.plugin.load("'' config;
assert lib.hasInfix ''/lib/libhyprglass.so")'' config;
assert lib.hasInfix ''enabled = false,'' config;
assert lib.hasInfix ''default_preset = "blix-glass"'' config;
assert lib.hasInfix ''match = { class = "^com[.]blix[.]ghostty-glass$" }'' config;
assert lib.hasInfix ''tag = "+hyprglass_enabled"'' config;
assert lib.hasInfix ''layers = { enabled = true }'' config;
assert lib.hasInfix ''"blix-workspace-glass", "blix-clock-glass", "blix-controls-glass"'' config;
assert lib.hasInfix ''match = { class = "^[.]blix-settings-wrapped$", title = "^Blix Settings$" }'' config;
assert lib.hasInfix ''active_opacity = 0.85'' config;
assert lib.hasInfix ''inactive_opacity = 0.80'' config;
assert lib.hasInfix ''title = "^\\[blix-video\\] "'' config;
assert !(lib.hasInfix ''apply-transparency")'' config);
assert lib.hasInfix ''hyprsunset'' (lib.concatStringsSep " " home.systemd.user.services.blix-hyprsunset.Service.ExecStart);
assert lib.hasInfix ''apply-hyprland-nightlight'' home.systemd.user.services.blix-hyprsunset.Service.ExecStartPost;
assert !(home.systemd.user.targets ? "blix-hyprland-session");
assert lib.hasInfix ''WorkspaceGlass {'' bar;
assert lib.hasInfix ''ClockGlass {'' bar;
assert lib.hasInfix ''SystemInfoControl {'' bar;
assert lib.hasInfix ''BatteryControl {'' bar;
assert lib.hasInfix ''VolumeControl {'' bar;
assert lib.hasInfix ''signal workspaceActivated()'' bar;
assert lib.hasInfix ''text: currentTime'' bar;
assert lib.hasInfix ''Qt.formatDateTime(currentDate, "HH:mm")'' bar;
assert lib.hasInfix ''color: "transparent"'' bar;
assert lib.hasInfix "function setHidden(hidden: bool)" bar;
assert lib.hasInfix ''active: controlPopup.visible || calendarPopup.visible'' bar;
assert lib.hasInfix ''windows: [panel, workspaceGlass, clockGlass, controlsGlass]'' bar;
assert lib.hasInfix ''controlPopup.visible = false;'' bar;
assert lib.hasInfix ''calendarPopup.visible = false;'' bar;
assert lib.hasInfix ''onClicked: clockGlass.toggleCalendar()'' bar;
assert lib.hasInfix ''Qt.formatDateTime(calendarState.displayedMonth, "MMMM yyyy")'' bar;
assert lib.hasInfix ''firstWeekday: displayedMonth.getDay()'' bar;
assert lib.hasInfix ''property real expansion: calendarState.visible ? 1 : 0'' bar;
assert lib.hasInfix ''property real expansion: controlPopup.visible ? 1 : 0'' bar;
assert lib.hasInfix ''PanelWindow {'' bar;
assert !(lib.hasInfix ''PopupWindow {'' bar);
assert lib.hasInfix ''exclusionMode: ExclusionMode.Ignore'' bar;
assert lib.hasInfix ''dwindle = { force_split = 2, preserve_split = true }'' config;
assert lib.hasInfix ''natural_scroll = true,'' config;
assert lib.hasInfix ''touchpad = { natural_scroll = true }'' config;
assert lib.hasInfix ''hl.bind("SUPER + Return", exec('' config;
assert lib.hasInfix ''hl.bind("SUPER + T", toggle_compact'' config;
assert lib.hasInfix "for i = 1, 10 do" config;
assert lib.hasInfix "watch-hyprland" (builtins.head home.systemd.user.services.blix-hyprland-settings.Service.ExecStart);
pkgs.runCommand "hyprland-profile-checks" {} ''
  export XDG_RUNTIME_DIR="$TMPDIR" HYPRLAND_INSTANCE_SIGNATURE=test
  mkdir -p "$XDG_RUNTIME_DIR/hypr/test"
  ${pkgs.lua}/bin/lua ${./hyprland-monitors.lua} ${monitorPolicy}
  ${pkgs.lua}/bin/luac -p ${pkgs.writeText "hyprland.lua" (builtins.unsafeDiscardStringContext config)}
  ${pkgs.bash}/bin/bash ${./session-cleanup.sh} ${../home/przvl/environments/session-cleanup.sh}
  touch "$out"
''
