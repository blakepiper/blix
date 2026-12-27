# blix contributor guide

This repository is the declarative NixOS configuration for Blix machines and
the Home Manager configuration for the `przvl` user. It is structured for
multiple hosts; `zen`, `t490` and `desktop` are defined.
The Ryzen/NVIDIA desktop is installed with detected storage configuration.
On 2026-10-28, physical suspend/resume passed after a Desktop-only
`SYSTEMD_SLEEP_FREEZE_USER_SESSIONS=false` override on `systemd-suspend.service`
resolved the NVIDIA/Xorg pre-S3 stall. Journals confirm S3 entry and resume;
the user confirmed successful wake. Keep this workaround in the Desktop host.

## Global rules

- Whenever investigating or fixing any system issue on this machine, record the
  date, symptoms, relevant evidence, actions taken, and outcome in
  `/home/przvl/systemdebugging.md`.
- After each such investigation or fix, assess whether it should be captured
  declaratively in the next version of this machine's Nix flake. For this
  machine, that means considering the `#zen` configuration in this `blix`
  repository; record whether a flake change is needed and make the appropriate
  NixOS or Home Manager change when it is.

## Repository map

- `flake.nix` declares inputs, host outputs and per-platform checks.
  `lib/mk-host.nix` supplies the package platform and Home Manager
  NixOS module; each host explicitly imports its profile and hardware modules.
- `home/przvl/programs/fastfetch.nix` owns Fastfetch reporting. Codex comes from
  pinned Nixpkgs and is selected in `home/przvl/packages.nix`.
- `flake.lock` pins all flake inputs.
- `tests/` checks laptop and desktop defaults, environment replacement,
  overrides and display hotplug behavior. Its synthetic fixtures must never be
  activated.
- `profiles/workstation.nix` selects the foundation, desktop, boot defaults,
  latest pinned kernel and workstation Home Manager composition. Laptop and
  desktop profiles import it and supply capability defaults independently of
  CPU architecture. Every host imports one of those profiles.
- `modules/boot/uefi.nix` supplies optional PC boot defaults. Shared common
  modules do not select a bootloader or device kernel.
- `modules/common/default.nix` aggregates the shared system foundation: boot,
  locale, Nix, networking, users, command-line packages, capabilities and Home
  Manager integration. It does not select a desktop or user applications.
- `modules/desktop/picker.nix` selects SDDM and minimal Plasma. Keep exactly three login entries, i3 on X11, Hyprland and Plasma on Wayland.
- `modules/desktop/hyprland.nix` and `home/przvl/environments/hyprland.nix` supply the Blarchy-based session.
  `home/przvl/config/hyprland.lua` holds the compositor template.
  Hyprland's user module also loads the pinned `packaging/hyprglass` plugin,
  built against the selected compositor; glass is restricted to its Ghostty
  launcher, Blix Settings, Wofi and Quickshell's
  workspace, clock and controls panes (including their expanding menus). The session's CSS/QML supplies background alpha
  without fading text. Blix Settings uses the clear topbar preset and a focused
  Hyprland-only CSS treatment. Keep its X11 presentation independent. Update the compatible plugin
  revision with Hyprland.
  `home/przvl/config/hyprland-monitors.lua` owns native laptop hotplug mirroring:
  prefer an external source at its preferred mode; restore the internal panel
  on disconnect. Desktop without a primary connector keeps compositor defaults.
  Hyprland owns no login automation or user target.
  Both Blix launchers embed `home/przvl/environments/session-cleanup.sh` to
  release their services and activation environment while they own the login.
- `packaging/blix-settings/src/core.py` selects the session and owns X11 and
  shared controls. `hyprland.py` owns native display, input and shortcut queries.
  `reference.py` reads system information and i3 shortcuts. `widgets.py` supplies
  reusable GTK controls for `ui.py`. The `*_page.py` modules own display, input,
  power and audio UI behavior. `display.py` owns XRandR layout planning and
  shared mode selection.
  Keep display and input choices separate across sessions. A saved Hyprland
  layout takes precedence over automatic mirroring. Wallpaper and time zone are
  shared. `modules/common/locale.nix` seeds the zone for timedated on first boot.
- `modules/desktop/` supplies the optional X11/i3 session, desktop services,
  fonts and system utilities. Profiles select it explicitly.
- `modules/common/machine.nix` declares typed machine capabilities and passes
  user capabilities to Home Manager. Behavior must not branch on the machine type.
- `modules/hardware/` separates keyboard, mouse, touchpad, lid/power and
  Bluetooth policy. `default.nix` imports session-independent power and Bluetooth
  policy; `x11.nix` composes input policy for the desktop environment.
  Use the native keyboard scancodes across sessions.
  Hyprland alone uses Blarchy’s session-wide `altwin:swap_lalt_lwin` so Left Alt
  runs Super shortcuts on every keyboard. Keep i3’s direct Alt bindings.
