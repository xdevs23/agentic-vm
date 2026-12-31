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
    export AGY_CLI_FORCE_FILE_TOKEN_STORAGE="''${AGY_CLI_FORCE_FILE_TOKEN_STORAGE:-1}"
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

  environment.variables = {
    AGY_CLI_FORCE_FILE_TOKEN_STORAGE = "1";
  };
}
