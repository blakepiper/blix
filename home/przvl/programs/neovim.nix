{ pkgs, ... }:

{
  # Keep the captured init.lua; generate only the Nix-specific tool adapter.
  home.packages = with pkgs; [
    neovim
    lua-language-server
    stylua
    shfmt
  ];

  home.file.".config/nvim" = {
    source = ../config/nvim;
    recursive = true;
  };

  # Mason's downloaded binaries are not NixOS packages. Supply the default
  # LazyVim language server and formatters through the system closure instead.
  home.file.".config/nvim/lua/plugins/nix.lua".text = ''
    return {
      { "mason-org/mason.nvim", enabled = false },
      { "mason-org/mason-lspconfig.nvim", enabled = false },
      {
        "neovim/nvim-lspconfig",
        opts = {
          servers = {
            lua_ls = {
              mason = false,
              cmd = { "${pkgs.lua-language-server}/bin/lua-language-server" },
            },
          },
        },
      },
      {
        "stevearc/conform.nvim",
        opts = {
          formatters = {
            stylua = { command = "${pkgs.stylua}/bin/stylua" },
            shfmt = { command = "${pkgs.shfmt}/bin/shfmt" },
          },
        },
      },
    }
  '';
}
