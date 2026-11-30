"""Build a deterministic Linux Lambda ZIP. Downloads require explicit owner approval.

Run with Python 3.12. No credentials or AWS calls; never place secrets in this tree.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parent
if sys.version_info[:2] != (3, 12):
    raise SystemExit('Use Python 3.12 to package the Lambda runtime dependencies')
with tempfile.TemporaryDirectory(prefix='job-agent-session-') as directory:
    stage = Path(directory)
    subprocess.run([sys.executable, '-m', 'pip', '--isolated', 'install', '--index-url', 'https://pypi.org/simple', '--only-binary=:all:',
                    '--platform', 'manylinux_2_28_x86_64',
                    '--platform', 'manylinux2014_x86_64', '--python-version', '3.12',
                    '--implementation', 'cp', '--abi', 'cp312', '--no-compile',
                    '--target', str(stage), '-r', str(root / 'requirements.txt')], check=True)
    for name in ('session_handler.py', 'session_store.py'):
        (stage / name).write_bytes((root / name).read_bytes())
    with zipfile.ZipFile(root / '.session.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(stage.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                entry = zipfile.ZipInfo(path.relative_to(stage).as_posix(), (2026, 1, 1, 0, 0, 0))
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
