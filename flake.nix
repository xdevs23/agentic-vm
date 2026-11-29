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

          toolset = ultra-vm.lib.${system}.toolset {
            configName = "agentic-vm";
            legacyConfigNames = [ "isolated-agent" ];
          };

          harness =
            {
              name,
              guestModules ? [ ],
              specialArgs ? { },
              launchExtension ? null,
            }:
            toolset.stack {
              inherit name specialArgs launchExtension;
              guestModules = [ ./common/guest.nix ] ++ guestModules;
            };

          harnessFrom =
            definition:
            {
              name,
              guestModules ? [ ],
              specialArgs ? { },
            }:
            harness {
              inherit name specialArgs;
              guestModules = definition.guestModules ++ guestModules;
              launchExtension = definition.launchExtension or null;
            };

          harnesses = lib.genAttrs harnessNames (
            harnessName: harnessFrom (import ./harnesses/${harnessName} { inherit pkgs; })
          );

          launchers = lib.mapAttrs (
            harnessName: build: (build { name = "agentic-vm-${harnessName}"; }).launcher
          ) harnesses;

          tools = removeAttrs toolset.packages [
            "isolated-vm"
            "isolated-vm-guest"
          ];
        in
        {
          lib = {
            inherit
              harness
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
      lib = lib.mapAttrs (_: built: built.lib) perSystem // {
        agentTools = import ./common/agent-tools.nix;
      };

      packages = lib.mapAttrs (_: built: built.packages) perSystem;

      formatter = lib.genAttrs systems (system: nixpkgs.legacyPackages.${system}.nixfmt);
    };
}
