# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  ...
}:

let
  start = pkgs.writeShellScript "agentic-vm-pi" ''
    exec ${lib.getExe pkgs.pi-coding-agent} --append-system-prompt ${config.agenticVm.promptFile} "$@"
  '';
in
{
  isolatedVm.session = {
    name = "pi";
    program = lib.getExe pkgs.nodejs;
  };

  agenticVm = {
    command = start;
    promptSections = [ (builtins.readFile ./prompt.md) ];
  };

  environment.systemPackages = [ pkgs.pi-coding-agent ];
}
