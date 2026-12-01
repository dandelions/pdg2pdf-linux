#!/usr/bin/env python3
"""Validate that a PyInstaller .app bundle is self-contained."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SYSTEM_PREFIXES = ("/usr/lib/", "/System/")
FORBIDDEN_PREFIXES = ("/opt/homebrew/", "/usr/local/", "/Library/Frameworks/Python.framework/")


def macho_files(app: Path) -> list[Path]:
    found = []
    for path in app.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            header = path.open("rb").read(4)
        except OSError:
            continue
        if header[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
            found.append(path)
    return found


def linked_libraries(path: Path) -> list[str]:
    output = subprocess.run(["otool", "-L", str(path)], capture_output=True, text=True, check=False).stdout
    libraries = []
    for line in output.splitlines()[1:]:
        stripped = line.strip()
        if not stripped:
            continue
        libraries.append(stripped.split(" (compatibility")[0].strip())
    return libraries


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify-app.py path/to/App.app", file=sys.stderr)
        return 2
    app = Path(sys.argv[1])
    frameworks = app / "Contents" / "Frameworks"
    problems: list[str] = []

    ddjvu = next((path for path in app.rglob("ddjvu") if path.is_file()), None)
    if ddjvu is None:
        problems.append("ddjvu was not bundled")
    elif not ddjvu.stat().st_mode & 0o111:
        problems.append(f"{ddjvu.relative_to(app)} is not executable")
    if not list((app / "Contents" / "Resources" / "fonts").glob("*.otf")):
        problems.append("no bundled CJK font was found")

    for binary in macho_files(app):
        for library in linked_libraries(binary):
            if library.startswith(SYSTEM_PREFIXES):
                continue
            if library.startswith(FORBIDDEN_PREFIXES):
                problems.append(f"{binary.relative_to(app)} links to {library}")
                continue
            name = library.split("/")[-1]
            if library.startswith("@rpath/") or "@loader_path" in library or "@executable_path" in library:
                if not (frameworks / name).exists():
                    problems.append(f"{binary.relative_to(app)} needs missing {name}")
            elif "/" in library and not (frameworks / name).exists():
                problems.append(f"{binary.relative_to(app)} needs missing {name}")

    if problems:
        print("Bundle validation failed:", file=sys.stderr)
        for problem in sorted(set(problems)):
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(f"Bundle validation passed: {len(macho_files(app))} Mach-O files, ddjvu at {ddjvu}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
