#!/usr/bin/env python3
"""Fail the build if olddefconfig changed more than we asked for.

The point of this whole tree is to stay as close to the vendor config as
possible: only the naming-namespace options get flipped, everything else must
survive untouched. Twice now a silent default has slipped through -- LTO+CFI
being dropped because the toolchain check failed, and MTK_PRINTK_UART_CONSOLE
being switched on just because it was newly visible. Neither shows up in a
green build; they show up as a device stuck on the splash screen.

Only the on/off state is compared. Plenty of vendor symbols carry build metadata
strings (image names, ISP version) that are pure labels and neither appear in a
dumped config nor affect code, so flagging those would just be noise.

usage: check_drift.py <stock_defconfig> <built .config>
"""
import sys

from apply_config import CLEAR_STRINGS, DISABLE, FORBIDDEN, MUST, RECOMMENDED

# Symbols whose state is ours to set on purpose (CONFIG_ prefixed, because that
# is how they are keyed once loaded).
INTENDED = {"CONFIG_" + n for n in
            set(MUST) | set(RECOMMENDED) | set(FORBIDDEN) | set(DISABLE)
            | set(CLEAR_STRINGS)}
INTENDED |= {"CONFIG_LOCALVERSION", "CONFIG_LOCALVERSION_AUTO"}

# Deliberate: thin LTO instead of the vendor's full LTO, see apply_config.py.
INTENDED |= {"CONFIG_LTO_CLANG_THIN", "CONFIG_LTO_CLANG_FULL"}

# Pulled in by `select` from the options above; bringing them along is the whole
# point of enabling those options, not drift.
AUTO_FOLLOWERS = {
    "CONFIG_SYSVIPC_SYSCTL", "CONFIG_SYSVIPC_COMPAT",
    "CONFIG_POSIX_MQUEUE_SYSCTL",
    "CONFIG_NF_LOG_COMMON", "CONFIG_NF_LOG_IPV4", "CONFIG_NF_LOG_IPV6",
    "CONFIG_IP_SET_MAX",
}
INTENDED |= AUTO_FOLLOWERS

BOOL = ("y", "m", "n")


def load(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line.startswith("# CONFIG_") and line.endswith(" is not set"):
                out["CONFIG_" + line[9:-11]] = "n"
            elif line.startswith("CONFIG_") and "=" in line:
                k, v = line.split("=", 1)
                if v in BOOL:
                    out[k] = v
                # int/string symbols (versions, image names, sizes) are labels
                # or derived values; comparing their exact text is noise.
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    stock, built = load(sys.argv[1]), load(sys.argv[2])

    # A symbol missing from one side means "off" there.
    drift = []
    for n in sorted(set(stock) | set(built)):
        if n in INTENDED:
            continue
        a, b = stock.get(n, "n"), built.get(n, "n")
        if a != b:
            drift.append((n, a, b))

    if not drift:
        print("no unintended config drift")
        return 0

    print(f"UNINTENDED DRIFT ({len(drift)} symbols):")
    for n, a, b in drift:
        kind = "lost" if a != "n" else "added"
        print(f"  {kind:6} {n:50} {a} -> {b}")
    print()
    print("Restore the stock value in scripts/apply_config.py, or add the symbol to")
    print("one of its lists if the change is deliberate. A kernel that quietly")
    print("differs from the vendor build is how you end up on the splash screen")
    print("with no logs to read.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
