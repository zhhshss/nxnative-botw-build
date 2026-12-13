#!/usr/bin/env python3
"""Check the production touch-layout storage model on macOS without game files."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, required=True)
    args = parser.parse_args()
    stage = args.stage.resolve()
    spec = importlib.util.spec_from_file_location('touch_layout_settings', stage / 'dm/games/settings.py')
    settings = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(settings)
    with tempfile.TemporaryDirectory(prefix='botw-layouts-') as temporary:
        root = Path(temporary)
        with patch.dict(os.environ, {'GFXAPI': 'nvn'}), patch.object(settings.nacp, 'languages', return_value=['en-US']):
            data = settings.build('01007EF00011E000', root, root / 'control.nacp')
        fixture = root / 'launcher.json'
        fixture.write_text(json.dumps(data))
        executable = root / 'touch-layouts'
        subprocess.run(['xcrun', '--sdk', 'macosx', 'swiftc', '-swift-version', '5', '-parse-as-library',
                        '-module-cache-path', str(root / 'module-cache'), '-I', str(stage / 'dm/host'),
                        str(stage / 'dm/ios/Sources/LauncherSettings.swift'),
                        str(Path(__file__).resolve().parents[1] / 'tests/touch_layout_library.swift'),
                        '-o', str(executable)], check=True, timeout=180)
        subprocess.run([str(executable), str(fixture)], check=True, timeout=60)


if __name__ == '__main__':
    main()
