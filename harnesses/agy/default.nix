# SPDX-License-Identifier: MIT
{ pkgs }:
let
  plugin = pkgs.runCommand "agentic-vm-agy-plugin" { } ''
    mkdir -p $out/rules $out/hooks
    cp ${./plugin.json} $out/plugin.json
    cp ${./hooks.json} $out/hooks.json
    cp ${./hooks/host-reports.py} $out/hooks/host-reports.py
    printf '@[agentic-vm](%s)\n' ${import ../../common/prompt-file.nix} > $out/rules/AGENTS.md
  '';
in
{
  guestModules = [ ./guest.nix ];

  launchExtension = pkgs.writeShellApplication {
    name = "agentic-vm-agy-launch";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.replaceStrings [ "@plugin@" ] [ "${plugin}" ] (builtins.readFile ./launch.sh);
  };
}
