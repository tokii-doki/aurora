#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual ext272 s2idle callbacks against the kernel HDMI fixture."""
import argparse
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import tempfile


def once(text, key):
    if text.count(key) != 1:
        raise ValueError(f"expected exactly one {key!r}")
    return text.split(key)


def build_source(root):
    tools = root / "tools/asahi"
    hdmi = runpy.run_path(str(tools / "dcp-hdmi-sleep-release-tests.py"))
    helpers = runpy.run_path(str(tools / "dcp-hdmi-sleep-unplug-tests.py"))
    extract, block = hdmi["extract"], helpers["block"]
    apple = root / "drivers/gpu/drm/apple"
    driver = apple / "dcp.c"
    ext = apple / "dcp-t6030-ext272.inc"
    # Keep the kernel's mutex, HPD-low and firmware release models. Substitute
    # the real reconnect routine so that GPIO errors follow the driver too.
    prefix, _ = once(hdmi["HARNESS"], "static void dcp_fixed_hdmi_reconnect(")
    before, after = once(prefix, "struct apple_dcp {")
    fixture = Path(__file__).with_suffix(".c").read_text()
    fields, rest = once(fixture, "/* END FIELDS */")
    prefix = before + fields + after
    # Record the disconnect preconditions at the instant of the firmware RPC.
    prefix = prefix.replace("disconnects++;", """
        assert(the_dcp->s2r_hdmi_irq_disabled && !the_dcp->typec_work_enabled);
        assert(the_dcp->v27_hpd_low_ms == DCP_V27_EXT_WITHDRAW_MS);
        disconnects++;""")
    code = [extract(driver, "void", name) for name in (
        "dcp_s2r_hdmi_irq_disable", "dcp_s2r_hdmi_irq_enable", "dcp_fixed_hdmi_reconnect")]
    code += [extract(hdmi["FABRIC"], "int", "dcp_fabric_hdmi_sleep_release"),
             extract(hdmi["V27"], "bool", "dcp_v27_hdmi_replug"),
             extract(ext, "void", "dcp_ext272_hdmi_restore"),
             extract(ext, "int", "dcp_ext272_hdmi_s2idle")]
    # Execute both real callback prefixes, cutting off only the unrelated
    # deep-sleep stop and restart code. A fall-through has its own result.
    suspend = extract(ext, "int", "dcp_ext272_suspend")
    resume = extract(ext, "int", "dcp_ext272_resume")
    code.append(once(suspend, "x->steps_len = 0;")[0] + "return DEEP;\n}\n")
    code.append(once(resume, "if (!x->running || !x->stopped")[0] + "return NO_RESTORE;\n}\n")
    complete = extract(driver, "void", "dcp_platform_complete")
    code.append("static void complete(struct apple_dcp *dcp) {\n" +
                block(complete, complete.index("if (dcp && dcp->ext272)")) + "\n}\n")
    timeout = re.search(r"^#define DCP_V27_EXT_WITHDRAW_MS\s+\d+$", driver.read_text(), re.M)
    return timeout.group() + "\n" + prefix + rest.replace("/* PRODUCTION */", "\n".join(code))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linux", type=Path, help="patched Aurora Linux source")
    code = build_source(parser.parse_args().linux.resolve())
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "hdmi_wake.c"
        source.write_text(code)
        binary = source.with_suffix("")
        cc = shlex.split(os.environ.get("HOSTCC", "clang"))
        subprocess.run(cc + ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", "-g",
                             "-Wno-unused-parameter", "-Wno-unused-variable",
                             "-Wno-unused-but-set-variable", "-fsanitize=address,undefined",
                             "-fno-sanitize-recover=all", str(source), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
