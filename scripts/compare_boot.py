#!/usr/bin/env python3
"""Compare a rebuilt boot.img against the device's own stock boot.img.

Everything except the kernel payload has to survive the repack untouched: same
v4 header, same ramdisk bytes, same AVB signature area. Only kernel_size and the
kernel bytes themselves are expected to differ, and the kernel has to carry the
vendor's exact vermagic or the stock modules will not load.

usage: compare_boot.py stock-boot.img built-boot.img
"""
import gzip
import re
import struct
import sys

HDR = 1584          # boot_img_hdr_v4 up to and including signature_size
PAGE = 4096


def parse(path):
    with open(path, "rb") as f:
        blob = f.read()
    h = blob[:PAGE]
    if h[:8] != b"ANDROID!":
        raise SystemExit(f"{path}: not an Android boot image")
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from("<IIII", h, 8)
    reserved = struct.unpack_from("<IIII", h, 24)
    header_version, = struct.unpack_from("<I", h, 40)
    cmdline = h[44:44 + 1536].rstrip(b"\x00")
    signature_size, = struct.unpack_from("<I", h, 1580)

    off = PAGE
    kernel = blob[off:off + kernel_size]
    off += kernel_size
    ramdisk = blob[off:off + ramdisk_size]
    off += ramdisk_size
    signature = blob[off:off + signature_size]
    return {
        "size": len(blob),
        "kernel_size": kernel_size, "ramdisk_size": ramdisk_size,
        "os_version": os_version, "header_size": header_size,
        "reserved": reserved, "header_version": header_version,
        "cmdline": cmdline, "signature_size": signature_size,
        "kernel": kernel, "ramdisk": ramdisk, "signature": signature,
    }


def vermagic(kernel):
    """Pull the version string out of a (possibly gzip'd) arm64 Image."""
    raw = kernel
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    hits = re.findall(rb"5\.10\.66[ -~]{20,90}", raw)
    for h in hits:
        s = h.decode("latin-1")
        if "aarch64" in s or s.endswith("ab8291727"):
            return s.rstrip()
    return None


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    a, b = parse(sys.argv[1]), parse(sys.argv[2])
    bad = 0

    print(f"{'field':16} {'stock':>26}   {'built':>26}")
    for f in ("header_version", "header_size", "os_version", "cmdline",
              "reserved", "signature_size", "ramdisk_size", "size"):
        same = a[f] == b[f]
        mark = "OK  " if same else "DIFF"
        print(f"{f:16} {str(a[f]):>26}   {str(b[f]):>26}  {mark}")
        if not same:
            bad += 1

    for f, label in (("ramdisk", "ramdisk bytes"), ("signature", "AVB signature")):
        same = a[f] == b[f]
        print(f"{label:16} {'identical' if same else 'CHANGED':>26} "
              f"  ({len(a[f])} vs {len(b[f])} B)")
        if not same:
            bad += 1

    print(f"\nkernel payload   {len(a['kernel'])} B  ->  {len(b['kernel'])} B")
    va, vb = vermagic(a["kernel"]), vermagic(b["kernel"])
    print(f"vermagic stock   {va}")
    print(f"vermagic built   {vb}")
    if va != vb:
        print("  DIFF  the kernel would reject every stock vendor module")
        bad += 1
    else:
        print("  OK    byte-identical vermagic")

    print("\nRESULT:", "all checks passed" if not bad else f"{bad} check(s) failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