- `modules/hardware/suspend.nix` enables workstation suspend and is selected by
  laptop/desktop profiles.
  `home/przvl/programs/power.nix` owns the shared workstation suspend launcher
  and desktop entry, with `blix-suspend` checking the session lock inhibitor.
- `modules/hardware/power-profiles/intel.nix` supplies reusable Intel HWP/TLP
  power profiles and tlp-pd, explicitly imported by Zen and T490. Host modules
  own charge limits, initial mode and CPU-policy exceptions. The battery popup
  and Blix Settings Power page share the daemon's current mode; confirmed user
  choices are saved and restored at login. Other profiles do not enable it.
- `hosts/<hostname>/default.nix` owns configuration specific to that machine
  and composes a machine profile, its generated hardware module, and genuinely
  device-specific settings.
- `hosts/<hostname>/hardware-configuration.nix` contains detected hardware;
  change it only when the machine's hardware or generated configuration
  intentionally changes.
- `home/przvl/base.nix` owns shared user identity, state version and capability
  options. `default.nix` selects the workstation environment for laptops and
  desktops.
- `home/przvl/environments/i3.nix` composes reusable X11 user services, helpers,
  Minarch bindings and the session launcher. Keep its services scoped to `blix-session.target`.
- `home/przvl/appearance.nix` owns the shared Tokyo Night GTK theme and Nerd
  fonts; application modules own their native palettes.
- Quickshell’s `shell.qml` hosts the separate workspace, clock, power, volume
  and system information components in `home/przvl/config/quickshell/`.
- `home/przvl/config/quickshell/system-info.py` owns portable read-only Linux
  telemetry for the Hyprland system-info tab. It samples only while open; vendor
  probes are optional and missing readings stay explicit.
- `home/przvl/config/` owns the Blix-derived i3, Picom, Neovim,
  and helper-script configuration.
- `home/przvl/hardware/` declares typed user capabilities and display options;
  `display-options.nix` provides shared display facts. `display.nix` owns the
  X11 display helper package and hotplug service. The X11
  display environment remains in `home/przvl/x11.nix`. `bluetooth.nix` binds the
  Blueman pairing agent to the i3 session without a tray dependency
  and disables unused tray plugins while preserving pairing and reconnects.
- `home/przvl/services/notifications.nix` supplies Dunst for all X11 sessions;
  Bluetooth status bubbles are icon-free and expire after two seconds, while
  pairing requests remain actionable.
- `hosts/desktop/brightness.nix` supplies the DDC/CI worker in i3. Desktop enables I2C access.
- `modules/desktop/steam.nix` supplies Steam on Zen and Desktop. Their home modules import `home/przvl/programs/steam.nix`.
  The Steam home module also supplies a Games-only desktop-entry override.
  Shared Picom rules keep Steam games opaque and allow eligible fullscreen games
  to bypass composition.
- `hosts/desktop/gpu.nix` enables Fastfetch GPU reporting.
- `hosts/<hostname>/home.nix` composes machine-dependent user settings and
  imports `display.nix` for connector, layout, rotation and DPI facts when using X11.

## Scope and ownership

- Select workstation applications in `home/przvl/default.nix`. Keep `base.nix` free of session and application policy.
- Put system-wide behavior that every Blix machine should have in the focused
  file under `modules/common/`; register new common modules in
  `modules/common/default.nix`.
- Keep optional desktop system behavior in `modules/desktop/` and reusable i3
  user-session composition in `home/przvl/environments/i3.nix`. Select these
  explicitly from profiles and user roots; do not branch on hostnames or machine
  type to choose an environment.
- Put only machine-dependent settings in `hosts/<hostname>/default.nix`:
  hostname, `system.stateVersion`, hardware quirks, device-specific power
  workarounds, and host-specific networking tweaks.
- Put machine-dependent user settings in `hosts/<hostname>/home.nix` or a focused
  file it imports, such as `display.nix`. Declare typed hardware options in
  `home/przvl/hardware/` and set them per host; do not branch on hostnames.
- Keep peripheral behavior in `modules/hardware/`; device-specific keyboard
  rules must match the device identity.
  Keep tmux as an unconfigured package without a Blix layout helper or config.
- Select refresh rates from the display's advertised modes at the configured
  resolution; preserve per-output selection instead of globally capping mirrors.
  Keep Bluetooth defaults capability-based and device pairing state on the host.
- Never duplicate common configuration into individual hosts. A future host
  should inherit a laptop or desktop profile and contain only its facts and
  exceptions.
- Keep machine-class defaults in `profiles/`; override typed
  `blix.machine` capabilities in the host's system module for hardware exceptions.
  Use the inherited capabilities in shared user configuration, not hostname checks.
