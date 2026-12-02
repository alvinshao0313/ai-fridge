# V0.1 小程序界面联调（中文优先）

本阶段不改变数据库、RPC 或后端部署。保留已验收的 CloudBase HTTP 后端 `bf99d5d`。

## 两种模式

默认进入**演示厨房**：使用已有的 69 种标准食材与别名，在本机创建模拟批次和流水；不会连接或修改云端。页面一直显示演示标识。支持选择食材、独立入库、批次详情、数量/重量独立扣减、撤销和记录查询。

**私有联调构建**通过 `VITE_PRIVATE_TEST_MODE=true` 显式开放连接页。仅限开发者本人在模拟器中使用，不发布、不分享。普通构建关闭口令入口。

连接页填写 CloudBase HTTP 网关为 `ai-fridge-api` 绑定的实际 HTTPS 函数入口，以及现有的 AI_FRIDGE_TEST_TOKEN。测试口令只存内存，页面刷新/进程重启后需重新输入；不写入包、缓存、URL 或日志。这是把控制台测试转成私有可视化测试，不是正式小程序登录。

绝不能将 CLOUDBASE_API_KEY、PG_PASSWORD、腾讯云密钥或测试口令作为 VITE_* 构建变量；禁止把测试口令分发给普通用户。

## 不需要本地源码：导入预编译包

GitHub Actions 的“小程序双端构建与界面测试”成功后，下载对应 artifact，解开外层 ZIP。

- `ai-fridge-weixin-private-test.zip`：解压为独立目录，在微信开发者工具中导入。尚无正式 AppID 时先尝试工具提供的测试/游客入口；能否联网和真机预览以工具权限为准。不包含真实 AppID。
- `ai-fridge-alipay-private-test.zip`：解压后导入支付宝小程序开发者工具；实际预览、上传仍需要对应平台账号及应用资格。
- 两端先使用“演示厨房”，不用任何云端密钥或数据库改动。编译通过不等于已经真机验收。

端口/合法域名请按平台要求配置；不要为了测试购买域名、升级云资源或关闭服务器鉴权。

## 云端联调前唯一缺少的信息

控制台内测成功，不代表外部 HTTPS 路由已经配置。需要确认：
`https://<环境默认域名>/<实际函数路由>/health/build` 能返回后端 commit。
不要猜路径，不要将数据库的 `.api.tcloudbasegateway.com` 当作 FastAPI 入口。
本版本连接页限制为 HTTPS 的 `.app.tcloudbase.com` 域名；如未来使用自有域名，需审查后显式扩展允许范围。

在连接页填写根入口（不包括 `/health/build` 或 `/api/v1`），输入你自己的测试口令，点击连接。只检查版本和 `/api/v1/ready`。成功后再进入库存；失败不会自动伪装成演示数据。
H5 还受浏览器 CORS 约束，默认使用本机 `http://localhost:5173` 开发；必要时核对后端允许的来源，不使用 `*` 加凭据。

## 用户可点击的闭环

选择标准食材 → 输入数量/重量和购买日期 → 新建独立批次 → 查看批次 → 记录实际使用量 → 查询记录 → 确认撤销。

空白计量项是未记录，不是零。0 必须显示。参考单件克重不自动算作实测重量。快捷重量比例标为估算，不自动换算数量。储存位置只选择已有位置，不自动创建；未指定位置正常显示。新鲜度规则、OCR、家庭多人协作本阶段不扩展。

所有批次、消耗、冲正写入先持久化非敏感的请求意图与 Idempotency-Key，再发送一次请求。重复点击阻止第二笔提交；超时或 5xx 结果未知时保留原请求，用户在“记录”页按原 key、原参数重试。不能通过换 key“解决”未知结果。明确的 4xx 拒绝后可修改输入。待确认请求不会跨环境重发。

待确认记录只包含操作信息，不含口令。退出再进入需恢复原云端连接再重试。不要随意清理应用数据来规避待确认提示。

## 验证与边界

CI 运行类型检查、纯逻辑测试、网络错误模拟、演示库存闭环、微信/支付宝编译、H5 浏览器点击测试与截图。测试不访问你的 CloudBase 环境，不消耗你的云数据库配额。CI 绿色仍不等于你设备上的真机测试通过。
本次部署不变更后端或云端环境变量。正式公开发布前必须实现平台登录与用户授权，移除开发口令流程。

## 本地开发（可选）

```sh
cd apps/miniprogram
npm ci
npm test
npm run typecheck
npm run dev:h5
npm run build:weixin
npm run build:alipay
```

首次尚无锁文件时用 npm install；构建 artifact 保留实际锁文件。DCloud 系列主依赖保持相同版本，不使用混合 latest 标签。

## English

This is a private, single-user integration build. Demo mode uses local simulated data only. The CloudBase database and backend are unchanged. Private connection settings accept a validated HTTPS function endpoint and an in-memory test token, never the server-side CloudBase API Key. Do not distribute private builds or embed secrets. Tests cover measurements, idempotent retries, demo inventory flows and cross-platform compilation; device and live-cloud verification remain separate.

## 参考

- https://uniapp.dcloud.net.cn/quickstart-cli
- https://uniapp.dcloud.net.cn/api/request/request
- https://gitee.com/dcloud/uni-preset-vue/blob/vite/package.json
