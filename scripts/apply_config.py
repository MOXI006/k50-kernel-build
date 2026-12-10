#!/usr/bin/env python3
"""Apply Droidspaces kernel requirements to the stock K50 defconfig.

Strategy: start from the device's own /proc/config.gz (stock_defconfig), so the
result stays as close to the vendor kernel as possible, then flip only the
options Droidspaces needs -- all of them covered by the kABI patches, so the
exported symbol CRCs do not move and stock vendor modules keep loading.

Refuses to enable CONFIG_CFS_BANDWIDTH / CONFIG_CGROUP_PIDS: those resize
scheduler and cgroup structures, no padding patch covers them, and stock vendor
modules would then refuse to load (device bootloops).
"""
import re
import sys

# The exact version string the vendor kernel reports, split as
#   5.10.66 + "-android12-9-00001-gd262b276948e-ab8291727"
# Reproduced verbatim so module vermagic matches byte for byte.
WANT_RELEASE = "5.10.66-android12-9-00001-gd262b276948e-ab8291727"
LOCALVERSION = WANT_RELEASE[len("5.10.66"):]

MUST = [
    "SYSVIPC", "POSIX_MQUEUE", "IPC_NS", "PID_NS",
    "DEVTMPFS", "NETFILTER_XT_MATCH_ADDRTYPE",
]

# Optional but recommended by the official Droidspaces docs (ABI-safe set).
RECOMMENDED = [
    "USER_NS",
    "IP6_NF_NAT", "IP6_NF_TARGET_MASQUERADE",
    "MACVLAN",
    "IP_NF_TARGET_REJECT", "IP6_NF_TARGET_REJECT",
    "NETFILTER_XT_TARGET_LOG", "NETFILTER_XT_MATCH_RECENT",
    "IP_SET", "IP_SET_HASH_IP", "IP_SET_HASH_NET", "NETFILTER_XT_SET",
    "TMPFS_POSIX_ACL", "TMPFS_XATTR",
]

# Never touch these.
FORBIDDEN = ["CFS_BANDWIDTH", "CGROUP_PIDS", "DEVTMPFS_MOUNT"]

# Turn off the automatic version suffixes so LOCALVERSION is final.
DISABLE = ["LOCALVERSION_AUTO", "MODULE_SCMVERSION"]

# The vendor config uses CONFIG_LTO_CLANG_FULL. Full LTO is one clang pass over
# the whole object graph: it needs more memory than the build host has (the
# runner gets OOM-killed right at the vmlinux.o link) and links serially for
# close to an hour. The community image that is known to boot on this exact
# board ships CONFIG_LTO_CLANG_THIN, which keeps CFI working, stays inside the
# runner's memory and lands the image size between the full-LTO and non-LTO
# builds. Choosing thin over full is a deliberate, evidence-backed trade.
LTO_SWITCH = [("LTO_CLANG_THIN", "y"), ("LTO_CLANG_FULL", "n")]

# Not present in the vendor config, but olddefconfig defaults it to y. MTK's
# printk-to-UART path pokes a UART that the bootloader has not clocked on this
# device; the first printk can then wedge the bus and the board hangs on the
# splash screen with no output at all. Stock runs without it, so we do too.
DISABLE += ["MTK_PRINTK_UART_CONSOLE"]

# The stock config was generated on Xiaomi's buildbot and asks genksyms to trim
# exports down to a whitelist file that only exists on that machine
# (/buildbot/src/.../abi_symbollist.raw) -- the build dies in autoksyms.h.
# Turning the trim off is also the *correct* setting for us: with it on, any
# symbol that only an out-of-tree vendor module uses counts as "unused" and gets
# unexported, so wlan/audio/camera modules would fail to resolve their symbols.
# Leaving every EXPORT_SYMBOL in place moves no struct layout and no CRC.
DISABLE += ["TRIM_UNUSED_KSYMS"]
CLEAR_STRINGS = ["UNUSED_KSYMS_WHITELIST"]


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: apply_config.py <path/to/.config> [--no-recommended]")
    path = sys.argv[1]
    skip_recommended = "--no-recommended" in sys.argv

    lines = read(path)
    index = {}
    for i, l in enumerate(lines):
        m = re.match(r"^(?:# )?CONFIG_([A-Za-z0-9_]+)(?: is not set|=(.*))?$", l)
        if m:
            index[m.group(1)] = i

    def set_opt(name, value):
        """value: 'y', 'n', or a quoted string."""
        entry = f"CONFIG_{name}={value}" if value != "n" else f"# CONFIG_{name} is not set"
        if name in index:
            lines[index[name]] = entry
        else:
            lines.append(entry)
            index[name] = len(lines) - 1
        return entry

    changes = []

    def note(name, before, after):
        if before != after:
            changes.append((name, before, after))

    def current(name):
        i = index.get(name)
        if i is None:
            return "(absent)"
        l = lines[i]
        if l.endswith("is not set"):
            return "n"
        if "=" in l:
            return l.split("=", 1)[1]
        return "?"

    want = []
    for n in MUST:
        want.append((n, "y", "MUST"))
    if not skip_recommended:
        for n in RECOMMENDED:
            want.append((n, "y", "recommended"))
    for n in FORBIDDEN:
        want.append((n, "n", "forbidden"))
    for n in DISABLE:
        why = "exports" if n in ("TRIM_UNUSED_KSYMS",) else "version"
        want.append((n, "n", why))
    for n in CLEAR_STRINGS:
        want.append((n, '""', "exports"))
    for n, v in LTO_SWITCH:
        want.append((n, v, "lto"))
    want.append(("LOCALVERSION", f'"{LOCALVERSION}"', "version"))

    for name, value, why in want:
        before = current(name)
        set_opt(name, value)
        note(f"{name} [{why}]", before, value)

    # Make sure LOCALVERSION_AUTO cannot sneak back in (kept out of the
    # change log above: it is already reported once).
    for n in DISABLE:
        set_opt(n, "n")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print("=== config changes applied ===")
    width = max((len(c[0]) for c in changes), default=10)
    for name, before, after in changes:
        print(f"  {name:<{width}}  {before:>28}  ->  {after}")
    if not changes:
        print("  (none -- already in target state)")
    print(f"\ntarget release string: {WANT_RELEASE}")
    print(f"LOCALVERSION set to  : {LOCALVERSION}")


if __name__ == "__main__":
    main()
