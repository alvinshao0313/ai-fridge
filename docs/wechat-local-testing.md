# 微信小程序本地测试指南（WeChat Local Testing）

本文用于没有正式小程序 AppID、后端运行在开发电脑上的 V0.1 测试。

> English: This guide explains how to run the WeChat mini-program in Developer Tools against a locally hosted API.

## 一、准备工具

1. 安装 Node.js 18 或 20 LTS。
2. 安装微信开发者工具：https://developers.weixin.qq.com/miniprogram/dev/devtools/download.html
3. 克隆仓库：

```bash
git clone https://github.com/alvinshao0313/ai-fridge.git
cd ai-fridge
```

## 二、启动本地后端（Docker 方式）

在仓库根目录执行：

```bash
cp .env.example .env
docker compose up --build -d
```

检查服务：

- 健康检查：http://127.0.0.1:8000/health
- API 文档：http://127.0.0.1:8000/docs

首次启动后，导入内置食材词典：

```bash
docker compose exec api python scripts/seed_ingredients.py
```

查看后端日志：

```bash
docker compose logs -f api
```

停止服务：

```bash
docker compose down
```

如需同时删除本地 PostgreSQL 测试数据（谨慎操作）：

```bash
docker compose down -v
```

## 三、启动微信小程序编译

```bash
cd apps/miniprogram
npm install
npm run dev:weixin
```

uni-app 默认会将微信小程序编译产物输出到项目的 `dist/dev/mp-weixin` 目录。

## 四、导入微信开发者工具

1. 打开微信开发者工具。
2. 选择「小程序」项目。
3. 项目目录选择：`apps/miniprogram/dist/dev/mp-weixin`。
4. AppID 暂时没有时，选择开发者工具提供的「测试号」或「不使用 AppID / 游客模式」（具体名称随工具版本可能不同）。
5. 项目导入后，打开「详情 → 本地设置」。
6. 开发阶段勾选「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」。
7. 点击编译，检查首页、库存和添加食材页面。

项目的 `src/manifest.json` 中微信 AppID 留空是有意的。不要把占位字符串当成真实 AppID。

## 五、模拟器 API 地址

当前开发默认 API 地址：

```text
http://127.0.0.1:8000/api/v1
```

微信开发者工具模拟器运行在同一台电脑时，可以先使用该地址。

如果要改地址，可在启动前设置 Vite 环境变量：

macOS / Linux：

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1 npm run dev:weixin
```

Windows PowerShell：

```powershell
$env:VITE_API_BASE_URL="http://127.0.0.1:8000/api/v1"
npm run dev:weixin
```

## 六、真机预览的额外要求

手机不能使用电脑的 `127.0.0.1`。需要：

1. 手机和开发电脑连接同一个局域网。
2. 将 API 地址改为开发电脑的局域网 IP，例如 `http://192.168.1.20:8000/api/v1`（示例地址，必须替换成自己的 IP）。
3. 确认电脑防火墙允许手机访问 8000 端口。
4. 微信小程序真机通常要求已配置合法 HTTPS request 域名；本地 HTTP 地址和开发者工具的跳过校验设置不能代替正式域名配置。
5. 如果使用临时 HTTPS 隧道，只用于测试，不要暴露含真实个人数据的开发数据库。

没有正式 AppID 和合法 HTTPS 域名时，先完成开发者工具模拟器测试；真机预览能力取决于微信当前测试号和工具的限制。

## 七、建议验收顺序

- [ ] `/health` 返回 `{"status":"ok","version":"0.1.0"}`
- [ ] `/docs` 可以打开
- [ ] 食材词典接口能返回内置食材
- [ ] 微信开发者工具成功编译
- [ ] 首页可以打开
- [ ] 库存页能加载默认开发家庭
- [ ] 添加一批西红柿（5 个、750g）
- [ ] 添加第二批西红柿（3 个、450g）
- [ ] 两批次在库存列表中分别显示
- [ ] 记录第一批消耗 2 个、300g
- [ ] 第一批剩余 3 个、450g，第二批不变

## 八、常见问题

### 页面提示网络错误

先在浏览器打开 `http://127.0.0.1:8000/health`。如果打不开，先检查 Docker 服务和端口。

### 编译提示找不到 uni 命令

确认在 `apps/miniprogram` 目录执行过 `npm install`，再执行 `npm run dev:weixin`。

### 微信开发者工具提示合法域名错误

开发阶段在「详情 → 本地设置」勾选跳过合法域名和 HTTPS 校验。该设置只适用于开发调试，不代表线上环境可以使用 HTTP。

### 看不到食材

确认已执行 `docker compose exec api python scripts/seed_ingredients.py`，并检查后端日志。

## 安全说明

当前 V0.1 默认家庭接口是单人开发辅助功能，没有用户认证和家庭隔离。仅允许本机或可信局域网测试，不要部署到公网或录入敏感数据。
