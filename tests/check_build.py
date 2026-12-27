#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify a NixOS test system and its combined Aurora Stage 2 image offline."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check_tree import require, verify


def capture(*args):
    return subprocess.check_output(args, text=True).strip()


def check_initrd(initrd, gpu):
    # The pinned Aurora boot image loads Apple DRM before mounting the root
    # filesystem. Different builds can have exactly the same module version.
    with initrd.open("rb") as stream, subprocess.Popen(
            ["zstd", "-dc"], stdin=stream, stdout=subprocess.PIPE) as unpack:
        try:
            early = subprocess.check_output(
                ["cpio", "--quiet", "-i", "--to-stdout", "*/appledrm.ko"], stdin=unpack.stdout)
        finally:
            unpack.stdout.close()
        require(unpack.wait() == 0, "could not decompress the Aurora initrd")
    require(early == gpu.read_bytes(), "the initrd Apple DRM module is missing or differs")


def check(system, stage):
    tree = system / "dtbs/apple/t6031-j516c.dtb"
    verify(tree)
    for name in ("kernel", "initrd", "bin/switch-to-configuration"):
        require((system / name).stat().st_size > 0, f"empty {name}")
    require(b"independent USB-C and DP tunnel scanout" in (system / "kernel").read_bytes(),
            "kernel lacks the second display gate")
    modules, = (system / "kernel-modules/lib/modules").iterdir()
    gpu = modules / "kernel/drivers/gpu/drm/apple/appledrm.ko"
    for driver in (gpu, modules / "extra/apfs.ko"):
        require(capture("modinfo", "-F", "vermagic", driver).split()[0] == modules.name,
                f"wrong module version for {driver.name}")
    require("j516c_typec_first:" in capture("modinfo", "-F", "parm", gpu),
            "missing HDMI handover option")
    require(b"HDMI: released fixed link for s2idle" in gpu.read_bytes(),
            "Apple DRM lacks the J516c HDMI s2idle release")
    check_initrd(system / "initrd", gpu)
    print("PASS kernel, initrd, APFS, Apple DRM, USB-C priority and HDMI wake code")
    if stage is None:
        closure = capture("nix-store", "--query", "--requisites", system)
        stage, = (Path(s) for s in closure.splitlines() if s.endswith("-aurora-stage2"))
    require((system / "aurora-dtb-abi").read_text().strip() == (stage / "dtb-abi").read_text().strip(),
            "Stage 2 and kernel device tree ABI mismatch")
    manifest = json.loads((stage / "manifest.json").read_text())
    payload = (stage / "boot.bin").read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    require(digest == manifest["sha256"] == (stage / "boot.bin.sha256").read_text().strip(),
            "bad Stage 2 digest")
    require("apple,j516c" in manifest["boards"] and len(payload) == manifest["bytes"],
            "wrong Stage 2 board list or size")
    # Match the Stage 2 builder's symbol removal and eight-byte alignment.
    with tempfile.TemporaryDirectory() as work:
        copy = Path(work) / "board.dtb"
        copy.write_bytes(tree.read_bytes())
        if "__symbols__" in capture("fdtget", "-l", copy, "/").splitlines():
            subprocess.run(["fdtput", "-r", copy, "/__symbols__"], check=True)
        subprocess.run(["fdtput", "-c", copy, "/__symbols__"], check=True)
        packed = subprocess.check_output(["dtc", "-q", "-a", "8", "-I", "dtb", "-O", "dtb", copy])
        require(payload.count(packed) == 1, "Stage 2 does not embed exactly one matching J516c tree")
    print("PASS matching Stage 2 tree, ABI and SHA-256", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path, help="NixOS result symlink or store path")
    parser.add_argument("--stage", type=Path, help="Stage 2 store path, otherwise query the closure")
    args = parser.parse_args()
    try:
        check(args.system.resolve(strict=True), args.stage)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"FAIL {error}")
