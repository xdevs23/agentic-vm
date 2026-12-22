# SPDX-License-Identifier: MIT
{
  config,
  lib,
  pkgs,
  harnessPkgs ? pkgs,
  ...
}:

let
  cfg = config.agenticVm.cc;
  runtimeDir = config.isolatedVm.runtimeDir;

  claudeCodeManifest = {
    version = "2.1.355";
    platforms = {
      darwin-arm64 = {
        binary = "claude.zst";
        checksum = "ab57703c66f6da53767aba34309ba69dea142dcc1a39bd4845878ec6db94b026";
      };
      linux-arm64 = {
        binary = "claude.zst";
        checksum = "95a32606169178802aeb6196df14ba3b79dab9ce77c7d10e7ca36f8dbe2ee869";
      };
      linux-x64 = {
        binary = "claude.zst";
        checksum = "e0e4c62c5d9c9ae6b8c66104ab3dedca89d8b702fddd21a219a44e4a57a18426";
      };
    };
  };

  claudeCode =
    if lib.versionOlder harnessPkgs.claude-code.version claudeCodeManifest.version then
      harnessPkgs.claude-code.override { manifest = claudeCodeManifest; }
    else
      harnessPkgs.claude-code;

  vmHostPlugin = pkgs.runCommand "agentic-vm-host-plugin" { } ''
    cp -r ${./vm-host} $out
    chmod -R u+w $out
    cp -r ${config.isolatedVm.reportLibrary} $out/hooks/report
  '';

  entrypoint = pkgs.writeShellApplication {
    name = "agentic-vm-cc-entrypoint";
    runtimeInputs = [ pkgs.coreutils ];
    text = builtins.readFile ./entrypoint.sh;
  };

  start = pkgs.writeShellScript "agentic-vm-cc" ''
    export CLAUDE_CODE_PLUGIN_DIRS="${vmHostPlugin}''${CLAUDE_CODE_PLUGIN_DIRS:+:$CLAUDE_CODE_PLUGIN_DIRS}"
    exec ${lib.getExe entrypoint} ${lib.getExe cfg.package} ${config.agenticVm.promptFile} \
      --dangerously-skip-permissions "$@"
  '';

  runningExecutable = pkgs.runCommand "agentic-vm-claude-executable" { } ''
    bin=${cfg.package}/bin
    if [ -e "$bin/.claude-wrapped" ]; then
      ln -s "$bin/.claude-wrapped" $out
    else
      ln -s "$bin/claude" $out
    fi
  '';

  setupScript = pkgs.writeShellScript "agentic-vm-cc-setup" ''
    set -eu
    mkdir -p /root/.claude
    if [ -r ${runtimeDir}/claude.json ]; then
      cp ${runtimeDir}/claude.json /root/.claude.json
      chmod 600 /root/.claude.json
    fi
  '';
in
{
  options.agenticVm.cc = {
    package = lib.mkOption {
      type = lib.types.package;
      default = claudeCode;
      defaultText = lib.literalMD "`harnessPkgs.claude-code` (at least `${claudeCodeManifest.version}`)";
      description = "Claude Code build the harness starts.";
    };
  };

  config = {
    agenticVm = {
      harnesses.cc = {
        name = "claude";
        command = start;
        program = "${runningExecutable}";
        prompt = builtins.readFile ./prompt.md;
      };
      unfreePackages = [ "claude-code" ];
    };

    systemd.services.agentic-vm-cc-setup = {
      description = "Copy the host's claude.json into the guest";
      wantedBy = [ "multi-user.target" ];
      after = [ "isolated-vm-setup.service" ];
      requires = [ "isolated-vm-setup.service" ];
      before = [ "isolated-vm-session.service" ];
      requiredBy = [ "isolated-vm-session.service" ];
      unitConfig.RequiresMountsFor = [ runtimeDir ];
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${setupScript}";
        RemainAfterExit = true;
      };
    };

    environment.systemPackages = [ cfg.package ];

    environment.variables = {
      IS_SANDBOX = "1";
      CLAUDE_CODE_SANDBOXED = "1";
      CLAUDE_CODE_EVEN_MORE_DANGEROUSLY_SKIP_PERMISSIONS = "1";
    };
  };
}
