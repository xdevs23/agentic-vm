# SPDX-License-Identifier: MIT
{
  lib,
  pkgs,
  harnessPkgs ? pkgs,
  ...
}:

let
  agy = lib.getExe harnessPkgs.antigravity-cli;

  start = pkgs.writeShellScript "agentic-vm-agy" ''
    exec ${agy} --settings '{"agentMode":""}' --dangerously-skip-permissions "$@"
  '';
in
{
  agenticVm = {
    harnesses.agy = {
      name = "agy";
      command = start;
      program = agy;
      prompt = builtins.readFile ./prompt.md;
    };
    unfreePackages = [ "antigravity-cli" ];
  };

  environment.systemPackages = [ harnessPkgs.antigravity-cli ];
}
