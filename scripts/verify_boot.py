#!/usr/bin/env python3
"""Post-flash smoke test: did the new kernel come up, and do vendor modules load?

The whole point of the kABI work is that the stock vendor modules keep loading.
An image that boots but silently rejects them looks fine on screen while wifi,
audio and camera are dead, so check it explicitly rather than trusting the
home screen.

usage: verify_boot.py <adb.exe path>
"""
import subprocess
import sys

CHECKS = [
    ("kernel release", "uname -r"),
    ("kernel build", "uname -v"),
    ("android up", "getprop sys.boot_completed"),
    ("SysV IPC shm", "cat /proc/sys/kernel/shmmax"),
    ("mq queues", "cat /proc/sys/fs/mqueue/queues_max"),
    ("devtmpfs", "grep -c devtmpfs /proc/filesystems"),
    ("loaded modules", "lsmod | wc -l"),
    ("module errors", "dmesg | grep -ci 'module.*verification failed\\|no symbol version\\|disagrees about version'"),
    ("page size", "getconf PAGE_SIZE"),
]


def main():
    adb = sys.argv[1] if len(sys.argv) > 1 else "adb"
    print(f"{'check':18} value")
    for label, cmd in CHECKS:
        r = subprocess.run([adb, "shell", cmd], capture_output=True, text=True, timeout=60)
        val = (r.stdout or r.stderr).strip().replace("\n", " | ")[:70]
        print(f"{label:18} {val or '(empty)'}")

    print("\nvendor module sample:")
    r = subprocess.run([adb, "shell",
                        "ls /vendor/lib/modules/ 2>/dev/null | head -5"], capture_output=True,
                       text=True, timeout=60)
    print("  " + (r.stdout.strip().replace("\n", "  ") or "(not readable without root)"))
    print("\nExpect: release 5.10.66-android12-9-00001-gd262b276948e-ab8291727,")
    print("        android up = 1, shmmax present, module errors = 0.")


if __name__ == "__main__":
    main()
