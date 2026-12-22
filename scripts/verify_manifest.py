#!/usr/bin/env python3
"""Rehash files offline. Optionally check coverage against the Git index before release."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NAME = 'catalog/SHA256SUMS'


def verify(root=ROOT, *, tracked=False):
    lines = (root / NAME).read_text(encoding='utf-8').splitlines()
    files = set()
    for line in lines:
        digest, sep, name = line.partition('  ')
        path = root / name
        if (
            not sep
            or not re.fullmatch('[a-f0-9]{64}', digest)
            or name in files
            or name == NAME
            or Path(name).is_absolute()
            or '..' in Path(name).parts
            or root.resolve() not in path.resolve().parents
            or path.is_symlink()
            or not path.is_file()
        ):
            raise ValueError(f'Invalid, duplicate or missing entry {name}')
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Manifest mismatch for {name}')
        files.add(name)
    if not files:
        raise ValueError('Empty manifest')
    if tracked:
        paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
        missing = (set(paths) - {''}) ^ (files | {NAME})
        if missing:
            raise ValueError('Git index and manifest differ for ' + ', '.join(sorted(missing)))
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tracked', action='store_true', help='Also compare paths with git ls-files')
    args = parser.parse_args()
    print(f'Verified {verify(tracked=args.tracked)} SHA-256 entries.')


if __name__ == '__main__':
    main()
