# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  harnessPkgs ? pkgs,
  ...
}:

let
  start = pkgs.writeShellScript "agentic-vm-pi" ''
    exec ${lib.getExe harnessPkgs.pi-coding-agent} --append-system-prompt ${config.agenticVm.promptFile} "$@"
  '';
in
{
  agenticVm.harnesses.pi = {
    name = "pi";
    command = start;
    program = lib.getExe harnessPkgs.nodejs;
    prompt = builtins.readFile ./prompt.md;
  };

  environment.systemPackages = [ harnessPkgs.pi-coding-agent ];
}
