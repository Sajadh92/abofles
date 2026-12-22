#!/usr/bin/env python3
"""`$` check for the Claude plugin directory: it accepts `$`, the first parameter of a mod's hook, only as a plain call `$.noun.method(...)`
or as a whole argument to a function declared at the top of the same file. So in abofles-guide everything that uses `$` lives in
hooks/register.tsx. Reads the code alone (comments, strings, template text and regex literals are blanked), test files left out.
Other files: no `$`, no atom/read/update from 'claude-code', EngineInterface only in an `import type` or a `type X =` alias.
register.tsx: each `$` is a parameter, `$.noun.method(`, or the first argument of a column-0 function of that file or
of read/update from 'claude-code'.
GUIDE_VERSION in version.tsx (the version the running module shows) is the version in .claude-plugin/plugin.json.
Prints `file:line: reason` per hit and exits 1; prints one ok line and exits 0 when clean.
Run: python3 tests/abofles/check_mod_dollar.py [hooks folder]"""
import json
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "plugins/abofles-guide/hooks"
MAIN = "register.tsx"
ENGINE = "claude-code"
STATE = {"atom", "read", "update"}
DOLLAR = re.compile(r"(?<![\w$])\$(?![\w$])")
IMPORT = re.compile(r"^(import|export)\b(\s+type\b)?([^;'\"()=]*?)\bfrom\s*(['\"])", re.M)
TYPE_ALIAS = re.compile(r"^(?:export )?type \w+(?:<[^\n]*?>)? =.*(?:\n[ \t]+.*)*", re.M)
TOP_FN = re.compile(r"^(?:export )?(?:default )?(?:async )?function\s*\*?\s*([\w$]+)", re.M)
FN_HEAD = re.compile(r"(?<![\w$.])function\s*\*?\s*[\w$]*\s*(?:<[^()]*>)?\s*$")
ARROW = re.compile(r"\s*(:[^=;{}]*)?=>")
CALLEE = re.compile(r"(?<![\w$])([\w$]+)\s*$")
RE_WORDS = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do", "yield", "await"}
ARROW_WORDS = {"async", "return", "default", "yield", "await"}  # a word before `(` that is not a callee


def code_only(src):
    """`src` with comments, strings, template text and regex literals as spaces: same length, same lines."""
    out, n = list(src), len(src)
    braces = []  # one entry per open `{`: True when it is a template's `${`
    prev = ""  # the last significant character

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    def template(i):
        """From inside a template's text at `i`: past its closing backtick, or into the `${` it meets."""
        start = i
        while i < n and src[i] != "`":
            if src[i] == "\\":
                i += 2
            elif src.startswith("${", i):
                blank(start, i + 1)  # the `{` stays, so what is inside keeps its place
                braces.append(True)
                return i + 2, "{"
            else:
                i += 1
        blank(start, i)
        return i + 1, "`"

    i = 0
    while i < n:
        c = src[i]
        if c.isspace():
            i += 1
            continue
        if src.startswith("//", i) and src[i - 1:i] != ":":  # `://` is an address in JSX text
            j = src.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
            continue
        if c in "'\"" and not (i and (src[i - 1].isalnum() or src[i - 1] == "_")):  # after a letter: an apostrophe in JSX text
            m = re.compile(r"(?:\\[\s\S]|[^\\\n%s])*%s" % (c, c)).match(src, i + 1)
            if m:
                blank(i + 1, m.end() - 1)
                i, prev = m.end(), c
                continue
        elif c == "`":
            i, prev = template(i + 1)
            continue
        elif c == "/":
            word = re.search(r"[\w$]+$", src[max(0, i - 12):i].rstrip()) if prev.isalnum() else None
            starts = not prev or prev in "(,=:[!&|?{;+-*%~^" or src[:i].rstrip().endswith("=>") or (word and word.group() in RE_WORDS)
            m = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*").match(src, i) if starts else None
            if m:
                blank(i, m.end())
                i, prev = m.end(), ")"
                continue
        elif c == "{":
            braces.append(False)
        elif c == "}" and braces and braces.pop():
            i, prev = template(i + 1)
            continue
        prev = c
        i += 1
    return "".join(out)


def imports(src, code):
    """[(position, is it types only, names or '*', module)], a name as (imported, local)."""
    found = []
    for m in IMPORT.finditer(code):
        q = m.end()
        module = src[q:src.index(m.group(4), q)]
        names = []
        for part in m.group(3).strip().strip("{}").split(","):
            w = part.split()
            if w:
                names.append((w[0], w[-1]) if w[0] != "type" else ("type " + w[1], w[-1]))
        found.append((m.start(), bool(m.group(2)), names, module))
    return found


def opener(code, i):
    """The position of the bracket `i` stands in, or -1."""
    depth = 0
    for k in range(i - 1, -1, -1):
        if code[k] in ")]}":
            depth += 1
        elif code[k] in "([{":
            if depth == 0:
                return k
            depth -= 1
    return -1


def member(text):
    """Does `text` end with the dot of a member access (a spread's `...` is none)?"""
    return text.endswith(".") and not text.endswith("...")


def closer(code, i):
    depth = 0
    for k in range(i, len(code)):
        if code[k] in "([{":
            depth += 1
        elif code[k] in ")]}":
            depth -= 1
            if depth == 0:
                return k
    return len(code)


