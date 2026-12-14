#!/usr/bin/env python3
"""Abo Fles hooks: the loader. The hook lives in six parts next to this file (PARTS, in order); this file runs them, one after the other,
into its own namespace, so `abofles_hook` stays one module with every name the one-file hook had.

Why exec into one namespace and not six imports: the parts call each other's names freely, tests patch module globals (`H.STATE_DIR = …`)
and expect every function to see the patch, and tests load this module in isolation (a temp folder, a fresh module object). One shared
namespace keeps all of that exactly as it was. Each part is compiled through SourceFileLoader, so its bytecode is cached in __pycache__
on its own and only an edited part recompiles.

PART_STAMPS: (path, mtime_ns, size) of each part as this run loaded it; hooks/run.py keeps those exact bytes, joined in order, as the
last-good copy. Run as a script, the hook's main() runs as before (`python3 abofles_hook.py <mode>`).
"""
import importlib.machinery as _machinery
import os as _os

PARTS = ["abofles_hook_1_core.py", "abofles_hook_2_tasks.py", "abofles_hook_3_memo.py", "abofles_hook_4_gates.py",
         "abofles_hook_5_sessions.py", "abofles_hook_6_events.py"]
PART_STAMPS = []

for _name in PARTS:
    _path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), _name)
    _st = _os.stat(_path)
    _stem = _name[:-3]
    _code = _machinery.SourceFileLoader(_stem, _path).get_code(_stem)
    exec(_code, globals())
    PART_STAMPS.append((_path, _st.st_mtime_ns, _st.st_size))

del _name, _path, _st, _stem, _code, _machinery, _os
