#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read only the J516c display topology from a built DTB or the active Linux tree."""
import argparse
from pathlib import Path
import struct
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unpack(blob):
    """Walk the structure block of a version 17 flattened device tree."""
    magic, size, offset, strings = struct.unpack_from(">4I", blob)
    require(magic == 0xD00DFEED and size <= len(blob), "invalid DTB header")
    path = []
    data = {}
    while offset < size:
        tag, = struct.unpack_from(">I", blob, offset)
        offset += 4
        if tag == 1:
            end = blob.index(0, offset)
            path.append(blob[offset:end].decode())
            offset = (end + 4) & ~3
        elif tag == 2:
            path.pop()
        elif tag == 3:
            length, index = struct.unpack_from(">II", blob, offset)
            offset += 8
            start = strings + index
            key = blob[start:blob.index(0, start)].decode()
            data["/".join(path + [key])] = blob[offset:offset + length]
            offset = (offset + length + 3) & ~3
        elif tag == 9:
            return data
        elif tag != 4:
            raise ValueError("invalid DTB structure token")
    raise ValueError("missing DTB end token")


def verify(source):
    live = source.is_dir()
    if live:
        def read(name):
            prop = source / name.lstrip("/")
            return prop.read_bytes() if prop.is_file() else None
        handles = ("/" + str(p.relative_to(source)) for p in source.rglob("phandle"))
    else:
        props = unpack(source.read_bytes())
        read = props.get
        handles = (k for k in props if k.endswith("/phandle"))

    def get(name):
        data = read(name)
        require(data is not None, f"missing {name}")
        return data

    def cells(name):
        data = get(name)
        return list(struct.unpack(f">{len(data) // 4}I", data))

    def string(name):
        return get(name).rstrip(b"\0").decode()

    def check(name, value):
        actual = cells(name) if isinstance(value, list) else string(name)
        require(actual == value, f"unexpected {name}")

    require(string("/compatible").split("\0")[0] == "apple,j516c", "J516c required")
    primary = string("/aliases/dcpext0")
    second = string("/aliases/dcpext1")
    require(primary == "/soc/dcp@306c00000" and second == "/soc/dcp@44ac00000",
            "wrong aliases for external display processors")
    by_handle = {cells(k)[0]: k.removesuffix("/phandle") for k in handles}

    def ref(name):
        return by_handle[cells(name)[0]]

    check(primary + "/apple,connector-type", "HDMI-A")
    check(primary + "/apple,dptx-phy", [3])
    check(primary + "/mux-index", [0])
    check(second + "/apple,connector-type", "USB-C")
    require(read(second + "/hdmi-hpd-gpios") is None, "HDMI assigned twice")
    for gpio in ("hdmi-hpd-gpios", "hdmi-pwren-gpios", "dp2hdmi-pwren-gpios"):
        get(primary + "/" + gpio)
    controls = cells(primary + "/mux-controls")
    require(len(controls) == 20 and len(set(controls[:8:2])) == 4, "expected four muxes")
    check(second + "/mux-controls", controls[2:])
    phys = cells(primary + "/phys")
    check(second + "/phys", phys[2:])
    names = [f"typec{i}" for i in range(3)]
    names += [f"typec{i}-dpin{n}" for i in range(3) for n in range(2)]
    check(primary + "/mux-control-names", "\0".join(["dp-xbar"] + names))
    check(second + "/mux-control-names", "\0".join(names))
    for i in range(3):
        mux = controls[2 + 2 * i]
        require(controls[8 + 4*i:12 + 4*i] == [mux, 1, mux, 2], f"DP IN wiring {i}")
        require(controls[3 + 2*i] == 0 and phys[3 + 2*i] == 6, f"DP alt wiring {i}")
        require(by_handle[phys[2 + 2*i]] == string(f"/aliases/atcphy{i}"), f"DP PHY {i}")

    state = "okay" if live else "disabled"
    remote_ports = set()
    for i, node in enumerate((primary, second)):
        check(node + "/status", state)
        check(node + "/apple,dcp-index", [i + 1])
        check(node + "/apple,typec-dptx-phys", [0, 1, 2])
        check(node + "/apple,typec-mux-indices", [2*i] * 3)
        check(ref(node + "/power-domains") + "/label", f"dispext{i}_fe")
        check(ref(node + "/resets") + "/label", f"dispext{i}_cpu")
        check(ref(node + "/apple,pmp-report") + "/reg", [0x11 + i])
        check(ref(node + "/mboxes") + "/status", state)
        require(cells(node + "/apple,ext-idle-power")[1:] ==
                ([0xe34, 0xe58] if i else [0xab4, 0xad8]), "wrong retention words")
        if live:
            check(node + "/apple,t6031-dcpext-firmware-ready", [1])
            require(bool(cells(node + "/memory-region")), f"firmware missing for {node}")
        for child, sid, base in (("", 5, "44930c000" if i else "30530c000"),
                                 ("/piodma", 4, "449304000" if i else "305304000")):
            dart, stream = cells(node + child + "/iommus")
            path = by_handle[dart]
            require(stream == sid and path == "/soc/iommu@" + base, f"wrong DART for {node}{child}")
            check(path + "/status", state)
            check(path + "/apple,dma-range", [0x100, 0, 0x10, 0])
            if live and sid == 4:
                links = cells("/display-subsystem/iommus")
                require((dart, 0) in zip(links[::2], links[1::2]), "missing scanout mapping")
        for port in range(3):
            route = f"{node}/typec-routes/route@{port}"
            check(route + "/status", state)
            check(route + "/reg", [port])
            endpoint = route + "/port/endpoint"
            peer = ref(endpoint + "/remote-endpoint")
            require(peer.endswith(f"/port@3/endpoint@{i}"), f"wrong endpoint for {route}")
            require(ref(peer + "/remote-endpoint") == endpoint, f"one-way route {route}")
            connector = peer.rsplit("/", 1)[0]
            if not i:
                remote_ports.add(connector)
            else:
                other = ref(connector + "/endpoint@0/remote-endpoint")
                require(other == f"{primary}/typec-routes/route@{port}/port/endpoint",
                        f"crossed USB-C routes for port {port}")
    require(len(remote_ports) == 3, "expected three separate USB-C ports")
    print("PASS J516c HDMI, two independent display controllers, three USB-C ports and DP IN selectors")
    if live:
        print("PASS live firmware handoff and scanout mappings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, nargs="?", default=Path("/sys/firmware/devicetree/base"),
                        help="built DTB, or omit to verify the running tree")
    try:
        verify(parser.parse_args().tree)
    except (ValueError, KeyError, OSError, IndexError, struct.error) as error:
        sys.exit(f"FAIL {error}")
