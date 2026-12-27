# Aurora display patches for J516c

A small NixOS module for the 16-inch MacBook Pro with M3 Max, board J516c. The base system is [Aurora testing at 13a5b03](https://github.com/aurora-silicon/nixos-aurora/tree/13a5b03e770e3bd51beb3c3919c21cd64a90f99b) with firmware 27.2 (26B123). These patches target that specific revision.

## HDMI baseline

Direct HDMI worked after booting this combination with the matching Stage 2 device tree. The internal panel ran at 120 Hz and the HDMI display at 2560×1440 at 60 Hz. This version shares one external controller between HDMI and USB-C. A second external monitor waits until the first disconnects.

| Patch | Source and application order |
| --- | --- |
| [hdmi.patch](patches/hdmi.patch) | [Acelogic, Aurora Linux #6277](https://github.com/aurora-silicon/linux/pull/6277), applied to [Linux de3d42b](https://github.com/aurora-silicon/linux/tree/de3d42b76e4f3aaf6b47159955504a79853859b9) |
| [apfs-7.4.patch](patches/apfs-7.4.patch) | [RyanTheTide, Aurora APFS #214](https://github.com/aurora-silicon/apfs/pull/214), applied separately to [APFS ceffd9e](https://github.com/aurora-silicon/apfs/tree/ceffd9e0f3ac4c07498fd773531749d392705839) to build the module on Linux 7.4 |

Keep a working boot generation and Stage 2 image. To reproduce the build, copy this checkout beside the hardware files in a private copy of the pinned system flake, import `./aurora/module.nix` in its NixOS modules list, then run the following command from that flake.

```sh
nix build --no-write-lock-file .#nixosConfigurations.aurora.config.system.build.toplevel
```

The module overrides the kernel package selection. Inspect any existing kernel overrides first. Build the whole system so the kernel and Stage 2 device tree match. Keep the hardware configuration and firmware private.

## Licensing

The Linux and APFS patches retain the licenses and attribution of the files they modify. See [GPL v2](LICENSES/GPL-2.0.txt) and [MIT](LICENSES/MIT.txt). The Nix module is available under MIT.
