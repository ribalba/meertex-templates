#!/usr/bin/env python3
"""Turn a LaTeX project zip into a template folder of this repository.

    python3 tools/from-zip.py ZIP ID --name "Name" [--category ...] [--class ...]

The zip is a project source downloaded by hand, for example from Overleaf
(Menu > Download > Source). The script makes the folder ID next to the other
templates, copies the files of the zip into it and writes a template.toml.
It skips system files and LaTeX build outputs, and it removes folders that
only wrap the whole project. It refuses absolute names, names that climb out
with .., links and an existing folder.

The template.toml gets license = "CHECK BEFORE PUBLISHING". Check the licence
of the files and fill in license and source before you commit the template.
Python 3.11 or later, standard library only.
"""

from __future__ import annotations

import argparse
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
RESERVED = {"empty", "basic"}
CATEGORIES = ["Conference paper", "Workshop paper", "Proposal", "Report"]

SKIP_DIRS = {"__MACOSX", ".git"}
SKIP_NAMES = {".DS_Store", "Thumbs.db"}
BUILD_SUFFIXES = (
    ".aux", ".log", ".out", ".bbl", ".blg", ".synctex.gz", ".synctex",
    ".fls", ".fdb_latexmk", ".toc", ".bcf", ".run.xml", ".lof", ".lot",
    ".xdv", ".nav", ".snm", ".vrb",
)

DOCCLASS_RE = re.compile(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")


class Refused(Exception):
    pass


def safe_parts(name: str) -> tuple[str, ...]:
    """The path parts of a zip entry, or Refused if it is unsafe."""
    if "\\" in name:
        name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise Refused(f"absolute name in the zip: {name}")
    parts = tuple(p for p in PurePosixPath(name).parts if p not in ("", "."))
    if ".." in parts:
        raise Refused(f"name climbs out of the folder: {name}")
    return parts


def is_link(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return info.create_system == 3 and stat.S_ISLNK(mode)


def skipped(parts: tuple[str, ...]) -> bool:
    name = parts[-1]
    return (
        any(p in SKIP_DIRS for p in parts)
        or name in SKIP_NAMES
        or name.startswith("._")
        or name.endswith(BUILD_SUFFIXES)
    )


def strip_wrappers(entries: dict[tuple[str, ...], zipfile.ZipInfo]) -> dict:
    """Remove leading folders as long as one folder holds every file."""
    while entries:
        firsts = {parts[0] for parts in entries}
        if len(firsts) != 1 or any(len(parts) < 2 for parts in entries):
            break
        entries = {parts[1:]: info for parts, info in entries.items()}
    return entries


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def guess_main(files: dict[str, bytes]) -> tuple[str | None, list[str]]:
    """The main .tex file and its document classes."""
    candidates = []
    for name, data in files.items():
        if not name.lower().endswith(".tex"):
            continue
        text = strip_comments(data.decode("utf-8", errors="replace"))
        match = DOCCLASS_RE.search(text)
        if match and "\\begin{document}" in text:
            base = PurePosixPath(name).name.lower()
            rank = {"main.tex": 0, "paper.tex": 1}.get(base, 2)
            depth = name.count("/")
            candidates.append((depth, rank, name, match.group(1).strip()))
    if not candidates:
        return None, []
    candidates.sort()
    _, _, name, classes = candidates[0]
    return name, [c.strip() for c in classes.split(",") if c.strip()]


def toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("\n", "\\n").replace("\t", "\\t")
    return f'"{escaped}"'


def toml_list(values: list[str]) -> str:
    return "[" + ", ".join(toml_string(v) for v in values) + "]"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Turn a LaTeX project zip into a template folder.")
    parser.add_argument("zip", type=Path, help="the project zip")
    parser.add_argument("id", help="template id and folder name")
    parser.add_argument("--name", required=True, help="name shown in the list")
    parser.add_argument("--description", default="",
                        help="one or two plain sentences")
    parser.add_argument("--category", choices=CATEGORIES, default="Conference paper")
    parser.add_argument("--class", dest="classes", action="append", default=None,
                        help="LaTeX class name, repeatable. Default: from the main file")
    parser.add_argument("--language", choices=["en", "de"], default="en")
    parser.add_argument("--order", type=int, default=100)
    parser.add_argument("--source", default="",
                        help="where the files come from")
    args = parser.parse_args()

    if not ID_RE.match(args.id):
        sys.exit(f"id {args.id!r} does not match {ID_RE.pattern}")
    if args.id in RESERVED:
        sys.exit(f"id {args.id!r} is reserved")
    target = ROOT / args.id
    if target.exists():
        sys.exit(f"{target} exists already")

    try:
        with zipfile.ZipFile(args.zip) as zf:
            entries = {}
            for info in zf.infolist():
                parts = safe_parts(info.filename)
                if is_link(info):
                    raise Refused(f"link in the zip: {info.filename}")
                if info.is_dir() or not parts or skipped(parts):
                    continue
                entries[parts] = info
            entries = strip_wrappers(entries)
            files: dict[str, bytes] = {}
            for parts, info in entries.items():
                name = "/".join(parts)
                if name == "template.toml":
                    print("skipping template.toml from the zip")
                    continue
                files[name] = zf.read(info)
    except Refused as exc:
        sys.exit(f"refused: {exc}")
    except zipfile.BadZipFile as exc:
        sys.exit(f"not a zip file: {exc}")

    if not files:
        sys.exit("the zip holds no files")
    main_file, classes = guess_main(files)
    if main_file is None:
        sys.exit("no .tex file with \\documentclass and \\begin{document} in the zip")
    if args.classes:
        classes = args.classes

    for name, data in sorted(files.items()):
        dest = target.joinpath(*name.split("/"))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    toml = "\n".join([
        f"name = {toml_string(args.name)}",
        f"description = {toml_string(args.description)}",
        f"category = {toml_string(args.category)}",
        f"classes = {toml_list(classes)}",
        f"main_file = {toml_string(main_file)}",
        f"language = {toml_string(args.language)}",
        f"order = {args.order}",
        "fill = []",
        f"source = {toml_string(args.source)}",
        'license = "CHECK BEFORE PUBLISHING"',
        "",
    ])
    (target / "template.toml").write_text(toml, encoding="utf-8")

    print(f"made {args.id}/ with {len(files)} files, main file {main_file}")
    print("Next steps.")
    print(f"  - Check the licence of every file and set license and source in {args.id}/template.toml.")
    print("  - Write a description, and list files with placeholders in fill.")
    print(f"  - Run python3 tools/check.py --compile {args.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
