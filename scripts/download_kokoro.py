#!/usr/bin/env python3
"""Download the official Kokoro ONNX assets and verify their SHA256 checksums."""
import argparse
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlopen

BASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
ASSETS = {
    'kokoro-v1.0.int8.onnx': 'ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c',
    'voices-v1.0.bin': 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',
}


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path,
                        default=Path.home() / '.cache' / 'codex-video-workshop' / 'kokoro')
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for name, expected in ASSETS.items():
        destination = args.directory / name
        if destination.is_file() and digest(destination) == expected:
            print(f'Verified: {destination}', flush=True)
            continue
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=args.directory, delete=False) as target:
                temporary = Path(target.name)
                with urlopen(BASE + name, timeout=60) as response:
                    while chunk := response.read(1024 * 1024):
                        target.write(chunk)
            if digest(temporary) != expected:
                raise ValueError(f'Checksum mismatch for {name}; existing asset was preserved.')
            temporary.replace(destination)
            print(f'Downloaded and verified: {destination}', flush=True)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
