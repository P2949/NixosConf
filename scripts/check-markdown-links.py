#!/usr/bin/env python3
"""DOC001: check repository-local Markdown links and heading anchors offline.

External URLs are never fetched. Fenced code and inline code are not rendered links. Anchors use
GitHub's heading slug rules, including `-1`/`-2` suffixes for duplicate headings.
"""

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

FENCE = re.compile(r"(?ms)^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[ \t]*$")
INLINE = re.compile(r"`[^`\n]*`")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
HTML_ANCHOR = re.compile(r"""<a\s+[^>]*?(?:id|name)\s*=\s*["']([^"']+)["']""")
INLINE_LINK = re.compile(r"\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)")
DEFINITION = re.compile(r"(?m)^[ \t]*\[[^\]]+\]:[ \t]*(<[^>]+>|\S+)")


def blank(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def rendered(text):
    """Text with fenced and inline code blanked out, preserving line numbers."""
    return INLINE.sub(blank, FENCE.sub(blank, text))


def links(text):
    """(line, target) for every rendered link and reference definition."""
    text = rendered(text)
    found = []
    for pattern in (INLINE_LINK, DEFINITION):
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.append((line, match.group(1).strip("<>")))
    return sorted(found)


def slug(heading):
    heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    heading = re.sub(r"[`*~]", "", heading).strip().lower()
    heading = re.sub(r"[^\w\- ]", "", heading)
    return heading.replace(" ", "-")


def anchors(text):
    """All fragment targets a document defines."""
    text = FENCE.sub(blank, text)
    seen, found = {}, set()
    for match in HEADING.finditer(text):
        base = slug(match.group(1))
        count = seen.get(base, 0)
        seen[base] = count + 1
        found.add(base if count == 0 else f"{base}-{count}")
    found.update(HTML_ANCHOR.findall(text))
    return found


def check(root):
    root = Path(root).resolve()
    errors = []
    cache = {}

    def defined(document):
        if document not in cache:
            cache[document] = anchors(document.read_text())
        return cache[document]

    for document in sorted(root.rglob("*.md")):
        if ".git" in document.parts or "result" in document.relative_to(root).parts[:1]:
            continue
        rel = document.relative_to(root)
        for line, target in links(document.read_text()):
            url = urlsplit(target)
            if url.scheme or url.netloc:
                continue
            if url.path:
                path = unquote(url.path)
                resolved = (
                    root / path.lstrip("/") if path.startswith("/") else document.parent / path
                ).resolve()
                if not resolved.is_relative_to(root):
                    errors.append(f"DOC001 {rel}:{line}: target outside repository: {target}")
                    continue
                if not resolved.exists():
                    errors.append(f"DOC001 {rel}:{line}: missing target: {target}")
                    continue
            else:
                resolved = document
            fragment = unquote(url.fragment)
            if fragment and resolved.is_file() and resolved.suffix == ".md":
                if fragment not in defined(resolved):
                    errors.append(f"DOC001 {rel}:{line}: missing anchor #{fragment} in {resolved.relative_to(root)}")
    return errors


if __name__ == "__main__":
    problems = check(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    for problem in problems:
        print(problem, file=sys.stderr)
    sys.exit(bool(problems))
