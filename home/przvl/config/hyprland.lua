-- Load before configuring the plugin. Whitelist the glass-enabled app and layer surfaces.
hl.plugin.load("@HYPRGLASS@")
if hl.plugin.hyprglass then
  local hg = hl.plugin.hyprglass
  hg.config({
    enabled = false,
    default_theme = "dark",
    default_preset = "blix-glass",
    layers = { enabled = true },
  })
  hg.preset("blix-glass", {
    inherits = "pomme",
    blur_strength = 0.7,
    edge_thickness_px = 18,
    edge_height = 24,
    refraction_strength = 0.8,
    chromatic_aberration = 0.12,
    dark = {
      tint_color = 0x10182738,
      brightness = 0.85,
      contrast = 1.05,
      saturation = 1.0,
      adaptive_dim = 0.25,
    },
  })
  -- Shared material for the bar, launchers and Settings.
  hg.preset("blix-bar-glass", {
    inherits = "blix-glass",
    blur_strength = 0.25,
    edge_thickness_px = 5,
    edge_height = 8,
    refraction_strength = 0.25,
    chromatic_aberration = 0.02,
    dark = {
      tint_color = 0x10182718,
      brightness = 1.0,
      contrast = 1.0,
      saturation = 1.0,
      adaptive_dim = 0.08,
    },
  })
  for _, namespace in ipairs({ "blix-workspace-glass", "blix-clock-glass", "blix-controls-glass", "wofi" }) do
    hg.layer(namespace, {
      preset = "blix-bar-glass",
      mask_mode = "contour",
      mask_threshold = 0.05,
      mask_feather = 0.03,
    })
  end
end
hl.window_rule({
  name = "blix-settings-glass",
  match = { class = "^[.]blix-settings-wrapped$", title = "^Blix Settings$" },
  tag = "+hyprglass_enabled",
  opacity = "1.0 override 1.0 override 1.0 override",
})
hl.window_rule({
  name = "blix-settings-clear-material",
  match = { class = "^[.]blix-settings-wrapped$", title = "^Blix Settings$" },
  tag = "+hyprglass_preset_blix-bar-glass",
})
hl.window_rule({
  name = "ghostty-glass",
  match = { class = "^com[.]blix[.]ghostty-glass$" },
  tag = "+hyprglass_enabled",
  -- Ghostty supplies background alpha; preserve opaque, readable glyphs.
  opacity = "1.0 override 1.0 override 1.0 override",
})

hl.window_rule({
  name = "ghostty-clear-material",
  match = { class = "^com[.]blix[.]ghostty-glass$" },
  tag = "+hyprglass_preset_blix-bar-glass",
})

local exec = hl.dsp.exec_cmd

hl.env("XCURSOR_THEME", "capitaine-cursors")
hl.env("XCURSOR_SIZE", "24")
local normalGaps = {
  gaps_in = 5,
  gaps_out = { top = 4, right = 10, bottom = 10, left = 10 },
}

hl.config({
  -- Composite the pointer into each frame so docks cannot retain a stale cursor plane.
  cursor = { no_hardware_cursors = 1, enable_hyprcursor = false },
  general = {
    layout = "dwindle",
    gaps_in = normalGaps.gaps_in,
    gaps_out = normalGaps.gaps_out,
  },
  decoration = {
    active_opacity = 0.85,
    inactive_opacity = 0.80,
    rounding = 10,
  },
  dwindle = { force_split = 2, preserve_split = true },
  input = {
    -- Use the same physical shortcut key as i3 after device normalization.
    kb_options = "altwin:swap_lalt_lwin",
    natural_scroll = true,
    @TOUCHPAD_CONFIG@
    repeat_delay = 250,
    repeat_rate = 45,
  },
})

-- A short spring on entry, with a smaller travel distance for workspace changes.
hl.curve("windowSpring", { type = "spring", mass = 1, stiffness = 430, damping = 31 })
hl.curve("glide", { type = "bezier", points = { { 0.18, 0.85 }, { 0.25, 1 } } })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 3, spring = "windowSpring", style = "popin 82%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.5, bezier = "glide", style = "popin 94%" })
hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.6, bezier = "glide" })
hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.4, bezier = "glide" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 2.8, bezier = "glide", style = "slidefade 28%" })

hl.layer_rule({
  name = "wofi-glass",
  match = { namespace = "^wofi$" },
  blur = true,
  ignore_alpha = 0.0,
})
for _, namespace in ipairs({ "blix-workspace-glass", "blix-clock-glass", "blix-controls-glass" }) do
  hl.layer_rule({
    name = namespace,
    match = { namespace = "^" .. namespace .. "$" },
    blur = true,
    ignore_alpha = 0.0,
  })
end

@MONITOR_CONFIG@

