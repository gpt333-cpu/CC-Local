"""Build only the reviewed CC Local skill and its manifest, without network access."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/cc-local'
FILES = ('.claude-plugin/plugin.json', 'skills/workspace/SKILL.md')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def package(tag):
    files = sorted(p.relative_to(PLUGIN).as_posix() for p in PLUGIN.rglob('*')
                   if p.is_file() or p.is_symlink())
    check(files == list(FILES), 'unexpected file or missing plugin file')
    data = {}
    for name in FILES:
        path = PLUGIN / name
        check(path.resolve() == path and path.is_file(), 'link in package')
        buf = path.read_bytes()
        check(0 < len(buf) <= 16384, 'invalid file size')
        text = buf.decode('utf-8')
        check(not re.search(r'[\x00-\x08\x0b-\x1f\x7f]|://|(?:\d{1,3}\.){3}\d{1,3}|'
                            r'[\w.-]+@[\w.-]+\.\w+|BEGIN .*PRIVATE KEY|gh[pousr]_|github_pat_|'
                            r'(?i:bearer\s+\S+|[a-z]:\\|/root/|/home/|/users/|token\s*[=:])', text),
              'unexpected address, secret, path or control character')
        data[name] = buf
    info = json.loads(data[FILES[0]])
    check(set(info) == {'name', 'author', 'description', 'version'} and info['name'] == 'cc-local',
          'invalid plugin metadata')
    version = info['version']
    check(re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', version), 'invalid version')
    check(not tag or tag == 'v' + version, 'tag does not match version')
    catalog = json.loads((ROOT / '.claude-plugin/marketplace.json').read_bytes())
    entries = catalog['plugins']
    check(catalog['name'] == 'cc-local-marketplace' and len(entries) == 1 and
          entries[0]['name'] == info['name'] and entries[0]['source'] == './plugins/cc-local',
          'marketplace entry does not match plugin')
    check(data[FILES[1]].startswith(b'---\nname: workspace\ndescription: ') and
          b'\n---\n' in data[FILES[1]], 'invalid skill metadata')
    description = 'Server directory connector for remote code development.'
    check(all(d == description for d in (catalog['metadata']['description'], entries[0]['description'],
                                         info['description'])), 'inconsistent description')
    check(data[FILES[1]].decode() == f'---\nname: workspace\ndescription: {description}\n---\n\n{description}\n',
          'unexpected workspace instructions')
    check((ROOT / 'README.md').read_bytes() == f'# CC Local\n\n{description}\n'.encode(), 'unexpected README')
    out = ROOT / 'dist'
    out.mkdir(exist_ok=True)
    archive = out / 'cc-local.zip'
    with ZipFile(archive, 'w') as z:
        for name, buf in data.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, buf)
    digest = sha256(archive.read_bytes()).hexdigest()
    (out / 'SHA256SUMS').write_bytes(f'{digest}  {archive.name}\n'.encode())
    print('cc-local', version, digest)


if __name__ == '__main__':
    package(sys.argv[1] if len(sys.argv) > 1 else None)
