#!/usr/bin/env python3
"""Check every template of this repository.

A template is a top-level folder that holds a template.toml. Without options
the script checks the metadata and the files. With --compile it also builds
every template twice with latexmk, once with sample values for the
placeholders and once with every placeholder empty except the title.

    python3 tools/check.py [--compile] [ID ...]

It prints one line per template and exits non-zero if any template fails.
Python 3.11 or later, standard library only.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
RESERVED = {"empty", "basic"}
CATEGORIES = {"Conference paper", "Workshop paper", "Proposal", "Report"}
LANGUAGES = {"en", "de"}
PLACEHOLDERS = ("title", "author", "conference", "year", "track")
PLACEHOLDER_RE = re.compile(r"\{\{(" + "|".join(PLACEHOLDERS) + r")\}\}")

# Keys and the types they must have. name and main_file are required.
REQUIRED = {"name": str, "main_file": str}
OPTIONAL = {
    "description": str,
    "category": str,
    "classes": list,
    "language": str,
    "order": int,
    "fill": list,
    "source": str,
    "license": str,
}

# Files that LaTeX writes. A template folder holds none of them.
BUILD_SUFFIXES = (
    ".aux", ".log", ".out", ".bbl", ".blg", ".synctex.gz", ".fls",
    ".fdb_latexmk", ".toc", ".bcf", ".run.xml", ".lof", ".lot", ".xdv",
    ".nav", ".snm", ".vrb",
)

# The values that fill the placeholders in the two builds. The sample
# values hold characters that the server escapes, so the escaping is tested.
SAMPLE = {
    "title": "Energy & Cost of 100% Tests_v2 at #1",
    "author": "Jane Doe and John Roe",
    "conference": "Sample Conference",
    "year": "2027",
    "track": "Research Papers",
}
EMPTY = {"title": "Untitled", "author": "", "conference": "", "year": "", "track": ""}

LATEX_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def latex_escape(value: str) -> str:
    return "".join(LATEX_ESCAPES.get(ch, ch) for ch in value)


def fill_text(text: str, values: dict[str, str]) -> str:
    return PLACEHOLDER_RE.sub(lambda m: latex_escape(values[m.group(1)]), text)


def template_dirs(only: list[str]) -> list[Path]:
    dirs = sorted(p.parent for p in ROOT.glob("*/template.toml"))
    if only:
        wanted = set(only)
        missing = wanted - {d.name for d in dirs}
        if missing:
            sys.exit(f"no template folder named {', '.join(sorted(missing))}")
        dirs = [d for d in dirs if d.name in wanted]
    return dirs


def files_of(folder: Path) -> list[Path]:
    """Every file of the template except template.toml, relative to it."""
    return sorted(
        p.relative_to(folder)
        for p in folder.rglob("*")
        if p.is_file() and p.name != "template.toml"
    )


def validate(folder: Path) -> tuple[dict, list[str]]:
    """Check the metadata and the files. Returns the parsed toml and errors."""
    errors: list[str] = []
    tid = folder.name
    if not ID_RE.match(tid):
        errors.append(f"folder name {tid!r} does not match {ID_RE.pattern}")
    if tid in RESERVED:
        errors.append(f"id {tid!r} is reserved")

    try:
        meta = tomllib.loads((folder / "template.toml").read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return {}, errors + [f"template.toml does not parse: {exc}"]

    for key, kind in REQUIRED.items():
        if key not in meta:
            errors.append(f"template.toml lacks {key}")
        elif not isinstance(meta[key], kind) or not meta[key].strip():
            errors.append(f"{key} must be a non-empty string")
    for key, kind in OPTIONAL.items():
        if key in meta and (not isinstance(meta[key], kind) or isinstance(meta[key], bool)):
            errors.append(f"{key} must be of type {kind.__name__}")
    if errors:
        return meta, errors
    for key in sorted(set(meta) - set(REQUIRED) - set(OPTIONAL)):
        errors.append(f"unknown key {key}")

    if "category" in meta and meta["category"] not in CATEGORIES:
        errors.append(f"category {meta['category']!r} is not one of {sorted(CATEGORIES)}")
    if "language" in meta and meta["language"] not in LANGUAGES:
        errors.append(f"language {meta['language']!r} is not one of {sorted(LANGUAGES)}")
    for key in ("classes", "fill"):
        if not all(isinstance(v, str) and v for v in meta.get(key, [])):
            errors.append(f"{key} must be a list of non-empty strings")

    files = files_of(folder)
    names = {p.as_posix() for p in files}
    if meta["main_file"] not in names:
        errors.append(f"main_file {meta['main_file']} does not exist")
    fill = set(meta.get("fill", []))
    for name in sorted(fill - names):
        errors.append(f"fill file {name} does not exist")

    for rel in files:
        posix = rel.as_posix()
        if posix.endswith(BUILD_SUFFIXES) or (
            rel.suffix == ".pdf" and (folder / rel.with_suffix(".tex")).exists()
        ):
            errors.append(f"build output {posix} in the folder")
            continue
        if (folder / rel).is_symlink():
            errors.append(f"{posix} is a link")
            continue
        try:
            text = (folder / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary file, such as a logo
        if posix not in fill and PLACEHOLDER_RE.search(text):
            errors.append(f"{posix} uses placeholders but is not in fill")
    return meta, errors


def compile_once(folder: Path, meta: dict, values: dict[str, str], label: str) -> str | None:
    """Build the template in a temp dir. Returns None or an error text."""
    with tempfile.TemporaryDirectory(prefix=f"meertex-{folder.name}-") as tmp:
        work = Path(tmp)
        fill = set(meta.get("fill", []))
        for rel in files_of(folder):
            dest = work / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if rel.as_posix() in fill:
                text = (folder / rel).read_text(encoding="utf-8")
                dest.write_text(fill_text(text, values), encoding="utf-8")
            else:
                shutil.copy2(folder / rel, dest)
        # Like meertex and Overleaf, build from the root of the project.
        main = meta["main_file"]
        cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", main]
        try:
            result = subprocess.run(
                cmd, cwd=work, capture_output=True, text=True,
                errors="replace", timeout=600,
            )
        except FileNotFoundError:
            return "latexmk not found"
        except subprocess.TimeoutExpired:
            return f"{label}: latexmk timed out"
        stem = Path(main).stem
        pdf = work / f"{stem}.pdf"
        if result.returncode != 0 or not pdf.exists():
            log = work / f"{stem}.log"
            tail = log.read_text(errors="replace") if log.exists() else result.stdout + result.stderr
            lines = [l for l in tail.splitlines() if l.startswith("!") or "Error" in l]
            detail = "\n      ".join((lines or tail.splitlines())[-8:])
            return f"{label}: latexmk exit {result.returncode}\n      {detail}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--compile", action="store_true",
                        help="also build every template with latexmk")
    parser.add_argument("ids", nargs="*", help="only these templates")
    args = parser.parse_args()

    dirs = template_dirs(args.ids)
    if not dirs:
        print("no templates found")
        return 1

    failed = 0
    for folder in dirs:
        meta, errors = validate(folder)
        if not errors and args.compile:
            for values, label in ((SAMPLE, "filled"), (EMPTY, "empty")):
                err = compile_once(folder, meta, values, label)
                if err:
                    errors.append(err)
        if errors:
            failed += 1
            print(f"FAIL {folder.name}")
            for err in errors:
                print(f"    - {err}")
        else:
            what = "valid, compiles filled and empty" if args.compile else "valid"
            print(f"ok   {folder.name}: {what}")

    print(f"{len(dirs) - failed} of {len(dirs)} templates ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
