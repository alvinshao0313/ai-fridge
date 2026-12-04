"""一次性校验并展开当前前端变更。只允许源码/文档路径，禁止修改后端和云端资源。"""
import base64, hashlib, json, lzma, os
from pathlib import Path
ROOT = Path.cwd().resolve()
CHUNKS = ROOT / '.github/frontend-transfer'
EXPECTED = '8e55841913e51b166d5cff9e51933c09efc35ac019e157b11b0736caa3cef82f'
parts = sorted(CHUNKS.glob('part-*.b64'))
if len(parts) != 10:
    raise SystemExit('传输片段数量不符；不写入任何源文件')
packed = base64.b64decode(''.join(p.read_text().strip() for p in parts), validate=True)
if hashlib.sha256(packed).hexdigest() != EXPECTED:
    raise SystemExit('传输校验和不符；不写入任何源文件')
data = json.loads(lzma.decompress(packed))
if data['base_commit'] != '739f6be749397eeef6fcf4c077f0d12c8abe810a':
    raise SystemExit('错误基线')
seen = set()
for change in data['changes']:
    name = change['path']
    target = ROOT / name
    if name in seen or '..' in Path(name).parts or Path(name).is_absolute():
        raise SystemExit('非法或重复路径')
    seen.add(name)
    if not (name == 'README.md' or name.startswith(('apps/miniprogram/', 'docs/'))):
        raise SystemExit('超出本次前端与文档范围')
    if not target.resolve().is_relative_to(ROOT) or target.is_symlink():
        raise SystemExit('禁止符号链接')
    old = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
    if old != change['expected_sha256']:
        raise SystemExit('源文件已变化，拒绝覆盖：' + name)
    if change['op'] not in ('write', 'append', 'delete'):
        raise SystemExit('未知操作')
for change in data['changes']:
    target = ROOT / change['path']
    if change['op'] == 'delete':
        target.unlink()
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        prefix = target.read_text(encoding='utf-8') if change['op'] == 'append' else ''
        target.write_text(prefix + change['text'], encoding='utf-8')
paths = [x['path'] for x in data['changes']]
paths.append('apps/miniprogram/package-lock.json')
Path(os.environ['RUNNER_TEMP'], 'frontend-paths.txt').write_text('\n'.join(paths) + '\n')
print('校验并同步源码及文档：', len(data['changes']), '项；未修改后端或云端配置')
