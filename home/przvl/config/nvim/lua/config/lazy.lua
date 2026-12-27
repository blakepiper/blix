local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  local lazyrepo = "https://github.com/folke/lazy.nvim.git"
  local out = vim.fn.system({ "git", "clone", "--filter=blob:none", "--branch=stable", lazyrepo, lazypath })
  if vim.v.shell_error ~= 0 then
    vim.api.nvim_echo({
      { "Failed to clone lazy.nvim:\n", "ErrorMsg" },
      { out, "WarningMsg" },
      { "\nPress any key to exit..." },
    }, true, {})
    vim.fn.getchar()
    os.exit(1)
  end
end
vim.opt.rtp:prepend(lazypath)

-- Config directories may be read-only. Keep the
-- declarative lockfile as the initial seed, but let lazy.nvim update its
-- working copy in Neovim's writable state directory.
local config_lockfile = vim.fn.stdpath("config") .. "/lazy-lock.json"
local lockfile = vim.fn.stdpath("state") .. "/lazy-lock.json"
if vim.fn.filereadable(lockfile) == 0 and vim.fn.filereadable(config_lockfile) == 1 then
  vim.fn.mkdir(vim.fn.fnamemodify(lockfile, ":h"), "p")
  vim.fn.writefile(vim.fn.readfile(config_lockfile), lockfile)
end

require("lazy").setup({
  lockfile = lockfile,
  rocks = { enabled = false }, -- This configuration has no LuaRocks dependencies.
  spec = {
    -- add LazyVim and import its plugins
    { "LazyVim/LazyVim", import = "lazyvim.plugins" },
    -- import/override with your plugins
    { import = "plugins" },
  },
  defaults = { lazy = false, version = false },
  checker = { enabled = true, notify = false },
  performance = {
    rtp = { disabled_plugins = { "gzip", "tarPlugin", "tohtml", "tutor", "zipPlugin" } },
  },
})
