#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the J516c allocator and handover from a patched Aurora source tree."""
import argparse
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linux", type=Path, help="patched Aurora Linux source")
    root = parser.parse_args().linux.resolve()
    # Use the pinned kernel's own production-function extractor and definitions.
    fixture = runpy.run_path(str(root / "tools/asahi/dual-stream-pairing-tests.py"))
    extract = fixture["function"]
    fabric = (root / "drivers/gpu/drm/apple/dcp-fabric.c").read_text()
    core = fixture["CORE"]
    code = fixture["PRE"].split("/* What apple_connector_atomic_best_encoder")[0]
    code += re.sub(r"^#include.*\n", "", fixture["HEADER"], flags=re.M)
    for name in fixture["NAMES"] + ["dcp_fabric_fixed_busy", "dcp_fabric_direct_available",
                                    "dcp_fabric_free_route", "dcp_fabric_ordered_dual_stream"]:
        code += extract(core, name)
    for name in ["DCP_HYBRID_SETTLE_MS", "DCP_HYBRID_COOLDOWN_MS"]:
        code += re.search(r"^#define " + name + r"\s+\d+\n", fabric, re.M).group()
    functions = ["dcp_typec_route_fixed_output_busy", "dcp_j516c_request_typec",
                 "dcp_typec_free_route", "dcp_j516c_yield_work"]
    harness = Path(__file__).with_suffix(".c").read_text()
    code += harness.replace("/* PRODUCTION */", "".join(extract(fabric, n) for n in functions))
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "priority.c"
        source.write_text(code)
        binary = source.with_suffix("")
        command = shlex.split(os.environ.get("HOSTCC", "clang"))
        command += ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", "-g",
                    "-Wno-unused-function", "-Wno-unused-parameter",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        subprocess.run(command + [str(source), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
