#!/usr/bin/env python3
"""discover_skills.py — build a live catalog of every skill installed in this
environment, reading ONLY frontmatter (name + description), never skill bodies.

Usage:
    discover_skills.py              # full catalog
    discover_skills.py <query...>   # filter: keep skills whose name or
                                    # description matches ANY query term
                                    # (case-insensitive substring)

Output: one skill per line, tab-separated:
    name <TAB> source <TAB> description <TAB> path

Sources scanned (only those that exist):
    project    <cwd>/.claude/skills/**/SKILL.md
    personal   ~/.claude/skills/**/SKILL.md
    plugin     ~/.claude/plugins/cache/**/SKILL.md   (temp_* clones excluded)
    system     /mnt/skills/{public,private,examples,user}/**/SKILL.md

Cheap by design: only the first 8KB of each SKILL.md is read, descriptions are
truncated to 400 chars, so a 300+ skill catalog costs a few KB of context.
"""

import os
import re
import sys
from pathlib import Path

MAX_HEAD_BYTES = 8192
MAX_DESC_CHARS = 400


def parse_frontmatter(path: Path):
    """Return (name, description) from a SKILL.md's YAML frontmatter.

    Tolerates quoted values, folded/multi-line descriptions, and missing
    fields (name falls back to the parent directory's name).
    """
    try:
        head = path.open("r", encoding="utf-8", errors="replace").read(MAX_HEAD_BYTES)
    except OSError:
        return None

    m = re.match(r"\s*---\s*\n(.*?)\n---\s*(\n|$)", head, re.DOTALL)
    body = m.group(1) if m else ""

    name = ""
    desc_lines = []
    in_desc = False
    for line in body.splitlines():
        top_level_key = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if top_level_key:
            key, value = top_level_key.group(1), top_level_key.group(2)
            in_desc = False
            if key == "name":
                name = value.strip().strip("\"'")
            elif key == "description":
                in_desc = True
                # Drop YAML block-scalar markers (|, >, |-, >-)
                if value.strip() not in ("|", ">", "|-", ">-"):
                    desc_lines.append(value)
        elif in_desc and line.startswith((" ", "\t")):
            desc_lines.append(line.strip())
        elif in_desc:
            # Continuation lines of an unindented wrapped value
            desc_lines.append(line.strip())

    if not name:
        name = path.parent.name
    desc = " ".join(part for part in (s.strip().strip("\"'") for s in desc_lines) if part)
    desc = re.sub(r"\s+", " ", desc)[:MAX_DESC_CHARS]
    return name, desc


def skill_files():
    """Yield (path, source) for every SKILL.md in known install locations."""
    home = Path.home()
    roots = [
        (Path.cwd() / ".claude" / "skills", "project", 3),
        (home / ".claude" / "skills", "personal", 3),
        (home / ".claude" / "plugins" / "cache", "plugin", 8),
    ]
    for sub in ("public", "private", "examples", "user"):
        roots.append((Path("/mnt/skills") / sub, "system", 4))

    for root, source, max_depth in roots:
        if not root.is_dir():
            continue
        root_depth = len(root.parts)
        # followlinks: personal skills are often symlinks into a store
        # (e.g. ~/.agents/skills when installed via `npx skills add`).
        # The depth bound below protects against symlink cycles.
        for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
            # Prune transient plugin-clone dirs and depth overruns
            dirnames[:] = [
                d for d in dirnames
                if not d.startswith("temp_")
                and len(Path(dirpath, d).parts) - root_depth <= max_depth
            ]
            if "SKILL.md" in filenames:
                yield Path(dirpath) / "SKILL.md", source


def main():
    terms = [t.lower() for t in sys.argv[1:]]
    rows = []
    for path, source in skill_files():
        parsed = parse_frontmatter(path)
        if parsed is None:
            continue
        name, desc = parsed
        if terms and not any(t in name.lower() or t in desc.lower() for t in terms):
            continue
        rows.append((name, source, desc, str(path)))

    for row in sorted(set(rows)):
        print("\t".join(row))


if __name__ == "__main__":
    main()
