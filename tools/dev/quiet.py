"""Runs a command at the lowest priority and on a few processors only, and what it starts too, so that
somebody who plays on this PC does not notice it.

usage: quiet.py <program> [argument...]
"""
import ctypes
import os
import subprocess
import sys

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.GetCurrentProcess.restype = ctypes.c_void_p
kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
me, many = kernel.GetCurrentProcess(), os.cpu_count() or 4
few = max(2, many // 4)
if not kernel.SetPriorityClass(me, 0x40):  # IDLE_PRIORITY_CLASS: the children get it too
    sys.exit(f"no lower priority: {ctypes.get_last_error()}")
if not kernel.SetProcessAffinityMask(me, ((1 << few) - 1) << (many - few)):  # the last ones; inherited as well
    sys.exit(f"no fewer processors: {ctypes.get_last_error()}")
sys.exit(subprocess.run(sys.argv[1:]).returncode)
