# 前端云端接线与统一图标 v3

更新日期：2026-12-04。开发分支 `feat/frontend-cloud-v3`，后端契约基线 `d1810d9` / `recipes_cooking_v2`。主分支和用户云端资源不由本次前端构建自动修改。

## 已实现的界面

同一个 uni-app / Vue3 / TypeScript 工程生成微信、支付宝、H5 与可双击的电脑演示文件，禁止再用独立 HTML 演示冒充小程序接线。

- 首页只有推荐、关注库存和功能入口，无选料复选框。
- 「吃什么」内有自动推荐、自己选食材；11 个浏览大类、33 个细类、名称与别名搜索。先选种类，需要时展开指定批次。筛选不清空已选内容；指定批次不同时把整个种类传给后端。
- 库存按采购批次展示，数量与克重独立，不将词典密度当成实测重量。可编辑该库存单元的新鲜度参考、确认实际消耗及整餐撤销。
- 自定义储存位置从后端加载，父分区包含下级库存，支持新增顶层冰箱/储物空间、子分区，以及入库时选位置。没有位置的库存有单独入口。
- 云端位置改名、排序、移动和删除接口尚未实现；本轮不隐藏这个缺口，不以本地修改冒充云端已保存。离线旧原型支持更多布局操作，不代表本版已接通。

## 视觉与素材

沿用方案 B 的白底、深灰绿细描边、浅绿色笔刷与便签，保留原方案猫咪和冰箱素材。105 个食材图标和 21 个操作图标统一尺寸、描边和色调，形态与名称共同区分相似食材，不混用 emoji。图标不用于食品鉴定。

SVG 源文件在 scripts/food-icons.mjs、scripts/ui-icons.mjs；构建时生成本地 PNG 与映射表，微信/支付宝无需外部 SVG 地址。所有图标以 `ArtIcon` 共用组件显示。运行 `npm run icons` 需要 Python3 + cairosvg。素材源于本项目已提供的图形，不复制系统字体文件。

演示词典 105 种；云端读取真实词典（当前用户环境 69 种），不偷偷把演示新增品种写入数据库。菜谱仍为 24 道开发模板，不代表来源审核/营养审核或菜谱扩容已经完成。

## 接口接线

私有测试构建显式设置 `VITE_PRIVATE_TEST_MODE=true` 后才显示连接入口。用户自己填写可访问 /health/build 的 HTTPS 函数入口和测试口令。仅允许 CloudBase app.tcloudbase.com 函数地址，不接受数据库网关、查询串和 /api/v1 尾缀。

- 读取 `/health/build`、`/api/v1/households`（只接受恰好一个现有厨房，不自动创建）、`/inventory/snapshot`、`/storage/locations`。
- 推荐使用只读 POST `/recipes/recommendations`，校验 `freshness_source=server_snapshot` 和 `read_only=true`。
- PUT `/inventory/lots/{id}/freshness` 使用新鲜度版本，不混用库存版本。
- POST `/inventory/batches` 与 `/storage/locations`；后者的旧接口不支持幂等，因此未知结果不允许盲目重试，必须先读取位置核对。
- POST `/cooking-sessions/confirm` 一次提交实际用量；POST `/cooking-sessions/{id}/reverse` 整餐撤销；历史读取 cooking-sessions 与 inventory/events。
- 推荐和浏览不扣库存。实际确认页默认空白，用户可明确填入建议值再修改，不能悄悄套用。

所有写入先存意图，再发送；超时/网络断开/5xx 保留原路径、正文、目标环境、幂等键。重试不新造 key。明确的库存/版本冲突显示拒绝，不显示成功。数据与事件均从实际响应核对。

## 凭证与网络

CloudBase API Key、数据库密码、腾讯云密钥绝不进入前端。开发测试口令只驻留内存，不写 URL、缓存或日志。待确认记录不包含口令。重新打开私有包需重新输入口令；切回演示会清除内存口令。关闭 uniStatistics，不隐式向第三方上报。

默认可双击 HTML 不开放联网入口；本机演示和真实云端使用不同数据适配器。云端失败不回退为模拟成功。H5 跨域、两个小程序平台的合法域名/AppID 与真机行为需要独立验证。

## 验证边界

本轮本地类型检查与 68 项逻辑/接口契约测试通过；容器中同源内联 H5 执行了 11 项交互检查。容器禁止浏览器网络与 file 导航，因此真实 HTTP 刷新持久化和云端接口替身的浏览器测试安排在 GitHub CI，不能把本地 setContent 模式算作网络验收。

GitHub CI 重新执行类型检查、单元测试、三端构建以及 14 项浏览器用例（含接口替身与刷新）。具体结论以对应 workflow、browser-results.json、BUILD_INFO 为准，不预先宣称成功。不会使用用户密钥，不连接用户 CloudBase。

依赖版本沿用已验证的编译器锁定版本，历史依赖审计存在告警；CI 必须保留新审计报告而不是静默忽略，不运行 audit fix --force 升级破坏编译器。当前不作为安全审计通过的公开上线版。后续依赖升级需要专门验证，不让用户为此修改数据库。

## 交付方式

先运行 npm ci（已锁定依赖），Python 安装 cairosvg，npm run icons，再 typecheck/test/build。根目录 `apps/miniprogram`。

电脑演示：使用 `VITE_PRIVATE_TEST_MODE=false npm run build:h5` 后执行 `node scripts/build-desktop.mjs dist/ai-fridge-desktop.html`。文件直接包含同一 H5 构建的代码、样式与素材；无外部字体。浏览器禁用存储时明确提示仅会话保留。

私有小程序：解压编译包到独立目录，导入各自开发者工具；不是云函数 ZIP，不要上传到 CloudBase。默认进入演示，手动连接才会读取/操作云端。没有 AppID 的真机或云功能能力不能只靠编译成功保证。