hl.window_rule({
  name = "opaque-blix-video",
  match = { class = "^firefox$", title = "^\\[blix-video\\] " },
  opacity = "1.0 override 1.0 override 1.0 override",
})
hl.window_rule({
  name = "opaque-youtube",
  match = { class = "^chrome-www[.]youtube[.]com__-.*$" },
  opacity = "1.0 override 1.0 override 1.0 override",
})
hl.window_rule({
  name = "opaque-steam-games",
  match = { class = "^steam_app_.*$" },
  opacity = "1.0 override 1.0 override 1.0 override",
})

local launcher = "@LAUNCHER@"
local compact = false
local function sync_bar()
  hl.exec_cmd("@QUICKSHELL_BAR@ ipc call bar setHidden " .. tostring(compact))
end

-- A config reload restores normal gaps while Quickshell may still be running.
sync_bar()
function toggle_compact()
  compact = not compact
  hl.config({ general = compact and { gaps_in = 0, gaps_out = 0 } or normalGaps })
  sync_bar()
end
hl.bind("SUPER + T", toggle_compact, { description = "Toggle bar and window gaps" })

hl.bind("SUPER + Return", exec("@TERMINAL@"), { description = "Open Ghostty" })
hl.bind("SUPER + Space", exec(launcher), { description = "Open launcher" })
hl.bind("SUPER + D", exec(launcher), { description = "Open launcher" })
hl.bind("SUPER + SHIFT + Space", exec("@CONTROL_MENU@"), { description = "Open session menu" })
hl.bind("SUPER + S", exec("@BLIX_SETTINGS@"),
  { description = "Open Blix Settings" })
hl.bind("SUPER + F", exec("@NAUTILUS@"), { description = "Open Nautilus" })
hl.bind("SUPER + B", exec("@FIREFOX@"), { description = "Open Firefox" })
hl.bind("SUPER + SHIFT + B", exec("@FIREFOX_PRIVATE@"), { description = "Open private Firefox window" })
hl.bind("SUPER + Y", exec("@YOUTUBE@"), { description = "Open YouTube" })
hl.bind("SUPER + X", exec("@X@"), { description = "Open X" })
hl.bind("SUPER + C", exec("@CHATGPT@"), { description = "Open ChatGPT" })
hl.bind("SUPER + Q", hl.dsp.window.close(), { description = "Close window" })
-- Give an overlapping workspace move priority over the physical Q key.
local pending_tty
hl.bind("SUPER + SHIFT + code:24", function()
  if not hl.is_key_down(24) then return end
  for code = 10, 19 do
    if hl.is_key_down(code) then return end
  end
  local request = {}
  pending_tty = request
  hl.timer(function()
    if pending_tty ~= request then return end
    pending_tty = nil
    hl.exec_cmd("@CONTROL_MENU@ tty")
  end, { timeout = 180, type = "oneshot" })
end, { description = "Switch to TTY6" })
hl.bind("SUPER + P", hl.dsp.window.float(), { description = "Toggle floating" })
hl.bind("SUPER + SHIFT + F", hl.dsp.window.fullscreen(), { description = "Toggle fullscreen" })
hl.bind("SUPER + Tab", hl.dsp.focus({ workspace = "e-1" }), { description = "Previous workspace" })
hl.bind("SUPER + V", exec("@CLIPBOARD@"), { description = "Clipboard history" })
hl.bind("SUPER + N", exec("@NIGHTLIGHT@"), { description = "Cycle night light" })
hl.bind("SUPER + L", exec("@CONTROL_MENU@ lock"), { description = "Lock screen" })
hl.bind("switch:on:Lid Switch", exec("@LOCK_SESSION@"), { description = "Lock screen" })
hl.bind("SUPER + SHIFT + S", exec("@SCREENSHOT@"), { description = "Capture a region" })
hl.bind("Print", exec("@SCREENSHOT_FULL@"), { description = "Capture screen" })

local function tile_focused(axis, first)
  local window = hl.get_active_window()
  if not window or window.floating or window.fullscreen ~= 0 then return end

  local others = {}
  for _, other in ipairs(hl.get_windows()) do
    if other ~= window and other.mapped and not other.hidden and not other.floating
        and other.workspace.id == window.workspace.id then
      table.insert(others, other)
    end
  end
  if #others == 0 then return end

  -- A root tile spans either the full width or the full height.
  local left, right, above, below = false, false, false, false
  local at, size = window.at, window.size
  for _, other in ipairs(others) do
    left = left or other.at.x < at.x
    right = right or other.at.x + other.size.x > at.x + size.x
    above = above or other.at.y < at.y
    below = below or other.at.y + other.size.y > at.y + size.y
  end
  if (left or right) and (above or below) then
    hl.dispatch(hl.dsp.layout("movetoroot"))
  end

  -- Matching starts on the requested axis mean the split needs rotating.
  local other_start = math.huge
  for _, other in ipairs(others) do
    other_start = math.min(other_start, other.at[axis])
  end
  if window.at[axis] == other_start then
    hl.dispatch(hl.dsp.layout("togglesplit"))
  end
  if (window.at[axis] < others[1].at[axis]) ~= first then
    hl.dispatch(hl.dsp.layout("swapsplit"))
  end
