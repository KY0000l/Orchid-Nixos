{
  description = "Nix-nx2-emulators: Lichii and CheezyEmu packaged from their PGO AppImages";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      emulators = pkgs.callPackage ./package.nix { };
    in
    {
      packages.${system} = {
        inherit (emulators) lichii cheezyemu;
        default = emulators.lichii;
      };

      apps.${system} = {
        lichii = {
          type = "app";
          program = "${emulators.lichii}/bin/lichii";
        };
        cheezyemu = {
          type = "app";
          program = "${emulators.cheezyemu}/bin/cheezyemu";
        };
        default = self.apps.${system}.lichii;
      };

      # Adds pkgs.lichii and pkgs.cheezyemu
      overlays.default = final: _prev: {
        inherit (final.callPackage ./package.nix { }) lichii cheezyemu;
      };
    };
}
