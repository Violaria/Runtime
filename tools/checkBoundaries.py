#!/usr/bin/env python3
"""Check repository boundaries and immutable Protocol artifacts without sibling source."""

from pathlib import Path
import hashlib
import json
import tomllib

root = Path(__file__).resolve().parents[1]
allowed = {
    'armillaryProject': {'armillaryProtocol'},
    'armillaryCore': {'armillaryProtocol'},
    'armillaryStore': {'armillaryCore', 'armillaryProtocol'},
    'armillaryDrivers': {'armillaryCore', 'armillaryProtocol'},
    'armillaryTools': {'armillaryCore', 'armillaryProtocol'},
    'armillaryMemoryIndex': {'armillaryCore', 'armillaryProtocol'},
    'armillaryGateway': {'armillaryCore', 'armillaryProtocol'},
    'armillaryHost': {
        'armillaryGateway',
        'armillaryMemoryIndex',
        'armillaryCore',
        'armillaryStore',
        'armillaryDrivers',
        'armillaryTools',
        'armillaryProtocol',
    },
}
workspace = tomllib.loads((root / 'Cargo.toml').read_text())['workspace']['dependencies']
for path in (root / 'crates').glob('*/Cargo.toml'):
    data = tomllib.loads(path.read_text())
    name = data['package']['name']
    for dependency, spec in data.get('dependencies', {}).items():
        if dependency.startswith('armillary') and dependency not in allowed[name]:
            raise SystemExit(f'Forbidden dependency: {name} -> {dependency}')
        if isinstance(spec, dict) and spec.get('workspace'):
            spec = workspace[dependency]
            base = root
        else:
            base = path.parent
        if isinstance(spec, dict) and 'path' in spec and not (base / spec['path']).resolve().is_relative_to(root):
            raise SystemExit(f'External source path: {name}/{dependency}')
for package in (root / 'vendor').iterdir():
    provenance = json.loads((package / 'provenance.json').read_text())
    actual = {str(p.relative_to(package)) for p in package.rglob('*') if p.is_file() and p.name != 'provenance.json'}
    expected = set(provenance['files'])
    if actual != expected:
        raise SystemExit(f'Unexpected artifact files: {package.name}')
    for name, expected in provenance['files'].items():
        if hashlib.sha256((package / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Protocol artifact drift: {package.name}/{name}')
for path in (root / 'crates').rglob('*.rs'):
    text = path.read_text()
    if any(x in text for x in ['../Client', '../Server', 'armillaryCli']):
        raise SystemExit(f'Host/UI transport dependency: {path}')
    # Integration tests may host simulated inference APIs. Production Host code
    # remains listener-free, and axum must not enter regular crate dependencies.
    if 'use axum' in text and 'tests' not in path.relative_to(root / 'crates').parts:
        raise SystemExit(f'Host/UI transport dependency: {path}')
for path in (root / 'crates').glob('*/Cargo.toml'):
    if 'axum' in tomllib.loads(path.read_text()).get('dependencies', {}):
        raise SystemExit(f'HTTP server in Runtime dependencies: {path}')
print('Runtime dependency boundaries and Protocol provenance passed.')
