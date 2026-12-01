# CloudBase HTTP 云函数部署包构建

本目录提供 FastAPI HTTP 云函数的可重复构建脚本。

## 构建要求

- Linux 环境优先（建议 Ubuntu / WSL2）。
- Python 3.11。
- 可访问 PyPI。
- zip 命令。

## 构建

从仓库根目录执行：

```bash
bash backend/deploy/cloudbase/build.sh
```

脚本会将依赖安装到 `third_party/`，并生成：

```text
backend/.cloudbase-build/ai-fridge-http-function.zip
```

依赖必须与 CloudBase Python 3.11 Linux 运行时兼容。Windows 原生环境不建议直接构建含二进制依赖的部署包；可使用 WSL2 或 Linux 容器。

## 控制台部署

1. CloudBase 控制台选择目标环境。
2. 进入云函数，创建 HTTP 云函数。
3. 运行时选择 Python 3.11。
4. 上传上述 ZIP。
5. 配置环境变量 `DATABASE_URL` 和 `APP_ENV=production`。
6. 确认 HTTP 函数监听 9000 端口。
7. 创建完成后查看日志，并测试 `/health`。

不要在云函数启动脚本中执行 Alembic 迁移。首次迁移请在受控管理终端单独执行。
