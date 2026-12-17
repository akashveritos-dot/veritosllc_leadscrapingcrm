"""Usage: python scripts/import_verified_leads.py
Backs up source + target, imports once, verifies every field, backs up again, writes docs/import_report.md."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, backup, importer

target, source = config.env('MIGRATION_DATABASE_URL'), config.env('SOURCE_DATABASE_URL')
before = [backup.dump(source, 'before-import'), backup.dump(target, 'before-import')]
rep = importer.run_import(target, source, ' | '.join(before), lambda: backup.dump(target, 'after-import'))
out = config.ROOT / 'docs' / 'import_report.json'
out.write_text(json.dumps(rep, indent=1, default=str))
print(json.dumps({k: rep[k] for k in ('rows_read', 'counts', 'problems', 'duplicates', 'checksum_before', 'checksum_after')}, indent=1, default=str))
sys.exit(1 if rep['problems'] else 0)
