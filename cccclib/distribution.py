"""Inspect built Python distributions without extracting or executing them."""
from __future__ import annotations

import argparse
import fnmatch
import json
import stat
import tarfile
import zipfile
from pathlib import Path


def _name(value):
    if (not isinstance(value, str) or not value or '\\' in value or ':' in value
            or any(c in value for c in ('\x00', '\n', '\r'))
            or any(part in ('', '.', '..') for part in value.split('/'))):
        raise ValueError(f"unsafe distribution path: {value!r}")
    return value


def distribution_members(path):
    """Return sorted regular member paths; strip the single sdist root only.

    This is a header inventory, not CRC/content verification or installation.
    Wheel .data and .dist-info paths are intentionally not rewritten.
    """
    path = Path(path)
    names = set()
    roots = set()

    def add(name, directory=False):
        name = _name(name.rstrip('/') if directory else name)
        if name in names:
            raise ValueError(f"duplicate distribution member: {name}")
        names.add(name)
        if path.name.endswith('.tar.gz'):
            roots.add(name.split('/')[0])
        if not directory:
            files.append(name)

    files = []
    if path.suffix == '.whl':
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                kind = stat.S_IFMT(member.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or (
                        kind == stat.S_IFDIR and not member.is_dir()) or (
                        kind == stat.S_IFREG and member.is_dir()):
                    raise ValueError(f"unsupported wheel member: {member.filename}")
                # ZipInfo.filename can normalize separators or truncate at NUL.
                add(member.orig_filename, member.is_dir())
        metadata = {name.rsplit('/', 1)[0] for name in files
                    if name.count('/') == 1 and name.endswith('.dist-info/WHEEL')}
        if len(metadata) != 1 or not all(
                f'{next(iter(metadata))}/{name}' in files for name in ('METADATA', 'RECORD')):
            raise ValueError('wheel needs one WHEEL, METADATA and RECORD directory')
    elif path.name.endswith('.tar.gz'):
        with tarfile.open(path, 'r:gz') as archive:
            for member in archive:
                if not (member.isfile() or member.isdir()):
                    raise ValueError(f"unsupported sdist member: {member.name}")
                add(member.name, member.isdir())
        if len(roots) != 1 or any('/' not in name for name in files):
            raise ValueError('sdist needs one enclosing directory')
        files = [name.split('/', 1)[1] for name in files]
        if 'pyproject.toml' not in files or 'PKG-INFO' not in files:
            raise ValueError('sdist needs pyproject.toml and PKG-INFO')
    else:
        raise ValueError('expected .whl or .tar.gz Python distribution')
    return sorted(files)


def audit_distribution(path, *, required=(), forbidden=()):
    """Check exact required paths and explicit forbidden shell-style patterns.

    Consumers own the contract. The audit never assumes that all source files
    must ship, or that README/license/metadata are universally unnecessary.
    """
    required = tuple(_name(name) for name in required)
    forbidden = tuple(_name(pattern) for pattern in forbidden)
    if not required:
        raise ValueError('at least one required path must be declared')
    members = distribution_members(path)
    missing = sorted(set(required) - set(members))
    unexpected = sorted(name for name in members
                        if any(fnmatch.fnmatchcase(name, p) for p in forbidden))
    return {'schema': 'python-distribution-members/1', 'members': members,
            'missing': missing, 'unexpected': unexpected,
            'passed': not missing and not unexpected}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--require', action='append', required=True, dest='required')
    parser.add_argument('--forbid', action='append', default=[], dest='forbidden')
    args = parser.parse_args(argv)
    try:
        report = audit_distribution(args.archive, required=args.required,
                                    forbidden=args.forbidden)
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
        parser.exit(2, f'distribution: {exc}\n')
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
