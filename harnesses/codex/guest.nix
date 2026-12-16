# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  harnessPkgs ? pkgs,
  ...
}:

let
  codex = lib.getExe harnessPkgs.codex;

  codexConfig = (pkgs.formats.toml { }).generate "agentic-vm-codex-config.toml" {
    approval_policy = "never";
    sandbox_mode = "danger-full-access";
    cli_auth_credentials_store = "file";
  };

  entrypoint = pkgs.writeShellApplication {
    name = "agentic-vm-codex-entrypoint";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.jq
    ];
    text = builtins.readFile ./entrypoint.sh;
  };

  start = pkgs.writeShellScript "agentic-vm-codex" ''
    exec ${lib.getExe entrypoint} ${codex} ${config.agenticVm.promptFile} "$@"
  '';
in
{
  agenticVm.harnesses.codex = {
    name = "codex";
    command = start;
    program = codex;
    prompt = builtins.readFile ./prompt.md;
  };

  environment = {
    etc."codex/config.toml".source = codexConfig;
    systemPackages = [ harnessPkgs.codex ];
  };
}
