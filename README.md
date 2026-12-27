<p align="center">
  <img src="assets/blix-logo.png" alt="Blix logo" width="314">
</p>

# blix

Declarative NixOS and Home Manager configuration for the `przvl` user. The
flake defines three workstations, `zen`, `t490` and `desktop`.

The laptop and desktop profiles select `linuxPackages_latest`, the latest stable
kernel in the pinned Nixpkgs input, for Zen, T490 and Desktop. Kernel upgrades
take effect after a reboot; previous generations remain available in the boot
menu.

The Ryzen/NVIDIA `desktop` host inherits the desktop profile and adds Steam,
32-bit NVIDIA graphics, suspend VRAM preservation and zram. Desktop disables
systemd's pre-suspend user-session freeze so Xorg can answer NVIDIA's VT switch.
Physical suspend/resume passed on 2026-10-28: journals confirm S3 entry and
resume, and the user confirmed successful wake. Desktop enables I2C access
for the i3 session’s DDC/CI worker and lists its GPU in Fastfetch.
Steam games remain opaque via Picom's `STEAM_GAME` property and `steam_app_`
class/instance rules, including windowed and unfocused games; eligible fullscreen
games bypass composition. Zen and Desktop select `modules/desktop/steam.nix`,
which supplies Steam and its `pactl` utility. Launch Steam with Alt+G in i3
or Super+G in Hyprland.
Desktop’s hardware file contains detected storage configuration. See the
[desktop installation guide](docs/desktop-install.md) for manual UEFI installation
and physical graphics/suspend checks.

When a Desktop update changes the NVIDIA driver, stage it with
`sudo nixos-rebuild boot --flake .#desktop`, then reboot when ready. A live
`switch` can update Xorg's driver while the previous NVIDIA kernel module stays
loaded, causing Xorg to fail with `no screens found` and an `NVRM: API
mismatch` in `journalctl -b -k`. If this happens after a successful update,
reboot into the updated default generation and sign in through SDDM.

The desktop uses:

