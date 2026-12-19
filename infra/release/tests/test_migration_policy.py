import json
from pathlib import Path
import tempfile
import unittest

from infra.release.core import ReleaseError
from infra.release.migration_policy import declarations


class MigrationPolicyTest(unittest.TestCase):
    def test_requires_exact_mode_and_hash_for_every_pending_migration(self):
        compatible = 'V61__compatible.sql'
        irreversible = 'V62__irreversible.sql'
        hashes = {compatible: 'a' * 64, irreversible: 'b' * 64}
        modes = {compatible: 'compatible', irreversible: 'irreversible'}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'declarations.json'
            with self.assertRaisesRegex(ReleaseError, 'MIGRATION_DECLARATION_MISSING_OR_CHANGED'):
                declarations([compatible], hashes, path)
            document = {name: {'sha256': hashes[name], 'mode': modes[name]} for name in modes}
            path.write_text(json.dumps(document))
            self.assertEqual(modes, declarations(list(modes), hashes, path))
            changed = {**hashes, compatible: 'c' * 64}
            with self.assertRaisesRegex(ReleaseError, 'MIGRATION_DECLARATION_MISSING_OR_CHANGED'):
                declarations(list(modes), changed, path)
            document[irreversible]['mode'] = 'unknown'
            path.write_text(json.dumps(document))
            with self.assertRaises(ReleaseError):
                declarations(list(modes), hashes, path)
            self.assertEqual({}, declarations([], hashes, path))
