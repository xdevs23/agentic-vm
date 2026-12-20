# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.agenticVm;
  runtimeDir = config.isolatedVm.runtimeDir;

  harness = lib.types.submodule {
    options = {
      name = lib.mkOption {
        type = lib.types.str;
        description = "Command name of the harness, shown when its session exits.";
      };

      command = lib.mkOption {
        type = lib.types.path;
        description = "Program that starts the harness, with the arguments given to the launcher.";
      };

      program = lib.mkOption {
        type = lib.types.path;
        description = "Executable of the running harness process, which the memory rescue spares.";
      };

      prompt = lib.mkOption {
        type = lib.types.str;
        default = "";
        description = "Markdown the harness adds to the prompt after the part every agent gets.";
      };
    };
  };

  renderPrompt = pkgs.writeShellApplication {
    name = "agentic-vm-render-prompt";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.readFile ./render-prompt.sh;
  };

  promptText =
    let
      base =
        if cfg.basePrompt == "" || lib.hasSuffix "\n" cfg.basePrompt then
          cfg.basePrompt
        else
          "${cfg.basePrompt}\n";
    in
    pkgs.writeText "agentic-vm-prompt.md" (
      lib.concatStrings ([ base ] ++ lib.mapAttrsToList (_: entry: entry.prompt) cfg.harnesses)
    );

  extraPromptText = lib.optionalString (cfg.extraPrompt != "") (
    pkgs.writeText "agentic-vm-extra-prompt.md" "${lib.removeSuffix "\n" cfg.extraPrompt}\n"
  );

  harnessCommands = (pkgs.formats.json { }).generate "agentic-vm-harnesses.json" (
    lib.mapAttrs (_: entry: entry.command) cfg.harnesses
  );

  chooseEntrypoint = pkgs.writeShellApplication {
    name = "agentic-vm-entrypoint";
    runtimeInputs = [ pkgs.jq ];
    text = builtins.readFile ./entrypoint.sh;
  };

  renderPromptCommand = lib.concatStringsSep " " (
    [
      (lib.getExe renderPrompt)
      "${promptText}"
      "${runtimeDir}/facts"
      "${runtimeDir}/env"
      cfg.promptFile
      "/dev/dri"
    ]
    ++ lib.optional (extraPromptText != "") extraPromptText
  );

  session =
    if cfg.entrypoint != null then
      cfg.harnesses.${cfg.entrypoint}.command
    else
      pkgs.writeShellScript "agentic-vm-session" ''
        exec ${lib.getExe chooseEntrypoint} ${harnessCommands} ${config.isolatedVm.loginCommand} "$@"
      '';
in
{
  options.agenticVm = {
    harnesses = lib.mkOption {
      type = lib.types.attrsOf harness;
      default = { };
      description = "Agent harnesses installed in the guest, by the name --entrypoint takes.";
    };

    entrypoint = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Harness the session starts. Without one, the session takes it from a leading --entrypoint argument, and starts a login shell when there is none.";
    };

    basePrompt = lib.mkOption {
      type = lib.types.str;
      default = import ./prompt.nix {
        inherit lib;
        mountProject = config.isolatedVm.project.mount;
        writableStore = config.isolatedVm.writableStore;
        enableNix = config.nix.enable;
        enableGit = config.isolatedVm.git.enable;
      };
      description = "Base markdown prompt rendered for every agent before harness prompts.";
    };

    extraPrompt = lib.mkOption {
      type = lib.types.lines;
      default = "";
      description = "Additional markdown appended to the rendered agent prompt after base and harness prompts.";
    };

    unfreePackages = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Names of the unfree packages the harnesses install.";
    };

    promptFile = lib.mkOption {
      type = lib.types.str;
      default = import ./prompt-file.nix;
      readOnly = true;
      description = "Where the boot service writes the prompt with the facts of the VM.";
    };
  };

  config = {
    assertions = [
      {
        assertion = cfg.entrypoint == null || cfg.harnesses ? ${cfg.entrypoint};
        message = "agenticVm.entrypoint names no harness in agenticVm.harnesses.";
      }
    ];

    networking.hostName = "agentic-vm";

    nixpkgs.config.allowUnfreePredicate = pkg: builtins.elem (lib.getName pkg) cfg.unfreePackages;

    systemd.services.agentic-vm-render-prompt = {
      description = "Render the agentic-vm prompt";
      wantedBy = [
        "multi-user.target"
        "isolated-vm-session.service"
      ];
      after = [
        "isolated-vm-setup.service"
        "isolated-vm-voidport.service"
      ];
      before = [ "isolated-vm-session.service" ];
      unitConfig.RequiresMountsFor = [ runtimeDir ];
      serviceConfig = {
        Type = "oneshot";
        ExecStart = renderPromptCommand;
        RemainAfterExit = true;
      };
    };

    isolatedVm.session = {
      name = lib.mkIf (cfg.entrypoint != null) cfg.harnesses.${cfg.entrypoint}.name;
      command = session;
      programs = lib.mkIf (cfg.harnesses != { }) (
        lib.mapAttrsToList (_: entry: entry.program) cfg.harnesses
        ++ lib.optional (cfg.entrypoint == null) "${pkgs.bashInteractive}/bin/bash"
      );
    };

    environment.systemPackages = import ./agent-tools.nix {
      inherit pkgs;
      enableGit = config.isolatedVm.git.enable;
      enableNix = config.nix.enable;
    };
  };
}
