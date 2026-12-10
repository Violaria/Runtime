#!/usr/bin/env python3
"""Export a pinned Runtime snapshot sharing the consumer's Protocol artifact."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('vendor', type=Path)
args = parser.parse_args()
if subprocess.check_output(['git', 'status', '--porcelain'], cwd=root).strip():
    raise SystemExit('Commit Runtime before exporting a release')
revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
protocol = json.loads((root / 'vendor/armillaryProtocolRust/provenance.json').read_text())
consumer = json.loads((args.vendor / 'armillaryProtocolRust/provenance.json').read_text())
if protocol['revision'] != consumer['revision']:
    raise SystemExit('Consumer and Runtime must use the same Protocol revision')
target = args.vendor / 'armillaryRuntime'
if target.exists():
    shutil.rmtree(target)
target.mkdir(parents=True)
source_files = {}
for name in subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0'):
    if not name or not (
        name.startswith(('crates/', 'workers/', 'fixtures/'))
        or name in {'Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml', 'LICENSE.md', 'README.md', 'provenance.json'}
    ):
        continue
    path = root / name
    source_files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (target / name).parent.mkdir(parents=True, exist_ok=True)
    # Cargo uses mtimes for freshness; a newly exported revision must invalidate old builds.
    shutil.copy(path, target / name)
manifest = target / 'Cargo.toml'
text = manifest.read_text()
old = 'path = "vendor/armillaryProtocolRust"'
assert text.count(old) == 1
text = text.replace(old, 'path = "../armillaryProtocolRust"')
text = text.replace('exclude = ["vendor/armillaryProtocolRust"]', 'exclude = ["../armillaryProtocolRust"]')
manifest.write_text(text)
# The root provenance records the exported artifact; retain source provenance under a distinct name.
(target / 'provenance.json').rename(target / 'source-provenance.json')
files = {
    str(p.relative_to(target)): hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(target.rglob('*'))
    if p.is_file()
}
(target / 'provenance.json').write_text(
    json.dumps(
        {
            'repository': 'Armillary Runtime',
            'revision': revision,
            'protocolRevision': protocol['revision'],
            'protocolVersion': protocol['protocolVersion'],
            'adaptation': 'Cargo workspace Protocol path uses the consumer artifact; source provenance renamed.',
            'sourceFiles': source_files,
            'files': files,
        },
        indent=2,
    )
    + '\n'
)
print(f'Exported Runtime {revision} to {target}')
