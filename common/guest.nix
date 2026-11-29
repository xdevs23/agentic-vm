# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.agenticVm;

  renderPrompt = pkgs.writeShellApplication {
    name = "agentic-vm-render-prompt";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.readFile ./render-prompt.sh;
  };

  promptText = pkgs.writeText "agentic-vm-prompt.md" (
    lib.concatStrings ([ (builtins.readFile ./prompt.md) ] ++ cfg.promptSections)
  );

  session = pkgs.writeShellScript "agentic-vm-session" ''
    ${lib.getExe renderPrompt} ${promptText} ${config.isolatedVm.runtimeDir}/facts ${cfg.promptFile}
    exec ${cfg.command} "$@"
  '';
in
{
  options.agenticVm = {
    command = lib.mkOption {
      type = lib.types.path;
      default = config.isolatedVm.loginCommand;
      defaultText = lib.literalExpression "config.isolatedVm.loginCommand";
      description = "Program that starts the harness, with the arguments given to the launcher.";
    };

    promptSections = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Markdown the harness adds to the prompt after the part every agent gets.";
    };

    promptFile = lib.mkOption {
      type = lib.types.str;
      default = import ./prompt-file.nix;
      readOnly = true;
      description = "Where the session writes the prompt with the facts of the VM before it starts the harness.";
    };
  };

  config = {
    networking.hostName = "agentic-vm";

    isolatedVm.session.command = session;

    environment.systemPackages = import ./agent-tools.nix pkgs;
  };
}
