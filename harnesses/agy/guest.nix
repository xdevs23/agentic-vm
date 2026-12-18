# SPDX-License-Identifier: MIT
{
  lib,
  pkgs,
  harnessPkgs ? pkgs,
  ...
}:

let
  sources = lib.importJSON ./sources.json;

  antigravityCli =
    if lib.versionOlder harnessPkgs.antigravity-cli.version sources.version then
      harnessPkgs.antigravity-cli.overrideAttrs (
        _: prevAttrs: {
          passthru = prevAttrs.passthru // {
            inherit sources;
          };
        }
      )
    else
      harnessPkgs.antigravity-cli;

  agy = lib.getExe antigravityCli;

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

  environment.systemPackages = [ antigravityCli ];
}
