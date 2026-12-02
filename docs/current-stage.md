# 当前开发阶段：V0.1 可视化库存闭环

更新日期：2026-12-02。本文件优先于较早的部署探索记录。

## 云端后端已经验收的部分

用户已在 CloudBase 控制台实际验证 bf99d5d 后端：就绪检查、69 种食材、标准词及别名搜索、同食材不同批次、消耗、冲正、重复冲正及四条流水对账。见 [验收记录](cloud-core-acceptance.md)。数据库是 CloudBase 微型共享 PostgreSQL，经 HTTPS RPC 接入，不是 PG_HOST TCP 直连。不要恢复历史文档中的直连地址，不要重复初始化或重置密码。

## 本阶段代码

前端目录 apps/miniprogram。uni-app、Vue 3、TypeScript 同时编译微信和支付宝，并提供 H5 界面检查。新增记录页和测试环境设置页，完善首页、入库、库存、批次详情、实际使用量确认。

默认演示完全本地；私有联调入口必须用构建开关显式启用。测试口令只在内存使用，绝不嵌入构建包。CloudBase 服务端 API Key 绝不能输入客户端。正式登录和用户隔离尚未实现，不对公众开放。

数量/重量不互相猜测；空白不伪装成零；同种食材不合批。写操作在发出前保存非敏感请求意图，失败时复用原 key 和正文。新鲜度评分、OCR、家庭协作仍后置。

## 验证证据与待办

以对应提交的 GitHub Actions 结果为准，不能仅根据文件存在宣称通过。工作流含类型检查、计量与网络错误测试、跨端编译、H5 浏览器点击式入库/消耗/撤销和截图。CI 演示模式不访问用户 CloudBase。

待用户环境验证：微信/支付宝开发者工具渲染和真机；外部 HTTPS 函数路由和平台合法域名；用已有测试口令完成可视化云端写入。控制台 /ready 成功不能替代上述验证。

本阶段没有更改 backend、SQL、数据库配置、云函数环境变量或任何云端资源规格。预算仍为严格 0 元。

## 开发文档

- [私有界面联调与导入说明](frontend-private-testing.md)
- [已验证的云端库存流程](cloud-core-acceptance.md)
- [视觉规范](ui-design.md)
- [CloudBase HTTP 后端设置](cloudbase-http-setup.md)

## English

The core CloudBase backend was manually accepted by the user. This stage implements the shared mini-program UI and a clearly isolated local demo. CI validation and device/live-cloud acceptance are separate. Never embed API keys or private test tokens in distributed builds; production authentication is still pending.