end

for _, binding in ipairs({
  { "Left", "x", true }, { "Right", "x", false },
  { "Up", "y", true }, { "Down", "y", false },
}) do
  local key, axis, first = table.unpack(binding)
  hl.bind("SUPER + " .. key, hl.dsp.focus({ direction = key:lower() }), { description = "Focus " .. key })
  hl.bind("SUPER + SHIFT + " .. key, function() tile_focused(axis, first) end, { description = "Tile window " .. key })
end
for _, pair in ipairs({ { "Left", "-1" }, { "Right", "+1" } }) do
  hl.bind("SUPER + CTRL + " .. pair[1], hl.dsp.focus({ monitor = pair[2] }), { description = "Focus monitor " .. pair[1] })
  hl.bind("SUPER + CTRL + SHIFT + " .. pair[1], hl.dsp.window.move({ monitor = pair[2] }), { description = "Move to monitor " .. pair[1] })
end
-- XKB codes 10–19 are the number row (1–9, 0), independent of Shift.
for i = 1, 10 do
  local key = "code:" .. (9 + i)
  hl.bind("SUPER + " .. key, hl.dsp.focus({ workspace = i }), { description = "Show workspace " .. i })
  hl.bind("SUPER + SHIFT + " .. key, function()
    pending_tty = nil
    hl.dispatch(hl.dsp.window.move({ workspace = i }))
  end, { description = "Move focused window to workspace " .. i })
end

local function resize_focused(step)
  local window = hl.get_active_window()
  if not window or (window.fullscreen or 0) ~= 0 then return end
  local function resize(x, y)
    hl.dispatch(hl.dsp.window.resize({ x = x, y = y, relative = true }))
  end
  if window.floating then
    resize(step, step)
    return
  end

  -- Dwindle moves split boundaries. Probe their directions before committing
  -- the rest of the step, since either axis can be on the far side of a split.
  local before = window.size
  resize(1, 1)
  local after = window.size
  local function remaining(delta)
    if delta < 0 then return -step - 1 end
    if delta > 0 then return step - 1 end
    return 0
  end
  resize(remaining(after.x - before.x), remaining(after.y - before.y))
end

-- The main plus key is unshifted equal. Reserve Shift for application zoom.
for _, binding in ipairs({
  { "equal", 48, "equal" }, { "minus", -48, "minus" },
  { "KP_Add", 48, "equal" }, { "KP_Subtract", -48, "minus" },
}) do
  local key, step, zoom = table.unpack(binding)
  hl.bind("SUPER + " .. key, function() resize_focused(step) end,
    { repeating = true, description = step > 0 and "Grow focused window" or "Shrink focused window" })
  hl.bind("SUPER + SHIFT + " .. key, hl.dsp.send_shortcut({ mods = "CTRL", key = zoom }),
    { description = step > 0 and "Zoom in" or "Zoom out" })
end

hl.bind("SUPER + mouse:272", hl.dsp.window.drag(), { mouse = true, description = "Drag window" })
hl.bind("SUPER + mouse:273", hl.dsp.window.resize(), { mouse = true, description = "Resize window" })
hl.bind("XF86AudioRaiseVolume", exec("@VOL_UP@"), { repeating = true, locked = true, description = "Raise volume" })
hl.bind("XF86AudioLowerVolume", exec("@VOL_DOWN@"), { repeating = true, locked = true, description = "Lower volume" })
hl.bind("XF86AudioMute", exec("@MUTE@"), { locked = true, description = "Mute audio" })
hl.bind("XF86AudioMicMute", exec("@MIC_MUTE@"), { locked = true, description = "Mute microphone" })
hl.bind("XF86AudioPlay", exec("@PLAY_PAUSE@"), { locked = true, description = "Play or pause" })
hl.bind("XF86AudioNext", exec("@NEXT_TRACK@"), { locked = true, description = "Next track" })
hl.bind("XF86AudioPrev", exec("@PREVIOUS_TRACK@"), { locked = true, description = "Previous track" })
@BACKLIGHT_BINDINGS@
@STEAM_BINDING@
hl.on("hyprland.start", function()
  hl.exec_cmd("@SET_CURSOR@")
  hl.exec_cmd("@SESSION_START@")
  hl.exec_cmd("@START_BAR@")
  hl.exec_cmd("@MAKO@")
  hl.exec_cmd("@CLIPBOARD_TEXT_WATCH@")
  hl.exec_cmd("@CLIPBOARD_IMAGE_WATCH@")
end)