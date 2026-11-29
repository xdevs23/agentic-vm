# SPDX-License-Identifier: MIT
{ pkgs }:
{
  guestModules = [ ./guest.nix ];

  launchExtension = pkgs.writeShellApplication {
    name = "agentic-vm-cc-launch";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.python3
    ];
    text = builtins.replaceStrings [ "@slugTool@" ] [ "${./project-slug.py}" ] (
      builtins.readFile ./launch.sh
    );
  };
}
