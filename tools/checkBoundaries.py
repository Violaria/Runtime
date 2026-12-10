#!/usr/bin/env python3
"""Check repository boundaries and immutable Protocol artifacts without sibling source."""

from pathlib import Path
import hashlib
import json
import tomllib

root = Path(__file__).resolve().parents[1]
allowed = {
    'ArmillaryKernel': {'ArmillaryProtocol'},
    'ArmillaryProject': {'ArmillaryProtocol', 'ArmillaryKernel'},
    'ArmillaryCore': {'ArmillaryProtocol', 'ArmillaryKernel'},
    'ArmillaryStore': {'ArmillaryCore', 'ArmillaryProtocol'},
    'ArmillaryDrivers': {'ArmillaryCore', 'ArmillaryProtocol'},
    'ArmillaryTools': {'ArmillaryCore', 'ArmillaryProtocol'},
    'ArmillaryMemoryIndex': {'ArmillaryCore', 'ArmillaryProtocol'},
    'ArmillaryGateway': {'ArmillaryCore', 'ArmillaryProtocol'},
    'ArmillaryHost': {
        'ArmillaryGateway',
        'ArmillaryMemoryIndex',
        'ArmillaryCore',
        'ArmillaryStore',
        'ArmillaryDrivers',
        'ArmillaryTools',
        'ArmillaryProtocol',
    },
}
workspace = tomllib.loads((root / 'Cargo.toml').read_text())['workspace']['dependencies']
for path in (root / 'crates').glob('*/Cargo.toml'):
    data = tomllib.loads(path.read_text())
    name = data['package']['name']
    for Table in [data, *data.get('target', {}).values()]:
        for Kind in ['dependencies', 'build-dependencies', 'dev-dependencies']:
            for Key, Spec in Table.get(Kind, {}).items():
                Base = path.parent
                if isinstance(Spec, dict) and Spec.get('workspace'):
                    Spec = workspace[Key]
                    Base = root
                Dependency = Spec.get('package', Key) if isinstance(Spec, dict) else Key
                if Kind != 'dev-dependencies' or name == 'ArmillaryKernel':
                    if Dependency.startswith('Armillary') and Dependency not in allowed[name]:
                        raise SystemExit(f'Forbidden dependency: {name} -> {Dependency}')
                    if (
                        Dependency == 'axum'
                        or name == 'ArmillaryKernel'
                        and Dependency in {'sqlx', 'rusqlite', 'ratatui', 'crossterm', 'cxx-qt', 'qmetaobject'}
                    ):
                        raise SystemExit(f'Concrete adapter in {name}: {Dependency}')
                if (
                    isinstance(Spec, dict)
                    and 'path' in Spec
                    and not (Base / Spec['path']).resolve().is_relative_to(root)
                ):
                    raise SystemExit(f'External source path: {name}/{Key}')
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
    if any(x in text for x in ['../Client', '../Server', 'ArmillaryCli']):
        raise SystemExit(f'Host/UI transport dependency: {path}')
    # Integration tests may host simulated inference APIs. Production Host code
    # remains listener-free, and axum must not enter regular crate dependencies.
    if 'use axum' in text and not {'tests', 'Tests'}.intersection(path.relative_to(root / 'crates').parts):
        raise SystemExit(f'Host/UI transport dependency: {path}')
print('Runtime dependency boundaries and Protocol provenance passed.')
