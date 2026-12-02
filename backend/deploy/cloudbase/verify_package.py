"""检查部署 ZIP，在隔离目录运行迁移、词典导入和 /health；绝不访问云端。"""
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile


def verify(archive: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="ai-fridge-package-") as directory:
        root = Path(directory)
        with zipfile.ZipFile(archive) as package:
            names = set(package.namelist())
            required = {"scf_bootstrap", "app/main.py", "app/core/config.py", "alembic.ini",
                        "scripts/seed_ingredients.py", "data/ingredients/common_ingredients.json", "BUILD_INFO.json"}
            if not required <= names:
                raise RuntimeError(f"部署包缺少文件：{sorted(required - names)}")
            for name in names:
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or path.name == ".env":
                    raise RuntimeError("部署包含不安全路径或环境密钥文件")
            mode = package.getinfo("scf_bootstrap").external_attr >> 16
            if not mode & 0o111:
                raise RuntimeError("scf_bootstrap 缺少执行权限")
            package.extractall(root)
        # 强制使用临时 SQLite；不允许继承任何 PG_* 或生产连接串。
        env = {k: v for k, v in os.environ.items() if not k.startswith("PG_") and k != "DATABASE_URL"}
        env.update(APP_ENV="test", DATABASE_URL=f"sqlite:///{root / 'smoke.db'}",
                   PYTHONPATH=f"{root / 'third_party'}:{root}",
                   APP_ROOT=str(root), PYTHON_BIN=sys.executable)
        def run(*args: str) -> None:
            subprocess.run([sys.executable, "-S", *args], cwd=root, env=env, check=True, timeout=60)
        # -S 禁止借用 runner 的 site-packages，确认第三方依赖确实随包提供。
        run("-c", "import fastapi, sqlalchemy, psycopg, pydantic_settings; from app.main import app")
        run("-m", "alembic", "upgrade", "head")
        run("scripts/seed_ingredients.py")
        run("scripts/seed_ingredients.py")
        with (root / "startup.log").open("w+") as log:
            process = subprocess.Popen(["bash", "scf_bootstrap"], cwd=root, env=env, stdout=log, stderr=log)
            try:
                for _ in range(50):
                    if process.poll() is not None:
                        raise RuntimeError("启动脚本提前退出")
                    try:
                        with urllib.request.urlopen("http://127.0.0.1:9000/health", timeout=1) as response:
                            assert json.load(response)["status"] == "ok"
                        break
                    except (urllib.error.URLError, TimeoutError):
                        time.sleep(0.2)
                else:
                    raise RuntimeError("/health 未在时限内返回")
                with urllib.request.urlopen("http://127.0.0.1:9000/api/v1/ingredients", timeout=5) as response:
                    ingredients = json.load(response)
                assert len(ingredients) >= 60
                assert any(item["canonical_name"] == "西红柿" for item in ingredients)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                log.seek(0)
                print(log.read())
        print("部署包结构、依赖导入、迁移、重复词典导入及 HTTP 检查通过；云端网络/数据库尚未验证。")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