- SDDM offers Minimal X11 (i3), Hyprland and KDE Plasma on all three hosts.
- Ghostty runs Bash with ble.sh for interactive editing, highlighting and
  completion. Home Manager manages its settings and Bash integration.
  Its session service uses `Type=notify` with an explicit SIGUSR2 reload while
  Ghostty 1.3.1 needs the [systemd 262 startup workaround](https://github.com/ghostty-org/ghostty/pull/14399).
  Clicking within the current shell command moves the editing cursor there.
  Ctrl-click opens links in Firefox; use Ctrl-Shift-click when a terminal
  application captures the mouse.
- Home Manager creates the user services and scripts for display hotplugging,
  locking, clipboard history, screenshots, brightness, status, and audio.
- Blix Settings is a native GTK app for display, audio, Bluetooth, networking,
  power and input controls. Alt+S in i3 or Super+S in Hyprland opens or focuses its window. Use Left Alt for both.
- Firefox is managed with the Blix privacy policies and force-installed uBlock
  Origin, Dark Reader, and Enhancer for YouTube extensions. Its default profile
  includes the captured privacy preferences, vertical tabs, square corners,
  JetBrains Mono fonts, and dark PDF pages.
- Neovim uses LazyVim with Tokyo Night and absolute line numbers.
- Run `fastfetch` for a system summary with the NixOS logo.
- tmux is installed with its upstream defaults, without a Blix configuration
  or custom layout launcher.

Firefox and Neovim configuration lives in `home/przvl/config/`; the application
modules own the Home Manager integration for these local files.
The Neovim adapter uses Nix-packaged Lua language server, StyLua and shfmt in
place of Mason downloads, and preserves the writable lazy.nvim lockfile.

## Repository map

```text
flake.nix                         Inputs, host composition, and checks
flake.lock                        Pinned nixpkgs and Home Manager
lib/mk-host.nix                   Platform and Home Manager wiring

profiles/
├── laptop.nix                    Shared workstation environment and laptop defaults
└── desktop.nix                   Shared workstation environment and desktop defaults

modules/boot/uefi.nix             Optional UEFI/systemd-boot defaults

modules/common/
├── default.nix                   Shared foundation without a desktop environment
├── boot.nix                      Bootloader-independent kernel policy
├── home-manager.nix              Home Manager wiring and shared user identity
├── locale.nix                    Locale and timezone
├── machine.nix                   Typed capabilities and Home Manager bridge
├── networking.nix                NetworkManager
├── nix.nix                       Nix version, flakes, GC, and optimization
├── packages.nix                  Shared system utilities
└── users.nix                     Shared user definitions

modules/desktop/
├── default.nix                   Optional desktop environment composition
├── picker.nix                    SDDM sessions and Plasma package selection
├── hyprland.nix                  Wayland compositor and PAM integration
├── services.nix                  Graphics, PipeWire, polkit, rtkit, and Blueman
├── fonts.nix                     Desktop fonts
└── packages.nix                  X11 utilities and graphics diagnostics

modules/hardware/
├── default.nix                   Session-independent Bluetooth and power policy
├── x11.nix                       Desktop input module composition
├── keyboard.nix                  Keyboard layout and repeat defaults
├── keyboards/mechanical.nix      Device-specific Cmd/Super mapping
├── mouse.nix                     Natural scrolling for ordinary mice
├── touchpad.nix                  Natural scrolling and click/tap defaults
├── power.nix                     Capability-based lid policy
├── power-profiles/intel.nix      Shared Intel HWP/TLP performance, balanced and saver policies
└── bluetooth.nix                 Capability-based Bluetooth support

hosts/<host>/
├── default.nix                   Profile inheritance and hardware quirks
├── hardware-configuration.nix    Generated hardware facts
├── home.nix                      Machine-dependent Home Manager composition
└── display.nix                   Host display connectors and scaling

home/przvl/
├── base.nix                      Shared identity, state version and capabilities
├── default.nix                   Workstation user composition for all hosts
├── environments/i3.nix           Minarch bindings and X11 session services
├── environments/hyprland.nix     Blarchy compositor and bar
├── hardware/
│   ├── default.nix               Typed user capabilities
│   ├── bluetooth.nix             Bluetooth manager and session pairing agent
│   ├── display.nix               Display options, helper package and service
│   └── display-hotplug.sh        Mirroring, extension and reconnect behavior
├── packages.nix                  Reusable command-line package selection
├── programs/                     Bash, Firefox, Git, Neovim, tmux, and tools
├── services/blix.nix              Blix session target and user services
├── scripts/blix.nix               Wrapped Blix scripts
├── x11.nix                       X11 display environment and session defaults
└── config/                       i3, Picom, Neovim, and script assets

packaging/
├── blix-settings/                Native settings app, backends and GTK styling
├── ghostty/                      Shell integration fix
└── hyprglass/                    Pinned Hyprland plugin

tests/
├── default.nix                   Checks for x86_64-linux
├── profile-fixture.nix           Synthetic hardware for evaluation/build checks
├── machine-profiles.nix          Profile defaults and hardware overrides
├── environment-composition.nix   Shared foundation and environment replacement
├── keyboard-mapping.nix          Compiled keyboard hwdb and modifier checks
├── keyboard-mapping.py           Win/Cmd modifier regression checks
├── display-hotplug.py            Monitor, rotation, scaling, and reconnect checks
├── blix-settings.nix             Settings backend and isolated GTK checks
└── session-settings.nix          Generated blanking and Xresources behavior
```

## Machine profiles

Each host imports a profile from `profiles/`, plus its hardware module. Every
profile includes `modules/common`; hosts do not need to import it separately.
The common foundation selects no desktop, GUI applications, display connector,
or user-session services. Profiles explicitly choose their system environment
and Home Manager composition.

`zen` and `t490` inherit the laptop profile and share `home/przvl/default.nix`.
The desktop profile uses that workstation composition too. Both profiles
select the same desktop modules. Profiles supply defaults, shared modules
implement capability-based behavior, and hosts supply facts and exceptions.

| Default | Laptop | Desktop |
| --- | --- | --- |
| `blix.machine.type` | `"laptop"` | `"desktop"` |
| `hasBattery`, `hasBacklight` | `true` | `false` |
| `hasTouchpad`, `hasLid` | `true` | `false` |
| `hasBluetooth` | `true` | `false` |
| Lid close, on battery or external power | Suspend | Ignore |
| Lid close while docked | Ignore | Ignore |
| `blix.display.layout` | `"mirror"` | `"extend"` |
| `blix.display.blankAfterSeconds` | `0` | `0` |
| Boot provider | UEFI/systemd-boot | UEFI/systemd-boot |

Capabilities are typed NixOS options under `blix.machine` and can be overridden
in `hosts/<host>/default.nix`. For example, a laptop without a controllable
panel backlight can set `blix.machine.hasBacklight = false`. The system passes
battery and backlight capabilities to Home Manager automatically. Desktop
profiles omit battery widgets, Fastfetch battery reporting, and battery/brightness
helpers; brightness bindings are only registered when a backlight is enabled. Battery
reporting still checks for actual hardware at session startup. Lid behavior
uses `hasLid`, independently of the profile's name. Bluetooth support enables
BlueZ and powers the controller on at boot. The selected desktop supplies Blueman
and the user session supplies its pairing agent.
The Blueman pairing agent starts with the Blix X11 session without requiring a
system tray. The unused tray icon plugins are disabled while pairing, automatic
reconnects and notifications remain available. Launch `blueman-manager` from
dmenu or a terminal to pair, trust and connect devices. Pairing records stay on the machine; hosts can opt out with
`blix.machine.hasBluetooth = false`.
The shared X11 session runs Dunst before the pairing agent. Bluetooth status
notifications have no icon, expire after two seconds, and leave no history;
they do not request window focus. Pairing and authorization requests remain
actionable until answered.

Charge thresholds, Wi-Fi power quirks, and panel-driver workarounds remain
host-specific. The profiles share manual suspend and locking before suspend.
On Zen and T490 the Hyprland battery menu offers Performance, Balanced and Power Saver.
The same three choices are in **Blix Settings → Power → Power mode**. Both
controls read TLP's current profile; confirmed choices are saved in the user's
Blix settings and restored at login. Connecting a charger and resuming from
suspend preserve the choice. Before login, T490 defaults to Performance and
Zen to Balanced. If the service is unavailable, the settings app disables
the choices and shows the error while retaining the other Power controls.

The hosts explicitly import `modules/hardware/power-profiles/intel.nix`, which
enables TLP's profile daemon (`tlp-pd`) and supplies common Intel HWP defaults.
This uses TLP's native Performance/Balanced/Power Saver profiles independently
of the current power source, without a second power-management daemon.
Per-machine overrides stay in `hosts/<host>/default.nix`.

| Mode | T490 (Whiskey Lake) | Zen (Lunar Lake) |
| --- | --- | --- |
| Performance | Performance governor/EPP and firmware profile, full CPU range, turbo allowed | Same, within the machine's firmware and thermal limits |
| Balanced | Adaptive `powersave` governor with responsive `balance_performance` EPP, balanced firmware, turbo allowed | Adaptive `powersave` with `balance_power` EPP, balanced firmware, turbo allowed |
| Power Saver | `power` EPP, low-power firmware, turbo and dynamic HWP boost disabled | Same, using the platform's supported controls |

Balanced and saver allow the CPU to scale down; no arbitrary frequency cap is
imposed. Firmware support determines which platform controls take effect.
These are hardware-informed policies, not measured battery-runtime guarantees;
Zen's profile behavior still needs live verification. Charge limits remain
75–80% on T490 and 79% on Zen in every mode. T490 keeps Wi-Fi power saving off
in all three modes to preserve its connection workaround. Generic
profiles do not enable these Intel-specific power controls.

Laptop and desktop profiles explicitly select `modules/hardware/suspend.nix`.
It enables systemd suspend without forcing a hardware sleep state; firmware and
the kernel choose s2idle/deep. Desktop retains its NVIDIA-specific
`SYSTEMD_SLEEP_FREEZE_USER_SESSIONS=false` workaround.

Use **Suspend** in the i3 or Hyprland session menu or use Plasma’s own power controls.
Blix Settings also provides the `blix-suspend` helper in i3 and Hyprland.
It checks that the active desktop's lock service holds its sleep delay inhibitor
before asking logind to suspend. `blix-suspend --check` only verifies readiness.
The X11 `xss-lock` service and the Hyprland `hypridle` service lock on logind's
PrepareForSleep event, covering lid-triggered suspends as well as UI requests.
Hypridle waits for Hyprland to report that the Wayland lock surface is active
before releasing its sleep inhibitor. Neither session adds an automatic idle
lock. Laptop lid-close handling is already declared
in `modules/hardware/power.nix`: suspend on battery or AC, and ignore the lid
while docked. Desktop lid handling stays disabled through capabilities.
Zen's journal confirms physical lid close/open and completed s2idle resumes;
physical verification of Hyprland and each other machine is separate
from evaluation/build tests.

Keyboard, mouse, touchpad, lid and Bluetooth policy live in separate files under
`modules/hardware/`. Natural scrolling applies to ordinary mice and all touchpads,
including external touchpads on desktops using the X11 environment.
The shared foundation includes only power and Bluetooth policy; the desktop
selects keyboard, mouse and touchpad policy through `modules/hardware/x11.nix`.
Pointing sticks and tablets retain their existing behavior. `hasTouchpad` enables
the additional tap and click defaults; scrolling can be overridden with
`services.libinput.touchpad.naturalScrolling`.

Hyprland swaps Left Alt and Left Super with Blarchy’s
`altwin:swap_lalt_lwin` option on every keyboard. Use Left Alt for the Super
shortcuts listed below and the left Windows key for ordinary Alt shortcuts.
Right Alt and Right Super keep their usual roles. i3 still binds Alt directly.
Plasma keeps its own keyboard settings.

`keyboards/mechanical.nix` normalizes the Mac-mode modifier positions on USB
keyboard `1fc9:e8c7` before the desktop applies its keymap. The key used for
Alt in i3 therefore runs Super shortcuts in Hyprland. Reconnect the keyboard
after the first activation to pick up its udev rule.

Display behavior and its dedicated hotplug service live in
`home/przvl/hardware/display.nix` and `display-hotplug.sh`. Display facts live in
`hosts/<host>/display.nix`, imported by the host's `home.nix`. Each host using the
X11 environment supplies `blix.display.primaryOutput`: an internal connector such
as `eDP-1` on a laptop, or a monitor connector such as `DP-1` on a desktop. Extended
layouts use preferred modes and place other connected monitors to the right of the
primary monitor. Mirrored layouts use `externalOutput` and
`additionalExternalOutputs`, with `mirrorMode` defaulting to `1920x1080`.
For each display, the helper selects the highest advertised refresh rate at the
chosen resolution: the preferred resolution for extended/undocked displays,
and `mirrorMode` for mirrored displays. Rates are selected independently, so a
slower monitor does not impose its rate on the others. `mirrorRate` defaults to
`null` for automatic selection; setting a value such as `"60"` explicitly pins
mirrored rates. If a driver rejects a selected rate, the helper retries the same
resolution with automatic refresh selection. It reapplies newly advertised
rates while ignoring duplicate events and changes to the active-mode marker.
`primaryScaleFrom` optionally sets a logical resolution
for the primary display outside mirrored operation. Hosts can override the
inherited layout, so a laptop can use extended monitors too.

`primaryRotation` accepts `"normal"`, `"left"`, `"right"`, or `"inverted"`.
Rotation is reapplied on startup and reconnect. `dpi` optionally sets X11,
Xft and GTK font/UI sizing; it defaults to `null` so existing hosts retain
their current sizing. Font changes may require restarting applications.
Rotation and DPI are host facts.
`primaryOutput = null` selects the first connected output at runtime.
`blankAfterSeconds` controls idle DPMS display power-off; `0` disables it.

A desktop's `display.nix` can be as small as:

```nix
{ ... }:
{
  blix.display.primaryOutput = "DP-1";
}
```

## Blix Settings

Open `blix-settings` from a terminal or launcher, or press Left Alt+S in either i3 or Hyprland. The app
detects the desktop at launch. Both sessions use Blarchy’s monochrome layout.
Hyprland adds glass and reads active shortcuts from the compositor. i3 reads
its generated bindings. Plasma uses KDE System Settings.
The i3 and Hyprland launchers share `home/przvl/environments/session-cleanup.sh`.
On logout they check which login owns the user manager environment before
stopping their services and clearing activation variables.

In `packaging/blix-settings/src/`, `reference.py` reads system information and
i3 shortcuts, and `widgets.py` provides shared GTK controls. The X11 and
Hyprland backends share mode and refresh-rate selection in `core.py`.

- Wallpaper saves a shared copy in `~/.config/blix/wallpaper.png` and applies it
  with feh on i3 or swaybg on Hyprland. The host image is the fallback.
- Time Zone uses timedated and applies system-wide, including Plasma. New
  installations start in America/New_York. Rebuilds preserve the selected zone.

- Display controls cover mirror/extend layouts, monitor positions, resolutions,
  each output's advertised refresh rates, rotation, scaling and brightness.
  Applying a layout starts a 15-second confirmation window. A separate watchdog
  restores the previous layout if it is rejected, times out or the app closes.
  i3 starts opaque by default. Turn on Window transparency for
  85% focused / 80% unfocused opacity and opaque Firefox video windows; off
  makes every window 100% opaque. The choice persists across sessions. Hyprland
  opacity is configured by the session and has no transparency control in Blix
  Settings.
  Night light has an on/off switch and a 0–100% intensity slider (6500K neutral
  to 2500K warm). i3 uses Gammastep; Hyprland uses Hyprsunset. Apply
  intensity saves the slider choice;
  switching off fully resets color adjustment. Choices persist across sessions.
  This requires display-driver gamma support.
- Audio controls select speakers and microphones, adjust volume and mute,
  play a test tone, and show an optional microphone level meter without recording.
- Bluetooth supports discovery, pairing confirmation, connection and forgetting
  devices. Networking supports Wi-Fi passwords, saved profiles and Ethernet
  status. Advanced Connections opens NetworkManager's editor for VPNs,
  enterprise authentication and detailed connection settings.
- Power shows battery and charge-limit information and offers locking and suspend.
  Automatic locking defaults to 10 minutes in Hyprland and off in i3. Each
  session remembers its own timer. i3 also has a separate screen-off delay.
  Input controls configure pointing-device
  speed, natural scrolling, touchpad tapping and keyboard repeat.

Nix supplies immutable, capability-based defaults in `~/.config/blix/defaults.json`.
User choices live separately in `~/.config/blix/settings.json`; Restore Defaults
removes the corresponding override. Each session remembers its own display, keyboard and
pointer preferences. i3 uses XRandR and XInput. Hyprland uses native compositor
commands and restores choices at login, on reload and when devices reconnect. NetworkManager owns Wi-Fi credentials and connection profiles;
BlueZ owns pairing records. Neither is copied into the settings file.

`blix-settings --demo` previews the interface with sample devices and in-memory
preferences. It does not change hardware or saved settings.

## Choosing a desktop

SDDM shows the session selector on its Breeze login screen. Pick a session,
enter your password and sign in. Log out to choose another. All three sessions
share the same home directory and applications. There is no automatic login.

| Session | Terminal | Launcher | Session controls |
| --- | --- | --- | --- |
| Minimal X11 (i3) | Alt+Enter | Alt+Space | Alt+Shift+Space |
| Hyprland | Super+Enter | Super+Space | Super+Shift+Space |
| Plasma (Wayland) | Konsole | Meta | Plasma application menu |

The i3 session follows Minarch. It uses Alacritty, dmenu, automatic splits,
i3bar, i3status and Picom with GLX and VSync. Alt+S opens Blix Settings,
Alt+V shows clipboard history, Alt+L locks and Alt+Shift+Q logs out.
The launcher starts the X11 services in `blix-session.target`, waits for
the xss-lock inhibitor and stops the target on exit. The display helper
uses the following variables from host options.

```text
BLIX_DISPLAY_LAYOUT
BLIX_PRIMARY_OUTPUT
BLIX_PRIMARY_ROTATION
BLIX_DISPLAY_DPI
BLIX_EXTERNAL_OUTPUT
BLIX_ADDITIONAL_EXTERNAL_OUTPUTS
BLIX_MIRROR_MODE
BLIX_MIRROR_RATE
BLIX_PRIMARY_SCALE_FROM
BLIX_WALLPAPER
```

Shared Firefox defaults select Tokyo Night (3.0) and DuckDuckGo for regular
and private searches, alongside the existing privacy settings. The theme is
automatically installed from Mozilla Add-ons and selected at browser startup.
The built-in VPN feature is always enabled, with its button beside Reload in
the navigation toolbar. Connecting the VPN remains a user choice.

Firefox's local Blix Video Opacity extension marks a window's title with
`[blix-video]` while its active tab plays an HTML video, including embedded
videos and private windows. Hyprland and Picom with transparency enabled make only marked Firefox
windows opaque;
pause, completion, navigation and tab switching restore ordinary transparency.
Tabs on x.com and its subdomains keep ordinary transparency, including when
they play videos in embedded frames. The detector also skips x.com documents.
The extension uses playback events and an idle-unloading background page, with
no polling or separate service. Shared Home Manager configuration loads its
immutable Nix package as a trusted built-in through Firefox AutoConfig; normal
addon signature checks and the web-content sandbox remain enabled. Its sources
live in `home/przvl/config/firefox/video-opacity/`; bump `manifest.json`'s version
when updating it. The isolated `firefox-video-opacity` check exercises playback,
window/tab/frame lifecycle, browser restarts and Picom's rendered opacity.

Firefox’s own window-close button is hidden by the shared `userChrome.css` on
all hosts and desktop environments. Desktop window controls and shortcuts remain
available. Restart Firefox after activation to load browser chrome changes.
Steam’s local desktop-entry override places it only in Games while preserving
its URL handlers, translations and Library/Store actions.

## Hyprland

The Blarchy-based session uses dwindle, spring animations, Capitaine cursors,
Wofi, Ghostty and a Quickshell bar on each output. Super+T toggles the bar
and gaps. Super+Shift+arrows tiles the focused window. Super+1 through 0
select workspaces 1 through 10 and adding Shift moves the focused window.
Super+V opens clipboard history, Super+N cycles night light, Super+L locks,
Super+S opens Blix Settings and Super+Shift+Q switches to TTY6. Select
**Sign out** in the session menu to return to SDDM.

HyprGlass is pinned in `packaging/hyprglass` and built against the selected
compositor. Keep the plugin revision compatible when upgrading Hyprland.
The session uses JetBrainsMono Nerd Font and applies glass to its Ghostty
launcher, Wofi, Blix Settings and the three bar panes. The system information
tab samples CPU, memory, storage, thermal and available GPU readings while open.
Laptop hotplug policy lives in `home/przvl/config/hyprland-monitors.lua`.
Without a saved layout the external monitor supplies the mirror source at its native resolution.
Unplugging restores the panel. Desktop keeps compositor defaults.

## KDE Plasma

Plasma uses its upstream Wayland session and System Settings. The package
selection keeps Dolphin, Konsole, Ark and Spectacle. It omits optional extras
such as Kontact, KMail, Elisa, Kate, Discover, remote desktop, additional
wallpapers and the browser integration package. See
`modules/desktop/picker.nix` for the exclusion list.
The shared GTK theme remains available. Plasma controls its own Qt styling,
display layout, notifications and screen locking.

## Login recovery

On the first deployment, prefer a staged boot with
`sudo nixos-rebuild boot --flake .#zen` (substitute the intended hostname).
Keep the previous generation available. If login fails, switch to a text
console with Ctrl+Alt+F3 and inspect `journalctl -b -u display-manager` and
`journalctl --user -b`. The previous generation is available in the boot menu.

## Adding a host

1. Create `hosts/<hostname>/` and generate its hardware module with
   `nixos-generate-config --show-hardware-config`.
2. Import the appropriate laptop or desktop profile and the hardware
   module from the host's `default.nix`. Supply any additional boot provider.
3. Set the hostname, the state version of that machine's installation, hardware
   quirks, capability overrides, and host-specific networking settings there.
   Connect its `home.nix` with `home-manager.users.przvl = import ./home.nix;`.
4. For the X11 environment, set `blix.display.primaryOutput` and any other display
   values in `display.nix`, and import that file from `home.nix`.
5. Register the host in `flake.nix`:

```nix
nixosConfigurations = {
  zen = mkHost { modules = [ ./hosts/zen ]; };
  t490 = mkHost { modules = [ ./hosts/t490 ]; };
};
```

Profiles choose capabilities; the host constructor chooses the package platform.

## Updating inputs and Nix

The flake follows `nixpkgs/nixos-unstable` and Home Manager follows the locked
nixpkgs revision. The common Nix module selects `pkgs.nixVersions.latest`, so
the rebuilt system uses the newest Nix package supplied by the locked nixpkgs
revision. Refresh and review the lockfile with:

```sh
nix flake update
nix eval .#nixosConfigurations.zen.config.nix.package.version --raw
```

Codex comes from the official Nixpkgs package collection and is installed by
Home Manager through `home/przvl/packages.nix`. Its version follows the
Nixpkgs revision pinned in `flake.lock`; there is no Codex-specific overlay or
release input. Update the `nixpkgs` input, validate, and rebuild to update it.

To build and inspect Codex independently:

```sh
nix build .#codex --no-link
nix run .#codex -- --version
```

When checking an update, also test ordinary `codex` startup: `codex --version`
and `codex --no-daemon` do not exercise background-server installation.

Ghostty comes from nixpkgs; the current lock supplies 1.3.1, the
[latest stable release](https://ghostty.org/download) checked on 2026-10-06.
Updating nixpkgs refreshes Ghostty along with the other distribution packages.
`packaging/ghostty/` backports the upstream Bash/ble.sh prompt fix to the
integration script while the terminal executable stays cached.
The wrapper preserves automatic shell integration and supplies `xdg-open` for
links; Firefox is also exported as the session's browser.
Home Manager configures Fastfetch in `home/przvl/programs/fastfetch.nix`.

## Validation

For very small, isolated, reversible documentation, comment, or presentation-only
application preference changes (such as Neovim line numbering), review the diff,
run `git diff --check`, and check the affected application setting when applicable.
Full flake evaluations, test suites and system builds are not required for these
edits, including presentation preferences in generated files. Use the full checks
below for configuration logic, system behavior, or uncertain wider impact; see
`AGENTS.md` for the scope rules.

`nix flake check` evaluates laptop and desktop fixtures. It checks generated user
configuration and overrides, compiles keyboard mappings, and runs display
hotplug regression checks.

When changing a profile, update the relevant tests, including `machine-profiles.nix` and
`session-settings.nix`. Keep the shared-foundation and environment-replacement
checks in `environment-composition.nix`.

For changes outside the lightweight exception, evaluate every host and run the
required full closure builds before activation:

```sh
nix flake check
nix flake check --all-systems --no-build
nix eval .#nixosConfigurations.zen.config.system.build.toplevel.drvPath --raw
nix eval .#nixosConfigurations.t490.config.system.build.toplevel.drvPath --raw
nix build .#nixosConfigurations.zen.config.system.build.toplevel --no-link
nix build .#nixosConfigurations.t490.config.system.build.toplevel --no-link
```

After reinstalling a host, copy its newly generated hardware configuration into
`hosts/<hostname>/hardware-configuration.nix` before building or activating the
flake. For zen, when `/etc/nixos/hardware-configuration.nix` describes the new
installation:

```sh
cp /etc/nixos/hardware-configuration.nix hosts/zen/hardware-configuration.nix
lsblk -f
```

Confirm that the module's root, EFI and swap UUIDs match the new filesystems.
The flake imports the repository's hardware module, not the one in `/etc/nixos`.
Old UUIDs can prevent `/boot` from mounting and the next generation from booting.
Keep the complete `.#zen` reference; a bare `#zen` starts a shell comment.

Only after the checks appropriate to the change succeed should a host be activated:

```sh
sudo nixos-rebuild switch --flake .#zen
```
