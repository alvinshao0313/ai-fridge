# AI Fridge 小程序前端

微信与支付宝共用 uni-app + Vue 3 + TypeScript 页面和业务逻辑。

## 环境要求

- Node.js 18+
- npm
- 微信开发者工具
- 支付宝小程序开发者工具

## 安装依赖

```bash
cd apps/miniprogram
npm install
```

## 本地开发

```bash
npm run dev:weixin
npm run dev:alipay
```

## 构建发布

```bash
npm run build:weixin
npm run build:alipay
```

## 配置后端地址

修改 `src/config/index.ts` 中的 `apiBaseUrl`。真机调试时请使用开发电脑的局域网 IP 或 HTTPS 测试服务器地址，不要填写 `127.0.0.1`。

## 当前实现状态

当前已建立首页、库存列表和批次详情的基础页面与 API 请求封装。V0.1 尚未完成登录、家庭选择、真实库存联调、小票识别和完整交互闭环。

## v3 工程

执行 `npm ci`、安装 Python `cairosvg`，然后 `npm run icons`、`npm run typecheck`、`npm test`。图标构建同时生成演示数据映射。主页与其余入口共享 `src/components/Workbench.vue`，API 适配在 `src/services/workbench.ts`，本机演示在 `src/core/workbench-demo.ts`。真实 API 契约以 `recipes_cooking_v2` 为准。

`npm run build:h5`、`npm run build:weixin`、`npm run build:alipay` 生成三端。默认没有云端口令入口；仅本人开发测试时显式设置 `VITE_PRIVATE_TEST_MODE=true`。构建环境不得注入口令/API Key。电脑离线包从 H5 构建执行 `node scripts/build-desktop.mjs` 得到，不另维护模拟网页。
