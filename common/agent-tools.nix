# SPDX-License-Identifier: MIT
{
  pkgs,
  enableGit ? true,
  enableNix ? true,
}:
[
  pkgs.diffutils
  (pkgs.python3.withPackages (
    ps: with ps; [
      numpy
      scipy
      pandas
      matplotlib
      requests
      pyyaml
      beautifulsoup4
      pathspec
    ]
  ))
  pkgs.ruby
  pkgs.nodejs
  pkgs.bun
  pkgs.go
  pkgs.rustc
  pkgs.cargo
  pkgs.perl
  pkgs.uv
  pkgs.pnpm
  pkgs.deno
  pkgs.jdk
  pkgs.gnumake
  pkgs.cmake
  pkgs.jq
  pkgs.yq
  pkgs.sqlite
  pkgs.imagemagick
  pkgs.ffmpeg
  pkgs.curl
  pkgs.wget
  pkgs.ripgrep
  pkgs.fd
  pkgs.file
  pkgs.zip
  pkgs.unzip
  pkgs.xxd
  pkgs.socat
  pkgs.gh
  pkgs.awscli2
]
++ pkgs.lib.optional enableNix pkgs.nix-prefetch-docker
++ pkgs.lib.optional enableGit pkgs.git-repo
++ [
  pkgs.bc
]
++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [
  pkgs.libnotify
]
