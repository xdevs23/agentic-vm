# SPDX-License-Identifier: MIT
{
  lib,
  pkgs,
  ...
}:

let
  agy = lib.getExe pkgs.antigravity-cli;

  start = pkgs.writeShellScript "agentic-vm-agy" ''
    exec ${agy} --dangerously-skip-permissions "$@"
  '';
in
{
  nixpkgs.config.allowUnfreePredicate = lib.mkDefault (pkg: lib.getName pkg == "antigravity-cli");

  isolatedVm.session = {
    name = "agy";
    program = agy;
  };

  agenticVm = {
    command = start;
    promptSections = [ (builtins.readFile ./prompt.md) ];
  };

  environment.systemPackages = [ pkgs.antigravity-cli ];
}
