"""Conservative static path-reference extraction for the Nix syntax this repository uses.

This is a small lexer, not a Nix evaluator: it finds path literals in code (including inside
string interpolation) and ignores comments and string text, records dynamic constructs as
unresolved edges, and makes no claim of full semantic analysis.
"""

from dataclasses import dataclass
import posixpath
import re

PATH = re.compile(r"(?:\.\.?/[^\s;,)\]}\"'$]*|\./\.(?![\w/]))")
DYNAMIC = re.compile(r"builtins\.readDir|lib\.fileset|builtins\.path\b|\+\s*\"/")


@dataclass(frozen=True)
class Edge:
    source: str
    line: int
    literal: str
    target: str  # normalized repo-relative path, "" if unresolved/dynamic
    status: str  # "ok", "missing", "escapes", "dynamic"


def lex(text):
    """Yield (line, kind, value) for path literals and dynamic markers found in code."""
    i, line, n = 0, 1, len(text)
    modes = ["code"]  # stack of "code", "dq", "ind", "interp"
    depth = [0]
    code_chars = []
    while i < n:
        mode = modes[-1]
        c = text[i]
        if c == "\n":
            line += 1
        if mode in ("code", "interp"):
            if c == "#" and (i == 0 or text[i - 1] in " \t\n"):
                while i < n and text[i] != "\n":
                    i += 1
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2)
                j = n if j < 0 else j + 2
                line += text.count("\n", i, j)
                i = j
                continue
            if c == '"':
                modes.append("dq")
                i += 1
                continue
            if text.startswith("''", i):
                modes.append("ind")
                i += 2
                continue
            if c == "{":
                depth[-1] += 1
            elif c == "}":
                if mode == "interp" and depth[-1] == 0:
                    modes.pop()
                    depth.pop()
                    i += 1
                    continue
                depth[-1] -= 1
            if (c == "." or c == "/") and (
                i == 0 or not re.match(r"[\w.)\]\-/]", text[i - 1])
            ):
                m = PATH.match(text, i)
                if m:
                    literal = m.group(0)
                    dynamic = text.startswith("${", m.end())
                    yield line, "dynamic" if dynamic else "path", literal
                    i = m.end()
                    continue
            code_chars.append(c)
            i += 1
            continue
        # inside a string
        if text.startswith("${", i):
            modes.append("interp")
            depth.append(0)
            i += 2
            continue
        if mode == "dq":
            if c == "\\":
                i += 2
                continue
            if c == '"':
                modes.pop()
            i += 1
            continue
        # indented string
        if (
            text.startswith("'''", i)
            or text.startswith("''$", i)
            or text.startswith("''\\", i)
        ):
            i += 3
            continue
        if text.startswith("''", i):
            modes.pop()
            i += 2
            continue
        i += 1
    joined = "".join(code_chars)
    for m in DYNAMIC.finditer(joined):
        yield 0, "dynamic", m.group(0)


def resolve(source, literal, exists, is_dir):
    base = posixpath.dirname(source)
    target = posixpath.normpath(posixpath.join(base, literal))
    if target == ".." or target.startswith("../"):
        return "", "escapes"
    if is_dir(target):
        default = posixpath.join(target, "default.nix")
        if exists(default):
            return default, "ok"
        return target, "ok"
    if exists(target):
        return target, "ok"
    return target, "missing"


def edges(source, text, exists, is_dir):
    out = []
    for line, kind, literal in lex(text):
        if kind == "dynamic":
            out.append(Edge(source, line, literal, "", "dynamic"))
            continue
        target, status = resolve(source, literal, exists, is_dir)
        out.append(Edge(source, line, literal, target, status))
    return out
