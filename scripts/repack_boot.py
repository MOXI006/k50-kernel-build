#!/usr/bin/env python3
"""Rebuild a boot.img (header v4) by swapping only the kernel segment.

Keeps the stock ramdisk, cmdline, os_version, page size and boot signature
byte-for-byte identical, so the only thing that changes is the kernel.

Usage:
    repack_boot.py <stock-boot.img> <new-kernel.gz> <output-boot.img>
"""
import struct
import sys

PAGE = 4096


def align(x, p=PAGE):
    return (x + p - 1) // p * p


def parse(img):
    if img[:8] != b"ANDROID!":
        raise SystemExit("not an Android boot image")
    ks, rs, osv, hs = struct.unpack("<IIII", img[8:24])
    hv = struct.unpack("<I", img[40:44])[0]
    if hv < 3:
        raise SystemExit(f"header v{hv} not supported, need v3 or v4")
    cmdline = img[44:44 + 1536]
    sig_size = 0
    if hv >= 4:
        sig_size = struct.unpack("<I", img[44 + 1536:44 + 1536 + 4])[0]

    hdr_blocks = align(hs) // PAGE
    k_off = hdr_blocks * PAGE
    r_off = k_off + align(ks)
    s_off = r_off + align(rs)

    return {
        "hdr": bytearray(img[0:hs]),
        "hv": hv,
        "hs": hs,
        "osv": osv,
        "cmdline": cmdline,
        "kernel": img[k_off:k_off + ks],
        "ramdisk": img[r_off:r_off + rs],
        "signature": img[s_off:s_off + sig_size] if sig_size else b"",
        "kernel_size": ks,
        "ramdisk_size": rs,
        "sig_size": sig_size,
        "k_off": k_off, "r_off": r_off, "s_off": s_off,
    }


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    stock_path, kernel_path, out_path = sys.argv[1:4]

    info = parse(open(stock_path, "rb").read())
    kernel = open(kernel_path, "rb").read()

    print(f"stock : kernel {info['kernel_size']:,} B  ramdisk {info['ramdisk_size']:,} B  sig {info['sig_size']} B")
    print(f"new   : kernel {len(kernel):,} B  ({len(kernel) - info['kernel_size']:+,} B)")
    print(f"layout: kernel@{info['k_off']} ramdisk@{info['r_off']} sig@{info['s_off']}")

    # Rebuild the header with the new sizes, everything else untouched.
    hdr = bytearray(info["hdr"])
    struct.pack_into("<I", hdr, 8, len(kernel))
    struct.pack_into("<I", hdr, 12, info["ramdisk_size"])

    out = bytearray()
    out += hdr
    out += b"\x00" * (align(len(hdr)) - len(hdr))
    out += kernel
    out += b"\x00" * (align(len(kernel)) - len(kernel))
    out += info["ramdisk"]
    out += b"\x00" * (align(len(info["ramdisk"])) - len(info["ramdisk"]))
    if info["signature"]:
        out += info["signature"]

    # Sanity check: re-parse what we wrote.
    chk = parse(bytes(out))
    if chk["kernel"] != kernel:
        raise SystemExit("kernel payload mismatch after repack")
    if chk["ramdisk"] != info["ramdisk"]:
        raise SystemExit("ramdisk changed, refusing to write")
    if chk["cmdline"] != info["cmdline"]:
        raise SystemExit("cmdline changed, refusing to write")

    open(out_path, "wb").write(out)
    print(f"\nOK -> {out_path}  ({len(out):,} B)")
    print(f"   cmdline == stock: {chk['cmdline'] == info['cmdline']}")
    print(f"   ramdisk == stock: {chk['ramdisk'] == info['ramdisk']}")
    print(f"   header_version  : {chk['hv']}")


if __name__ == "__main__":
    main()
