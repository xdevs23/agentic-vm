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
  agenticVm.harnesses.pi = {
    name = "pi";
    command = start;
    program = lib.getExe pkgs.nodejs;
    prompt = builtins.readFile ./prompt.md;
  };

  environment.systemPackages = [ pkgs.pi-coding-agent ];
}