def dollar_fault(code, i, top, state, relative):
    """Why the `$` at `i` of register is not allowed, or None."""
    other = "`$` is not a parameter, a plain call `$.noun.method(...)` or a first argument"
    before, after = code[:i].rstrip(), code[i + 1:i + 200]
    if member(before):
        return other
    if re.match(r"\.\w+\.\w+\(", after):
        return None
    if after.startswith("."):
        return "`$.` is not a plain call `$.noun.method(...)`"
    if re.match(r"\s*=>", after):
        return None  # `$ => …`
    o = opener(code, i)
    if o < 0 or code[o] != "(" or before[-1] not in "(," or not re.match(r"\s*[:,)]", after):
        return other
    end = closer(code, o) + 1
    head, tail = code[max(0, o - 200):o].rstrip(), code[end:end + 400]
    callee = CALLEE.search(head)
    name = callee.group(1) if callee else None
    arrow = ARROW.match(tail)
    if FN_HEAD.search(head) or (arrow and (name in ARROW_WORDS or (head[-1:] in "(,=:?&|[{;}>" and not (arrow.group(1) and head[-1:] == "?")))):
        return None
    if name is None or member(head[:callee.start()].rstrip()):
        return other
    if len(before) - 1 != o or not re.match(r"\s*[,)]", after):
        return f"`$` is not the first argument of {name}"
    if name in relative:
        return f"`$` goes to {name}, imported from '{relative[name]}': the function must be declared in {MAIN}"
    if name in top or name in state:
        return None
    return f"`$` goes to {name}, which is not a top-level function of {MAIN}"


def check(path):
    src = path.read_text(encoding="utf-8")
    code = code_only(src)
    hits = []  # (position, reason)
    imps = imports(src, code)
    if path.suffix in {".jsx", ".tsx"}:  # an element compiles to a call of `h`: nothing of ours may have that name (0.23.5 was refused over it)
        for m in re.finditer(r"(?<![\w$.])(h|Fragment|(?:jsx|jsxs|jsxDEV|Fragment)_\w*)(?![\w$])", code):
            hits.append((m.start(), f"`{m.group(1)}` is a name JSX compiles to: use another"))
    if path.name != MAIN:
        hits += [(m.start(), f"`$` outside {MAIN}") for m in DOLLAR.finditer(code)]
        for at, types, names, module in imps:
            if module == ENGINE and not types:
                bad = [a for a, _ in names if a in STATE or a == "*"]
                if bad:
                    hits.append((at, f"imports {', '.join(bad)} from '{ENGINE}' outside {MAIN}"))
        fine = [m.span() for m in TYPE_ALIAS.finditer(code)]
        fine += [(at, code.find("from", at)) for at, types, _, module in imps if types]
        for m in re.finditer(r"(?<![\w$])EngineInterface(?![\w$])", code):
            if not any(a <= m.start() < b for a, b in fine):
                hits.append((m.start(), "EngineInterface outside an `import type` or a `type X =` alias"))
    else:
        top = set(TOP_FN.findall(code))
        state = {b for _, types, names, module in imps if module == ENGINE and not types for a, b in names if a in STATE - {"atom"}}
        relative = {b: module for _, _, names, module in imps if module.startswith(".") for _, b in names}
        for m in DOLLAR.finditer(code):
            why = dollar_fault(code, m.start(), top, state, relative)
            if why:
                hits.append((m.start(), why))
        # A function given `$` must have the only binding of its name: with a parameter or variable of that name anywhere in the file,
        # the directory reads none of its calls (0.23.3 and 0.23.4 were refused over one `(card, i) =>`).
        for name in sorted(set(re.findall(r"(?<![\w$.])([A-Za-z_]\w*)\(\s*\$(?![\w$])", code)) & top):
            for m in re.finditer(r"(?<![\w$.])%s(?![\w$])" % name, code):
                if not re.match(r"\s*\(\s*\$", code[m.end():m.end() + 80]) and not re.search(r"function\s+$", code[max(0, m.start() - 20):m.start()]):
                    hits.append((m.start(), f"`{name}` is also a function given `$`: rename this one"))
        for m in re.finditer(r"(?<![\w$.])on(?![\w$])", code):  # the directory reads every `on` in the file as the registration function
            line = code[code.rfind("\n", 0, m.start()) + 1:m.start()]
            if not (code[m.end():m.end() + 1] == "(" and not line.strip()) and not re.match(r"\s*=>", code[m.end():]):
                hits.append((m.start(), '`on` is not a plain `on("event", hook)` on its own line: rename a variable of that name'))
    return [(src.count("\n", 0, at) + 1, why) for at, why in sorted(hits)]


def version_fault(hooks):
    """Why GUIDE_VERSION in version.tsx is not plugin.json's version, or None."""
    src = hooks / "version.tsx"
    m = re.search(r"^export const GUIDE_VERSION = '([^']*)'$", src.read_text(encoding="utf-8") if src.is_file() else "", re.M)
    try:
        want = json.loads((hooks.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError) as e:
        return f"plugin.json not read ({type(e).__name__})"
    if not m:
        return "no `export const GUIDE_VERSION = '…'` line"
    return None if m.group(1) == want else f"GUIDE_VERSION is {m.group(1)}, .claude-plugin/plugin.json says {want}"


def main():
    hooks = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HOOKS
    files = sorted(p for p in hooks.rglob("*") if p.suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs"} and ".test." not in p.name)
    if not (hooks / MAIN).is_file():
        print(f"no {MAIN} in {hooks}")
        return 1
    bad = 0
    for p in files:
        for line, why in check(p):
            print(f"{p.relative_to(hooks)}:{line}: {why}")
            bad += 1
    why = version_fault(hooks)
    if why:
        print(f"version.tsx: {why}")
        bad += 1
    if bad:
        return 1
    print(f"ok: {len(files)} files, every `$` is in {MAIN} in a form the directory accepts, GUIDE_VERSION matches plugin.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
