"""验证实际部署 ZIP 的 HTTP 模式，无云端密钥、无真实网络访问。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    with zipfile.ZipFile(sys.argv[1]) as z:
        z.extractall(root)
    env={k:v for k,v in os.environ.items() if not k.startswith(('PG','CLOUDBASE_','DATABASE_','AI_FRIDGE_'))}
    env.update(APP_ENV='production',DATABASE_BACKEND='cloudbase_http',
               DATABASE_URL='sqlite://',PYTHONPATH=f'{root / "third_party"}:{root}')
    # -S 不借用 runner 依赖；HTTP 模式不能创建 TCP/SQLite 引擎。
    subprocess.run([sys.executable,'-S','-c', '''
import sys
from fastapi.testclient import TestClient
from app.main import app
assert 'app.core.database' not in sys.modules
with TestClient(app) as c:
    assert c.get('/health').status_code == 200
    assert c.get('/health/build').json()['database_backend'] == 'cloudbase_http'
    r=c.get('/api/v1/ingredients')
    assert r.status_code == 503 and r.json()['error']['code'] == 'TEST_ACCESS_NOT_CONFIGURED'
print('HTTP 模式打包检查通过：未创建 TCP 引擎，缺少测试令牌时拒绝业务访问。')
'''],cwd=root,env=env,check=True,timeout=30)