- Never move generated hardware facts out of a host's
  `hardware-configuration.nix`.
- Keep package names inside the existing `with pkgs;` package lists. Do not add
  a package that a `programs.*`/`services.*` module or `fonts.packages` already
  installs.
- Reference executables in generated configuration by store path
  (`${pkgs.foo}/bin/foo`), never by bare name. A multi-command script should
  use `pkgs.writeShellApplication` with `runtimeInputs` instead.
- Keep the X11 session and display environment in `home/przvl/x11.nix`; keep
  host-specific connector names in `hosts/<hostname>/display.nix` rather than
  branching on hostnames in shared user configuration.
- Preserve `system.stateVersion` and `home.stateVersion`. Change either only as
  part of an explicit, researched state-version migration.
- Do not edit `flake.lock` unless the requested work includes changing or
  updating a flake input.
- Avoid broad formatting or structural rewrites when a focused edit is enough.
  Preserve unrelated user changes already present in the worktree.
- Keep this guide and `README.md` aligned when module ownership or environment
  selections change.

## Working procedure

1. Inspect `git status` and the relevant configuration before editing.
2. For regressions, inspect recent commits and available system or user journal
   logs before selecting a fix. Prefer evidence from the running host over
   assumptions about service behavior.
3. Make the smallest declarative change that addresses the request. Do not add
   imperative setup steps when a NixOS or Home Manager option exists.
4. Review the diff for accidental changes and run the required validation.
5. Activate only a configuration that has evaluated successfully.
6. Commit and push the scoped result as described below.

## Validation

Use lightweight validation for very small, isolated, reversible changes limited
to documentation, comments, or presentation-only application preferences, such
as Neovim absolute versus relative line numbering:

- Review the scoped diff and run `git diff --check`.
- For an application preference, run a relevant syntax/configuration check or
  directly verify the affected behavior.
- Do not run full flake checks, all-host/all-system evaluations, or full system
  closure builds for these edits. A presentation preference being in a generated
  file does not by itself require those checks.
- Report the focused validation performed and briefly state why it is sufficient.

Use the full validation below for changes to Nix logic or module composition,
packages, services, boot/login, session startup, networking/security, hardware,
or application/script logic beyond an isolated presentation preference. Also
use it when there is concrete uncertainty about wider impact; a small diff in
these areas does not qualify for the lightweight exception.

For changes outside that exception, check the patch and evaluate every host:

```bash
git diff --check
nix flake check
nix flake check --all-systems --no-build
```

Tests describe the current profile selections. When intentionally changing a
profile's environment, update its fixture settings and expectations, including
checks in `tests/machine-profiles.nix` and `tests/session-settings.nix`.
Preserve the shared-foundation and environment-replacement coverage in
`tests/environment-composition.nix`.

`nix flake check` evaluates each entry in `nixosConfigurations`, so it covers
new hosts automatically. To evaluate a single host while iterating:

```bash
  nix eval .#nixosConfigurations.zen.config.system.build.toplevel.drvPath --raw
  nix eval .#nixosConfigurations.t490.config.system.build.toplevel.drvPath --raw
  nix eval .#nixosConfigurations.desktop.config.system.build.toplevel.drvPath --raw
```

For changes outside the lightweight exception that affect boot, login, the
desktop session, systemd units, packages, or generated files, also realize the
full system closure:

```bash
  nix build .#nixosConfigurations.zen.config.system.build.toplevel --no-link
  nix build .#nixosConfigurations.t490.config.system.build.toplevel --no-link
```

Run narrower checks when they add confidence, such as inspecting an evaluated
option or using an application's configuration validator. Report any check that
could not be run and why; do not describe an unrun check as passing.

## Activation and recovery

Select the flake output that matches the target machine. For `zen`, apply a
verified configuration with:

```bash
sudo nixos-rebuild switch --flake .#zen
```

- Do not attempt to bypass an interactive sudo prompt. If credentials are not
  available, leave the repository ready and provide the exact activation
  command.
- Do not reboot unless the user explicitly requests it or the requested change
  cannot take effect safely without one.
- Treat display-manager, compositor, PAM, bootloader, networking, and remote
  access changes as high-risk. Check the relevant journal after activation and
  preserve a usable TTY or previous boot generation for recovery.

Useful diagnostics for login and desktop-session failures include:

```bash
journalctl --user -b --no-pager
loginctl list-sessions
```

## Git delivery

After completing and validating a request:

- Autonomously commit only the files changed for that request with a concise
  imperative commit message.
- Never include unrelated pre-existing worktree changes in the commit.
- Push the current branch to its configured upstream without force-pushing.
- Confirm the final branch status. If a safe scoped commit or push is not
  possible, stop and report the reason instead of disturbing other work.
