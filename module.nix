# SPDX-License-Identifier: MIT
# For the Aurora testing revision in README.md, on J516c only.
{ lib, pkgs, ... }:
{
  # Apply the Linux 7.4 compatibility fix to the out-of-tree APFS module.
  nixpkgs.overlays = lib.mkAfter [
    (_: prev: {
      aurora-apfs-engine = prev.aurora-apfs-engine.overrideAttrs (old: {
        patches = (old.patches or [ ]) ++ [ ./patches/apfs-7.4.patch ];
      });
    })
  ];

  # This linux-asahi wrapper passes _kernelPatches to its two kernel builds.
  # Adding the same diffs via boot.kernelPatches would apply them twice.
  boot.kernelPackages = lib.mkForce (pkgs.linux-asahi.override {
    _kernelPatches = [
      { name = "j516c-hdmi-6277"; patch = ./patches/hdmi.patch; }
      { name = "j516c-two-displays"; patch = ./patches/j516c-two-displays.patch; }
      { name = "j516c-hdmi-wake"; patch = ./patches/j516c-hdmi-wake.patch; }
      { name = "hdmi-watchdog-8534"; patch = ./patches/hdmi-watchdog-8534.patch; }
      { name = "j516c-hdmi-bounce"; patch = ./patches/j516c-hdmi-bounce.patch; }
    ];
  });
  system.nixos.tags = [ "j516c-watchdog" ];
}
