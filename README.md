# Aurora display patches for J516c

**Experimental.** On a 16-inch M3 Max MacBook Pro (J516c), the [frame-timeout build](https://github.com/tokii-doki/aurora/tree/4d8c865b0b3f35540481a7af5579316af6dbf81b) restored the 1440p60 HDMI display after each of two consecutive suspend-to-idle cycles. The internal panel and 4K60 USB-C monitor were also active after the second wake.

Earlier builds include the [HDMI-only baseline](https://github.com/tokii-doki/aurora/tree/04e28c5614edd3e50deed467f11222f4f5f4d606), [dual-display support](https://github.com/tokii-doki/aurora/tree/62261da7a229ef1a5af5fdc45ae2d025a2da60e8) and the [first wake fix](https://github.com/tokii-doki/aurora/tree/dbc06865fadb62b99c8eecf70b306c5a866729ed).

This series targets [Aurora testing at 13a5b03](https://github.com/aurora-silicon/nixos-aurora/tree/13a5b03e770e3bd51beb3c3919c21cd64a90f99b) with firmware 27.2 (26B123). Newer releases may already contain parts of the series.

## Display routing

- Give the first USB-C or Thunderbolt display the independent `dcpext1` controller. Keep `dcpext0` free for the built-in HDMI port.
- If an external display needs the last controller, USB-C and Thunderbolt have priority. Only a DP sink asserting hotplug or a requested DP tunnel can trigger the handover. An empty USB-C dock can keep its data connection.
- Wait for HDMI to release its CRTC. If it stays active or no other display claims the controller, check HDMI again. The kernel option `appledrm.j516c_typec_first=0` turns off this handover.
- On the wrong firmware, missing bootloader reservation or invalid routing data, the second controller stays disabled. The original controller can still drive one external screen.

The priority here controls allocation of display hardware. Desktop primary-screen and window-placement preferences are configured separately.

## Fixed HDMI after suspend-to-idle

The failing boot recorded link faults on the fixed HDMI output during `s2idle`. The firmware reported an unplug while the hotplug pin stayed high. Mode setting returned `80000104` with the display pipe off. Reconnecting the cable after a firmware transaction timed out did not recover the picture.

The ext272 driver normally leaves the processor running through light sleep. A stale connected flag can then suppress a fresh link request. On the J516c fixed output, the patch asks firmware to release the link before sleep, then sets up the output and checks the hotplug level on resume. It prevents DRM from replaying the old mode during resume. The compositor can set a mode when the display returns. The change skips active USB-C routes, handovers, idle outputs and deep sleep. A refused release can abort sleep, in which case the driver restores hotplug handling immediately.

### Brief disconnect after wake

With the first wake fix, the firmware accepted 2560×1440 after two successive light sleeps. About two seconds after the second wake the HDMI hotplug signal fell for 198 ms. The firmware dropped an accepted frame as the output powered off. The display came back, but its power request waited behind that frame. After ten seconds the driver marked the processor crashed.

The Aurora 7.4 backport keeps the frame watchdog running if HDMI is low when the desktop disables the output. On this J516c the signal can return before the desktop acts. The additional patch checks the drop already recorded by the interrupt handler until the driver successfully reconnects. That lets the watchdog retire the missing frame, advance the queue and retrain the link. USB-C routes retain their own handling.

### Hardware retest

The kernel log confirmed two `s2idle` cycles. Each time, the driver released the HDMI link and the firmware accepted 2560×1440 again on resume. Neither cycle logged a dropped frame or an IOMFB timeout. The earlier 198 ms hotplug drop did not recur, so recovery from that specific event remains covered by the replay tests.

## Patch order

| Patch | Source and application order |
| --- | --- |
| [hdmi.patch](patches/hdmi.patch) | [Acelogic, Aurora Linux #6277](https://github.com/aurora-silicon/linux/pull/6277), applied to [Linux de3d42b](https://github.com/aurora-silicon/linux/tree/de3d42b76e4f3aaf6b47159955504a79853859b9) |
| [j516c-two-displays.patch](patches/j516c-two-displays.patch) | Apply second to Linux. Adds independent USB-C routes, validation of firmware and shared switches, a suspend guard and HDMI handover. The hardware references for the second controller come from [jnchman, Aurora Linux #5977](https://github.com/aurora-silicon/linux/pull/5977). This series drives separate monitors and omits the merged-frame implementation. |
| [j516c-hdmi-wake.patch](patches/j516c-hdmi-wake.patch) | Apply third to Linux. Reuse the firmware 27 HDMI sleep release and reconnect helpers for the J516c ext272 light-sleep path. |
| [hdmi-watchdog-8534.patch](patches/hdmi-watchdog-8534.patch) | Apply fourth to Linux. [Aurora Linux #8534](https://github.com/aurora-silicon/linux/pull/8534) at [f9340bc](https://github.com/aurora-silicon/linux/commit/f9340bc81a642d24fe2c51a3816ac3cef6f4d6d5), RyanTheTide's 7.4 backport of [#8350](https://github.com/aurora-silicon/linux/pull/8350), including the fix and tests from [DarkSim-source](https://github.com/aurora-silicon/linux/issues/8336). |
| [j516c-hdmi-bounce.patch](patches/j516c-hdmi-bounce.patch) | Apply fifth to Linux. Keep the watchdog through a short hotplug drop on J516c and test both possible orderings of the rising edge and the desktop's power-off. |
| [apfs-7.4.patch](patches/apfs-7.4.patch) | [RyanTheTide, Aurora APFS #214](https://github.com/aurora-silicon/apfs/pull/214), applied separately to [APFS ceffd9e](https://github.com/aurora-silicon/apfs/tree/ceffd9e0f3ac4c07498fd773531749d392705839) to build the module on Linux 7.4 |

## Building a trial

Keep a working boot generation and Stage 2 image. To reproduce the build, copy this checkout beside the hardware files in a private copy of the pinned system flake, import `./aurora/module.nix` in its NixOS modules list, then run the following command from that flake.

```sh
nix build --no-write-lock-file .#nixosConfigurations.aurora.config.system.build.toplevel
```

The module overrides the kernel package selection. Inspect any existing kernel overrides first. Build the whole system so the kernel and Stage 2 device tree match. Keep the hardware configuration and firmware private.

To keep the patch series across normal rebuilds, copy `module.nix` and `patches/` into `/etc/nixos/j516c/` and include `imports = [ ./j516c/module.nix ];` in the attribute set in `owner.nix`. Use a single import. This pins a local copy. Recheck patch applicability when updating Aurora and keep a bootable generation for rollback.

## Host regression checks

The test-only [host-fixtures.patch](tests/host-fixtures.patch) updates two mock structures for the new handover fields. It is separate so the system module uses the exact build inputs. In a clean checkout of the pinned Linux source with all five Linux patches applied, set `series` to the absolute path of this repository and run the following.

```sh
git apply "$series/tests/host-fixtures.patch"
python3 tools/testing/selftests/drivers/gpu/apple-dcp/run.py
python3 tools/asahi/dcp-tunnel-prepare-tests.py
python3 tools/asahi/dcp-crtc-release-tests.py
python3 tools/asahi/dual-stream-pairing-tests.py
python3 tools/asahi/t8132-v27-connect-tests.py
python3 tools/asahi/dcp-hdmi-sleep-release-tests.py
python3 tools/asahi/dcp-hdmi-sleep-unplug-tests.py
python3 tools/asahi/dcp-hdmi-standby-hold-tests.py
python3 tools/asahi/dock-display-replug-tests.py
```

The test programs use synthetic hardware and need Python, Clang with sanitizers, LLVM, Make, Flex and Bison. The suite passed 125/125 tests. The dock replay also checks that removing the short-drop guard breaks the test. For a virtual ARM64 kernel with QEMU and the kernel build dependencies installed, run the dropped-frame tests separately.

```sh
python3 tools/testing/kunit/kunit.py run --arch arm64 --make_options LLVM=1 \
  --kunitconfig drivers/gpu/drm/apple/tests/topology.kunitconfig 'apple-dcp-dropped-swap*'
```

The 36 dropped-frame cases passed, including `unplugged_poweroff_fixed_hdmi_test` and `j516c_hdmi_hpd_returned_test`. These results do not verify physical link training or suspend and resume.

## Checks for this series

In the patch repository, the first two checks compile the driver's allocation, handover and s2idle routines against simulated hardware. The HDMI test covers repeated wake, cable removal, GPIO errors, concurrent handover, a refused suspend, a stuck link and the deep-sleep bypass.

The build check verifies both external controllers, their firmware gates in the built tree, the Apple DRM and APFS modules and the exact device tree embedded in Stage 2. It also compares the Apple DRM module in the initial boot image byte for byte with the system module. It needs `dtc`, `fdtget`, `fdtput`, `modinfo`, `zstd`, `cpio` and `nix-store`.

```sh
python3 tests/priority.py /path/to/patched/linux
python3 tests/hdmi_wake.py /path/to/patched/linux
python3 tests/check_build.py /path/to/result --verify-inputs
```

The optional `--verify-inputs` check compares the ordered display patches in the local Nix derivation with this checkout. It requires the derivation and source inputs to be available. The offline checks accepted the matching Stage 2 image and rejected an image with the HDMI-only tree. After boot, check the live tree and inspect the actual outputs with the laptop open, a USB-C display connected and a second display on the built-in HDMI port.

```sh
python3 tests/check_tree.py
kscreen-doctor -o
```

Expect a connected, enabled eDP panel, DisplayPort output and HDMI output. Verify the picture on each monitor, disconnect and reconnect each external screen, and check that an empty dock leaves HDMI alone. A successful Stage 2 commit alone does not establish that the monitors work.

After a user-initiated light sleep, check the screens again. Use the kernel log to distinguish light sleep from deep sleep and a monitor-only power change.

```sh
journalctl -k -b -g 'PM: suspend (entry|exit)|HDMI: (released fixed link|setting up|s2idle)|DP2HDMI HPD|pipe not enabled|swallowed swap|swap not completed|IOMFB transaction timed out'
```

For an attached HDMI display expect `suspend entry (s2idle)`, `released fixed link for s2idle`, output setup and `DP2HDMI HPD connected:1`. Keep both displays attached and verify a moving picture for at least 15 seconds after each of two cycles. A dropped frame can trigger `swap not completed, retraining the display`. A subsequent `IOMFB transaction timed out` is a failure. If the cable is removed during sleep, the USB-C monitor should stay usable and connecting HDMI later should work.

## Maintaining the patch series

Store the exact patches used for each trial, keep their order and upstream revisions documented, and push each change to `git@github.com:tokii-doki/aurora.git`. Verify the remote commit before the next test. Keep generated binaries, firmware, host settings and logs local.

## Licensing

The Linux and APFS patches retain the licenses and attribution of the files they modify. See [GPL v2](LICENSES/GPL-2.0.txt) and [MIT](LICENSES/MIT.txt). The Nix module is available under MIT.
