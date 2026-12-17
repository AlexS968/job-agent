"""Offline verified-cache launcher checks."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo


class MavenDistributionTest(unittest.TestCase):
    def test_cache_miss_hit_and_corrupt_archive(self):
        if not all(shutil.which(command) for command in ('bash', 'sha512sum', 'unzip')):
            self.skipTest('GNU checksum and unzip required')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            name = 'apache-maven-3.9.11-bin.zip'
            original = root / name
            with ZipFile(original, 'w') as archive:
                executable = ZipInfo('apache-maven-3.9.11/bin/mvn')
                executable.create_system = 3
                executable.external_attr = 0o100755 << 16
                archive.writestr(executable, '#!/bin/sh\nprintf "%s\\n" "$@"\n')
            sha = hashlib.sha512(original.read_bytes()).hexdigest()
            properties = root / '.mvn/wrapper/maven-wrapper.properties'
            properties.parent.mkdir(parents=True)
            properties.write_text('distributionUrl=https://repo.maven.apache.org/maven2/org/apache/maven/'
                                  'apache-maven/3.9.11/' + name + '\ndistributionSha512Sum=' + sha + '\n')
            fake = root / 'curl'
            fake.write_text('''#!/bin/bash
while [[ $1 != --output ]]; do shift; done
cp -- "$MOCK_ZIP" "$2"
printf 'download\\n' >> "$HOME/download.log"
''')
            fake.chmod(0o755)
            script = root / 'ci-maven.sh'
            script.write_text(Path('infra/release/ci-maven.sh').read_text().replace(
                '03e2d65d4483a3396980629f260e25cac0d8b6f7f2791e4dc20bc83f9514db8d0f05b0479e699a5f34679250c49c8e52e961262ded468a20de0be254d8207076', sha))
            def invoke():
                env = dict(os.environ, HOME=temp, PATH=temp + os.pathsep + os.environ['PATH'],
                           MOCK_ZIP=str(original))
                return subprocess.run(['bash', str(script), '-B', 'verify'], env=env, cwd=root,
                                      text=True, capture_output=True, timeout=10)
            for _ in range(2):
                result = invoke()
                self.assertEqual((0, '-B\nverify\n'), (result.returncode, result.stdout), result.stderr)
            archive = root / '.m2/wrapper/dists/verified-archives' / sha / name
            archive.write_bytes(b'corrupted')
            self.assertEqual(0, invoke().returncode)
            self.assertEqual('download\ndownload\n', (root / 'download.log').read_text())
            archive.write_bytes(b'corrupted')
            original.write_bytes(b'corrupted download')
            self.assertNotEqual(0, invoke().returncode)
            self.assertFalse(archive.exists())
