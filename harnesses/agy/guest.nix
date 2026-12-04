# SPDX-License-Identifier: MIT
{
  lib,
  pkgs,
  ...
}:

let
  agy = lib.getExe pkgs.antigravity-cli;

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

  environment.systemPackages = [ pkgs.antigravity-cli ];
}
