#!/usr/bin/env python3
"""Select the newest graphics ZIP compatible with a built app IPA."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import zipfile

try:
    from .fetch_ipa import validate_graphics_package
except ImportError:
    from fetch_ipa import validate_graphics_package

REQUIRED_ENTRY = "Payload/DmIOS.app/dm/graphics-required.json"
PACKAGE_PATTERN = re.compile(r"BOTW-iPad-Touch\.graphics\.v([0-9]+)\.zip$")


def select_graphics_package(directory: Path, app: Path) -> Path:
    with zipfile.ZipFile(app) as archive:
        required = json.loads(archive.read(REQUIRED_ENTRY))

    matches = []
    for package in directory.glob("BOTW-iPad-Touch.graphics.v*.zip"):
        match = PACKAGE_PATTERN.fullmatch(package.name)
        if not match:
            continue
        try:
            manifest = validate_graphics_package(package, required)
        except (ValueError, KeyError, zipfile.BadZipFile):
            continue
        matches.append((int(match.group(1)), manifest["version"], manifest["id"], package))

    if not matches:
        raise ValueError("no versioned graphics ZIP matches the app's required series and compatibility")
    best_rank = max((filename_version, package_version) for filename_version, package_version, _, _ in matches)
    best = [row for row in matches if row[:2] == best_rank]
    identities = {row[2] for row in best}
    if len(identities) != 1:
        raise ValueError("multiple different graphics ZIPs have the same highest compatible version")
    return sorted((row[3] for row in best), key=lambda path: path.name)[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--ipa", type=Path, required=True)
    args = parser.parse_args()
    print(select_graphics_package(args.directory, args.ipa))


if __name__ == "__main__":
    main()
