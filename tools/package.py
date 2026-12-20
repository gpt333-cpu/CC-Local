"""Build only the reviewed CC Local plugin and standalone runner, without network access."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/cc-local'
FILES = (
    '.claude-plugin/plugin.json',
    'LICENSE',
    'cc_local/__init__.py',
    'cc_local/__main__.py',
    'cc_local/client.py',
    'cc_local/examples/sum.f90',
    'cc_local/examples/sum.py',
    'cc_local/examples/sum_mpi.f90',
    'cc_local/worker.py',
    'run.py',
    'skills/workspace/SKILL.md',
)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def source_files():
    check(PLUGIN.resolve() == PLUGIN, 'linked plugin directory')
    files = []
    for path in PLUGIN.rglob('*'):
        rel = path.relative_to(PLUGIN)
        check(not path.is_symlink(), f'linked file in package: {rel}')
        if path.is_dir() or '__pycache__' in rel.parts or any(
                part.endswith('.egg-info') for part in rel.parts):
            continue
        files.append(rel.as_posix())
    check(sorted(files) == list(FILES), 'unexpected or missing file: ' + str(set(files) ^ set(FILES)))
    data = {}
    for name in FILES:
        path = PLUGIN / name
        check(path.resolve() == path and path.is_file(), 'link in package')
        check(0 < path.stat().st_size <= 65536, 'unexpected file size')
        buf = path.read_bytes()
        text = buf.decode('utf-8')
        check(not re.search(r'[\x00-\x08\x0b-\x1f\x7f]|://|(?:\d{1,3}\.){3}\d{1,3}|'
                            r'[\w.-]+@[\w.-]+\.\w+|BEGIN .*PRIVATE KEY|gh[pousr]_|github_pat_|'
                            r'(?i:bearer\s+\S+|[a-z]:\\|/root/|/home/|/users/|token\s*[=:])', text),
              'unexpected address, secret, path or control character')
        if name.endswith('.py'):
            compile(text, name, 'exec')
        data[name] = buf
    return data


def verify(data, tag):
    check(data['LICENSE'] == (ROOT / 'LICENSE').read_bytes(), 'license mismatch')
    info = json.loads(data[FILES[0]])
    check(set(info) == {'name', 'author', 'description', 'version', 'license'} and
          info['name'] == 'cc-local' and info['license'] == 'MIT',
          'invalid plugin metadata')
    version = info['version']
    check(re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', version), 'invalid version')
    check(not tag or tag == 'v' + version, 'tag does not match version')
    catalog = json.loads((ROOT / '.claude-plugin/marketplace.json').read_bytes())
    entries = catalog['plugins']
    check(catalog['name'] == 'cc-local-marketplace' and len(entries) == 1 and
          entries[0]['name'] == info['name'] and entries[0]['source'] == './plugins/cc-local',
          'marketplace entry does not match plugin')
    description = info['description']
    check(description == catalog['metadata']['description'] == entries[0]['description'],
          'inconsistent description')
    expected = (f'---\nname: workspace\ndescription: {description}\n'
                'disable-model-invocation: true\n---\n')
    skill = data['skills/workspace/SKILL.md'].decode()
    check(skill.startswith(expected) and '${CLAUDE_PLUGIN_ROOT}/run.py' in skill,
          'expected explicit invocation and bundled runner')
    check(f'__version__ = "{version}"' in data['cc_local/__init__.py'].decode() and
          f'version = "{version}"' in (ROOT / 'pyproject.toml').read_text(encoding='utf-8'),
          'CLI version mismatch')
    return version


def package(tag=None):
    data = source_files()
    version = verify(data, tag)
    out = ROOT / 'dist'
    out.mkdir(exist_ok=True)
    archive = out / 'cc-local.zip'
    with ZipFile(archive, 'w') as z:
        for name, buf in data.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, buf, compress_type=ZIP_DEFLATED, compresslevel=9)
    digest = sha256(archive.read_bytes()).hexdigest()
    (out / 'SHA256SUMS').write_bytes(f'{digest}  {archive.name}\n'.encode())
    print('cc-local', version, digest)


if __name__ == '__main__':
    package(sys.argv[1] if len(sys.argv) > 1 else None)
