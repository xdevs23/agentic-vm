# SPDX-License-Identifier: MIT
{
  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs?ref=master";

    ultra-vm = {
      url = "github:xdevs23/ultra-vm";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      nixpkgs,
      ultra-vm,
      ...
    }:
    let
      lib = nixpkgs.lib;
      systems = builtins.attrNames ultra-vm.lib;

      harnessNames = builtins.attrNames (
        lib.filterAttrs (_: type: type == "directory") (builtins.readDir ./harnesses)
      );

      outputsFor =
        system:
        let
          pkgs = import nixpkgs { inherit system; };

          harnessPkgs = import nixpkgs {
            inherit system;
            config.allowUnfreePredicate =
              pkg:
              builtins.elem (lib.getName pkg) [
                "antigravity-cli"
                "claude-code"
              ];
          };

          toolset = ultra-vm.lib.${system}.toolset {
            configName = "agentic-vm";
            legacyConfigNames = [ "isolated-agent" ];
          };

          definitions = lib.genAttrs harnessNames (
            harnessName: import ./harnesses/${harnessName} { inherit pkgs; }
          );

          combineLaunchExtensions =
            extensions:
            if extensions == [ ] then
              null
            else
              pkgs.writeShellApplication {
                name = "agentic-vm-launch";
                text = lib.concatMapStrings (extension: ''
                  ${lib.getExe extension} "$@"
                '') extensions;
              };

          agentVm =
            {
              name,
              harnesses ? [ ],
              entrypoint ? null,
              guestModules ? [ ],
              specialArgs ? { },
              launchExtensions ? [ ],
              defaultDisplayPolicy ? null,
              enableGit ? null,
              mountProject ? null,
              writableStore ? null,
            }@args:
            let
              chosen = map (harnessName: definitions.${harnessName}) harnesses;
              stackOptions = removeAttrs args [
                "name"
                "harnesses"
                "entrypoint"
                "guestModules"
                "specialArgs"
                "launchExtensions"
              ];
            in
            toolset.stack (
              stackOptions
              // {
                inherit name;
                specialArgs = {
                  inherit harnessPkgs;
                }
                // specialArgs;
                guestModules = [
                  ./common/guest.nix
                  { agenticVm.entrypoint = entrypoint; }
                ]
                ++ lib.concatMap (definition: definition.guestModules) chosen
                ++ guestModules;
                launchExtension = combineLaunchExtensions (
                  lib.catAttrs "launchExtension" chosen ++ launchExtensions
                );
              }
            );

          harnesses = lib.genAttrs harnessNames (
            harnessName: arguments:
            agentVm (
              arguments
              // {
                harnesses = [ harnessName ];
                entrypoint = harnessName;
              }
            )
          );

          launchers =
            lib.mapAttrs (
              harnessName: build: (build { name = "agentic-vm-${harnessName}"; }).launcher
            ) harnesses
            // {
              custom = (agentVm { name = "agentic-vm-custom"; }).launcher;
              multi =
                (agentVm {
                  name = "agentic-vm-multi";
                  harnesses = harnessNames;
                }).launcher;
            };

          tools = removeAttrs toolset.packages [
            "isolated-vm"
            "isolated-vm-guest"
          ];
        in
        {
          lib = {
            inherit
              agentVm
              harnesses
              toolset
              tools
              ;
          };
          packages = tools // launchers;
        };

      perSystem = lib.genAttrs systems outputsFor;
    in
    {
      lib = {
        agentTools = pkgs: import ./common/agent-tools.nix { inherit pkgs; };
        perSystem = lib.mapAttrs (_: built: built.lib) perSystem;
      };

      packages = lib.mapAttrs (_: built: built.packages) perSystem;

      formatter = lib.genAttrs systems (system: nixpkgs.legacyPackages.${system}.nixfmt);
    };
}
