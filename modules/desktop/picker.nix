{ config, pkgs, lib, ... }:
let
  # Use the Home Manager wrappers for both sessions, including their cleanup.
  launcher = name: lib.getExe (lib.findFirst (p: lib.getName p == name)
    (throw "Missing session launcher ${name}") config.home-manager.users.przvl.home.packages);
  sessions = pkgs.runCommand "blix-login-sessions" {} ''
    mkdir -p "$out"/share/{xsessions,wayland-sessions}
    cat > "$out/share/xsessions/i3.desktop" <<END
    [Desktop Entry]
    Type=Application
    Name=Minimal X11 (i3)
    DesktopNames=i3
    Exec=${launcher "start-blix-i3"}
    END
    cat > "$out/share/wayland-sessions/hyprland.desktop" <<END
    [Desktop Entry]
    Type=Application
    Name=Hyprland
    DesktopNames=Hyprland
    Exec=${launcher "start-blix-hyprland"}
    END
    ln -s ${pkgs.kdePackages.plasma-workspace.sessions}/share/wayland-sessions/plasma.desktop \
      "$out/share/wayland-sessions/plasma.desktop"
    test -s "$out/share/wayland-sessions/plasma.desktop"
  '';
in {
  # Blix uses tlp-pd on enabled hosts and leaves profile policy opt-in elsewhere.
  services.power-profiles-daemon.enable = false;
  programs.i3lock.enable = true;
  programs.kde-pim.enable = false;
  services.desktopManager.plasma6.enable = true;
  environment.plasma6.excludePackages = with pkgs.kdePackages; [
    plasma-browser-integration plasma-workspace-wallpapers elisa gwenview
    okular kate ktexteditor khelpcenter dolphin-plugins krdp qrca union
    plasma-keyboard qtvirtualkeyboard discover
  ];
  services.displayManager.sddm = {
    enable = true;
    theme = "breeze";
    # Breeze loads its controls and keyboard indicator from Plasma Workspace.
    extraPackages = [ pkgs.kdePackages.plasma-workspace ];
    settings = {
      X11.SessionDir = "${sessions}/share/xsessions";
      Wayland.SessionDir = "${sessions}/share/wayland-sessions";
    };
  };
}
