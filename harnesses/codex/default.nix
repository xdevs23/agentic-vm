# SPDX-License-Identifier: MIT
{ pkgs }:
{
  guestModules = [ ./guest.nix ];

  launchExtension = pkgs.writeShellApplication {
    name = "agentic-vm-codex-launch";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.readFile ./launch.sh;
  };
}
