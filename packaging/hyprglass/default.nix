{ lib, fetchFromGitHub, mkHyprlandPlugin, wayland-scanner }:

mkHyprlandPlugin rec {
  pluginName = "hyprglass";
  version = "1.3.0";

  # The release branch targets Hyprland 0.57; update alongside Hyprland.
  src = fetchFromGitHub {
    owner = "hyprnux";
    repo = "hyprglass";
    rev = "11c0dd6a3f8ce7ecfb22471a67931244b24ce367";
    hash = "sha256-io8Tm/A4i+tY7ayospLF2LNRbu+k1BP/E/YE76xaXEs=";
  };

  nativeBuildInputs = [ wayland-scanner ];
  makeFlags = [ "HYPRGLASS_VERSION=${version}" ];
  enableParallelBuilding = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 hyprglass.so $out/lib/libhyprglass.so
    runHook postInstall
  '';

  meta = {
    description = "Liquid glass material for Hyprland windows";
    homepage = "https://github.com/hyprnux/hyprglass";
    license = lib.licenses.bsd3;
    platforms = lib.platforms.linux;
  };
}
