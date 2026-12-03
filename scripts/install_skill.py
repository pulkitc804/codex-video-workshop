#!/usr/bin/env python3
"""Install this self-contained workshop as a local Codex skill."""
import argparse
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
FILES = ['SKILL.md', 'make_video.py', 'README.md', 'requirements.txt',
         'requirements-neural.txt', 'requirements-local-neural.txt']
DIRECTORIES = ['agents', 'storyboards', 'scripts']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_root = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex')))
    parser.add_argument('--destination', type=Path,
                        default=default_root / 'skills' / 'make-explainer-video')
    parser.add_argument('--replace', action='store_true',
                        help='Update the workshop files in an existing installation.')
    args = parser.parse_args()
    destination = args.destination.expanduser().resolve()
    if destination == ROOT:
        print(f'This folder is already the installed skill: {destination}')
        return
    if destination.is_relative_to(ROOT):
        parser.error('Choose an installation directory outside the source repository.')
    if destination.exists() and not args.replace:
        parser.error('The destination already exists. Use --replace to update it.')
    for filename in FILES:
        if not (ROOT / filename).is_file():
            parser.error(f'Missing source file: {filename}')
    destination.mkdir(parents=True, exist_ok=True)
    for filename in FILES:
        shutil.copy2(ROOT / filename, destination / filename)
    for directory in DIRECTORIES:
        shutil.copytree(ROOT / directory, destination / directory,
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    print(f'Installed $make-explainer-video at {destination}')


if __name__ == '__main__':
    main()
