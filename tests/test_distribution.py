"""Distribution contract fixtures: missing files must not pass as green."""
import io
import stat
import tarfile
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from cccclib.distribution import audit_distribution, distribution_members


class DistributionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def wheel(self, files, name='example.whl'):
        path = self.root / name
        with zipfile.ZipFile(path, 'w') as archive:
            for item in ['example-1.dist-info/WHEEL', 'example-1.dist-info/METADATA',
                         'example-1.dist-info/RECORD', *files]:
                archive.writestr(item, b'fixture')
        return path

    def sdist(self, files):
        path = self.root / 'example.tar.gz'
        with tarfile.open(path, 'w:gz') as archive:
            for name in ['example-1/pyproject.toml', 'example-1/PKG-INFO', *files]:
                item = tarfile.TarInfo(name)
                item.size = 1
                archive.addfile(item, io.BytesIO(b'x'))
        return path

    def test_positive_and_missing_or_unexpected(self):
        files = ['entry.py', 'lib/__init__.py', 'lib/schema.json',
                 'example-1.dist-info/licenses/LICENSE']
        required = files
        forbidden = ['tests/*', 'docs/*', '*/README.md']
        self.assertTrue(audit_distribution(self.wheel(files), required=required,
                                           forbidden=forbidden)['passed'])
        for removed in files:
            with self.subTest(removed=removed):
                result = audit_distribution(self.wheel([f for f in files if f != removed]),
                                            required=required, forbidden=forbidden)
                self.assertFalse(result['passed'])
                self.assertEqual(result['missing'], [removed])
        result = audit_distribution(self.wheel(files + ['docs/case.md', 'lib/README.md']),
                                    required=required, forbidden=forbidden)
        self.assertFalse(result['passed'])
        self.assertEqual(result['unexpected'], ['docs/case.md', 'lib/README.md'])

    def test_sdist_root_and_metadata(self):
        path = self.sdist(['example-1/entry.py', 'example-1/README.md', 'example-1/LICENSE'])
        self.assertTrue(audit_distribution(path, required=['entry.py', 'LICENSE'],
                                           forbidden=['docs/*'])['passed'])
        self.assertIn('README.md', distribution_members(path))
        with self.assertRaises(ValueError):
            distribution_members(self.sdist(['foreign/entry.py']))

    def test_raw_wheel_member_names(self):
        # The ZIP writer itself may normalize invalid names on Windows.
        for invalid in (b'a\\b', b'a\x00b'):
            with self.subTest(invalid=invalid):
                path = self.wheel(['a/b'])
                raw = path.read_bytes()
                self.assertEqual(raw.count(b'a/b'), 2)
                path.write_bytes(raw.replace(b'a/b', invalid))
                with self.assertRaises(ValueError):
                    distribution_members(path)

    def test_invalid_members_and_vacuous_contract(self):
        for invalid in ['../escape.py', '/absolute.py', 'a/../b']:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                distribution_members(self.wheel([invalid]))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            duplicate = self.wheel(['entry.py', 'entry.py'])
        with self.assertRaises(ValueError):
            distribution_members(duplicate)
        path = self.wheel(['entry.py'])
        with zipfile.ZipFile(path, 'a') as archive:
            link = zipfile.ZipInfo('link')
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(link, '../outside')
        with self.assertRaises(ValueError):
            distribution_members(path)
        with self.assertRaises(ValueError):
            audit_distribution(self.wheel(['entry.py']))
        with self.assertRaises(ValueError):
            distribution_members(self.sdist(['example-1/../escape.py']))
