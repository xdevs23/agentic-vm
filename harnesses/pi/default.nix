# SPDX-License-Identifier: MIT
{ pkgs }:
{
  guestModules = [ ./guest.nix ];

  launchExtension = pkgs.writeShellApplication {
    name = "agentic-vm-pi-launch";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.readFile ./launch.sh;
  };
}
