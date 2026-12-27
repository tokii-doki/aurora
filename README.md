# Aurora display patches for J516c

**Experimental.** The goal is the internal panel plus two independent external displays on the 16-inch M3 Max MacBook Pro, board J516c. The new path needs a real boot with both monitors connected for hardware verification. The [HDMI-only baseline](https://github.com/tokii-doki/aurora/tree/04e28c5614edd3e50deed467f11222f4f5f4d606) is the fallback.

This series targets [Aurora testing at 13a5b03](https://github.com/aurora-silicon/nixos-aurora/tree/13a5b03e770e3bd51beb3c3919c21cd64a90f99b) with firmware 27.2 (26B123). Newer releases may already contain parts of the series.

## Display routing

- Give the first USB-C or Thunderbolt display the independent `dcpext1` controller. Keep `dcpext0` free for the built-in HDMI port.
- If an external display needs the last controller, USB-C and Thunderbolt have priority. Only a DP sink asserting hotplug or a requested DP tunnel can trigger the handover. An empty USB-C dock can keep its data connection.
- Wait for HDMI to release its CRTC. If it stays active or no other display claims the controller, check HDMI again. The kernel option `appledrm.j516c_typec_first=0` turns off this handover.
- On the wrong firmware, missing bootloader reservation or invalid routing data, the second controller stays disabled. The original controller can still drive one external screen.

The priority here controls allocation of display hardware. Desktop primary-screen and window-placement preferences are configured separately.

## Patch order

| Patch | Source and application order |
| --- | --- |
| [hdmi.patch](patches/hdmi.patch) | [Acelogic, Aurora Linux #6277](https://github.com/aurora-silicon/linux/pull/6277), applied to [Linux de3d42b](https://github.com/aurora-silicon/linux/tree/de3d42b76e4f3aaf6b47159955504a79853859b9) |
| [j516c-two-displays.patch](patches/j516c-two-displays.patch) | Apply second to Linux. Adds independent USB-C routes, validation of firmware and shared switches, a suspend guard and HDMI handover. The hardware references for the second controller come from [jnchman, Aurora Linux #5977](https://github.com/aurora-silicon/linux/pull/5977). This series drives separate monitors and omits the merged-frame implementation. |
| [apfs-7.4.patch](patches/apfs-7.4.patch) | [RyanTheTide, Aurora APFS #214](https://github.com/aurora-silicon/apfs/pull/214), applied separately to [APFS ceffd9e](https://github.com/aurora-silicon/apfs/tree/ceffd9e0f3ac4c07498fd773531749d392705839) to build the module on Linux 7.4 |

## Building a trial

Keep a working boot generation and Stage 2 image. To reproduce the build, copy this checkout beside the hardware files in a private copy of the pinned system flake, import `./aurora/module.nix` in its NixOS modules list, then run the following command from that flake.

```sh
nix build --no-write-lock-file .#nixosConfigurations.aurora.config.system.build.toplevel
```

The module overrides the kernel package selection. Inspect any existing kernel overrides first. Build the whole system so the kernel and Stage 2 device tree match. Keep the hardware configuration and firmware private.

## Host regression checks

The test-only [host-fixtures.patch](tests/host-fixtures.patch) updates two mock structures for the new handover fields. It is separate so the system module uses the exact build inputs. In a clean checkout of the pinned Linux source with both Linux patches applied, set `series` to the absolute path of this repository and run the following.

```sh
git apply "$series/tests/host-fixtures.patch"
python3 tools/testing/selftests/drivers/gpu/apple-dcp/run.py
python3 tools/asahi/dcp-tunnel-prepare-tests.py
python3 tools/asahi/dcp-crtc-release-tests.py
python3 tools/asahi/dual-stream-pairing-tests.py
python3 tools/asahi/t8132-v27-connect-tests.py
```

The test programs use synthetic hardware and need Python, Clang with sanitizers, LLVM, Make, Flex and Bison. The first run of the full suite with these fixture changes passed 125/125 tests. These results do not verify physical link training or suspend and resume.

## Checks for this series

In the patch repository, use the following checks with the patched Linux tree and a NixOS result. The first compiles the driver's own allocation and handover functions against simulated hardware. The second verifies both external controllers, their firmware gates in the built tree, the Apple DRM and APFS modules and the exact device tree embedded in Stage 2. It needs `dtc`, `fdtget`, `fdtput`, `modinfo` and `nix-store`.

```sh
python3 tests/priority.py /path/to/patched/linux
python3 tests/check_build.py /path/to/result
```

The test system built successfully. The offline checks accepted its matching Stage 2 image and rejected an image with the HDMI-only tree. After boot, check the live tree and inspect the actual outputs with the laptop open, a USB-C display connected and a second display on the built-in HDMI port.

```sh
python3 tests/check_tree.py
kscreen-doctor -o
```

Expect a connected, enabled eDP panel, DisplayPort output and HDMI output. Verify the picture on each monitor, disconnect and reconnect each external screen, and check that an empty dock leaves HDMI alone. A successful Stage 2 commit alone does not establish that the monitors work.

## Maintaining the patch series

Store the exact patches used for each trial, keep their order and upstream revisions documented, and push each change to `git@github.com:tokii-doki/aurora.git`. Verify the remote commit before the next test. Keep generated binaries, firmware, host settings and logs local.

## Licensing

The Linux and APFS patches retain the licenses and attribution of the files they modify. See [GPL v2](LICENSES/GPL-2.0.txt) and [MIT](LICENSES/MIT.txt). The Nix module is available under MIT.
