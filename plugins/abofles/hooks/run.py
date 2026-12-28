"""Hook launcher: imports abofles_hook so Python caches its bytecode in hooks/__pycache__.
abofles_hook.py is a small loader that runs the hook's parts (abofles_hook_1_core.py … abofles_hook_6_events.py, in order) into one
namespace; each part's bytecode is cached on its own, so running the hook does not recompile the whole hook on every tool call.
Only this folder's code runs. When it does not load (a half-written save, a broken install) nothing is enforced and nothing is blocked: exit 0,
one line on stderr, and on the events a user sees once a turn the same line as a hook `systemMessage` (stderr of an exit 0 shows nowhere)."""
import os
import sys

sys.dont_write_bytecode = False  # the hook environment sets PYTHONDONTWRITEBYTECODE=1; the cache is the point of this file
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SHOWN = ("start", "prompt", "receipt")  # SessionStart, UserPromptSubmit, Stop: never one line per tool call, nor two for one message (`notice` runs beside `prompt` and `receipt` and stays silent)


def not_loaded(err):
    """Say that the hooks are off, then end with no decision."""
    line = f"abofles: the hooks do not load ({type(err).__name__}: {' '.join(str(err).split())}): its gates, ledger and memo are off until that is fixed"
    sys.stderr.write(line + "\n")
    if sys.argv[1:2] and sys.argv[1] in SHOWN:
        import json
        print(json.dumps({"systemMessage": line}))
    sys.exit(0)


try:
    from abofles_hook import main
except Exception as e:  # a syntax error, a missing part or name: any failure at import
    not_loaded(e)

try:
    main()
finally:  # main() swallows an error inside a hook (it fails open) and names it here
    failed = getattr(sys.modules.get("abofles_hook"), "RUN_ERROR", None)
    if failed:
        sys.stderr.write(f"abofles: hook error ({failed})\n")
