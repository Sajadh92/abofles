"""Hook launcher: imports abofles_hook so Python caches its bytecode in hooks/__pycache__.
abofles_hook.py is a small loader that runs the hook's parts (abofles_hook_1_core.py … abofles_hook_6_events.py, in order) into one
namespace; each part's bytecode is cached on its own, so running the hook does not recompile the whole hook on every tool call.
After a good import it keeps a last-good copy (~/.abofles/last-good/abofles_hook.py: the parts joined in order, mtime = the newest
part's): a live edit that does not load (a syntax error in any part) runs that copy instead, with one warning line on stderr, so the
gates never all turn off at once. A loader without PART_STAMPS (the old one-file hook) is kept as that one file."""
import os
import sys
import types

sys.dont_write_bytecode = False  # the hook environment sets PYTHONDONTWRITEBYTECODE=1; the cache is the point of this file
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "abofles_hook.py")
GOOD = os.path.join(os.environ.get("ABOFLES_LAST_GOOD") or os.path.join(os.path.expanduser("~"), ".abofles", "last-good"), "abofles_hook.py")
sys.path.insert(0, HERE)


def file_stamp(path):
    """(mtime_ns, size) of a file, or None."""
    try:
        s = os.stat(path)
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def src_stamp():
    """(mtime_ns, size) of the live file, or None."""
    return file_stamp(SRC)


LOADED = src_stamp()  # the live file as this run imported it: the one-file stamp when the module carries no PART_STAMPS


def loaded_parts():
    """[(path, mtime_ns, size)] of the files this run imported, in order: the loader's PART_STAMPS, else the one live file. None when unknown."""
    parts = getattr(sys.modules.get("abofles_hook"), "PART_STAMPS", None)
    if parts:
        return [tuple(p) for p in parts]
    return None if LOADED is None else [(SRC, LOADED[0], LOADED[1])]


def keep_good():
    """Copy the parts that just loaded, joined in order, to GOOD when they changed (one stat when they did not). Never raises. A save that
    landed during the run (a part is no longer the one imported) or a part that does not compile is never copied: a broken save never
    becomes last-good."""
    try:
        parts = loaded_parts()
        if not parts:
            return
        newest = max(p[1] for p in parts)
        total = sum(p[2] for p in parts)
        if os.path.exists(GOOD) and int(os.stat(GOOD).st_mtime) == newest // 1_000_000_000 and os.path.getsize(GOOD) == total:
            return
        chunks = []
        for path, mtime_ns, size in parts:
            if file_stamp(path) != (mtime_ns, size):
                return
            with open(path, "rb") as f:
                data = f.read()
            if len(data) != size or file_stamp(path) != (mtime_ns, size):
                return
            compile(data, path, "exec")  # a SyntaxError (a half-written save) raises: nothing is copied
            chunks.append(data)
        os.makedirs(os.path.dirname(GOOD), exist_ok=True)
        tmp = f"{GOOD}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            f.write(b"".join(chunks))
        os.utime(tmp, ns=(newest, newest))  # the newest part's mtime: the next run's one-stat check
        os.replace(tmp, GOOD)
    except Exception:
        try:
            os.unlink(f"{GOOD}.{os.getpid()}.tmp")
        except OSError:
            pass


def load_good(err):
    """The last-good copy, run as abofles_hook from its own folder (paths next to it still resolve), or None when there is none."""
    try:
        with open(GOOD, encoding="utf-8") as f:
            code = compile(f.read(), SRC, "exec")
    except Exception:
        return None
    sys.stderr.write(f"abofles: hooks/abofles_hook.py does not load ({type(err).__name__}: {err}) — running the last good copy until it is fixed\n")
    mod = types.ModuleType("abofles_hook")
    mod.__file__ = SRC
    sys.modules["abofles_hook"] = mod
    exec(code, mod.__dict__)
    return mod


fresh = True
try:
    from abofles_hook import main  # noqa: E402
except Exception as e:  # a syntax error, a missing name or any other failure at import: every gate would be off
    sys.modules.pop("abofles_hook", None)
    good = load_good(e)
    if good is None:
        raise
    main = good.main
    fresh = False

def finish():
    """Keep the live parts as the last good copy after a whole run. main() swallows a runtime error (the hook fails open) and records it in
    RUN_ERROR: that run is no whole run, so the copy is not replaced, and one warning line goes to stderr."""
    if not fresh:
        return
    err = getattr(sys.modules.get("abofles_hook"), "RUN_ERROR", None)
    if err:
        sys.stderr.write(f"abofles: hook error ({err}) — the last good copy was kept, not replaced\n")
        return
    keep_good()


# the live parts become the last good copy only after a whole run: a run that imports but fails inside main() is never kept.
# A SystemExit is a hook's normal end (deny, block), so it counts as a whole run — unless main() recorded a swallowed error (RUN_ERROR).
try:
    main()
except SystemExit:
    finish()
    raise
else:
    finish()
