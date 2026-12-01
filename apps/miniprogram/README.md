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
