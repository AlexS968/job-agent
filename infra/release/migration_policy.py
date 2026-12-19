"""Integrity-bound mode declarations for migrations pending against the deployed baseline."""
import json
from pathlib import Path
import re
from .core import digest, require

DECLARATIONS = Path('infra/release/migrations.json')
DIRECTORY = Path('src/main/resources/db/migration')


def declarations(pending, hashes, path=DECLARATIONS):
    document = json.loads(path.read_text()) if path.exists() else {}
    require(isinstance(document, dict), 'MIGRATION_DECLARATION_INVALID')
    result = {}
    for filename in pending:
        require(re.fullmatch(r'V[0-9]+__[A-Za-z0-9_]+[.]sql', filename), 'MIGRATION_DECLARATION_INVALID')
        entry = document.get(filename)
        require(isinstance(entry, dict) and set(entry) == {'sha256', 'mode'}
                and entry['mode'] in ('compatible', 'irreversible')
                and entry['sha256'] == hashes[filename], 'MIGRATION_DECLARATION_MISSING_OR_CHANGED')
        result[filename] = entry['mode']
    return result


def verify_new_migrations(baseline, git):
    previous = set(git('ls-tree', '-r', '--name-only', baseline, str(DIRECTORY)).splitlines())
    current = {path.name: digest(path.read_bytes()) for path in DIRECTORY.glob('V*__*.sql')}
    pending = [name for name in current if str(DIRECTORY / name) not in previous]
    return declarations(pending,current)
