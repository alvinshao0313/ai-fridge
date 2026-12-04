# 前端云端接线与统一图标 v3

更新日期：2026-12-04。交付分支 `feat/frontend-cloud-v3-ready`，从 `feat/frontend-cloud-v3` 的 `739f6be` 整合基线继续。已验证的代码提交 `cb6c4f06dbe64211c9d3a1f7d62a5ee16322708a`；后端契约基线 `d1810d9` / `recipes_cooking_v2`。本次不合并 main，不自动修改用户云端资源。

## 已实现的界面

同一个 uni-app / Vue3 / TypeScript 工程生成微信、支付宝、H5 与可双击的电脑演示文件，不再用另一套 HTML 业务代码替代小程序接线。

- 首页只有推荐、关注库存和功能入口，无选料复选框。
- 「吃什么」内有自动推荐、自己选食材；11 个浏览大类、33 个细类、名称与别名搜索。先选种类，需要时展开指定批次。筛选不清空已选内容；指定批次不同时把整个种类传给后端。
- 库存按采购批次展示，数量与克重独立，不将词典密度当成实测重量。可编辑该库存单元的新鲜度参考、确认实际消耗及整餐撤销。
- 自定义储存位置从后端加载，父分区包含下级库存，支持新增顶层冰箱/储物空间、子分区，以及入库时选位置。没有位置的库存有单独入口。
- 云端位置改名、排序、移动和删除接口尚未实现；本轮不隐藏这个缺口，不以本地修改冒充云端已保存。离线旧原型支持更多布局操作，不代表本版已接通。

## 视觉与素材

沿用方案 B 的白底、深灰绿细描边、浅绿色笔刷与便签，保留原方案猫咪和冰箱素材。105 个食材图标和 21 个操作图标统一尺寸、描边和色调，形态与名称共同区分相似食材，不混用 emoji。图标不用于食品鉴定。

图标源定义在 scripts/food-icons.mjs、scripts/ui-icons.mjs；构建时生成本地 SVG、PNG 与映射表，微信/支付宝使用本地 PNG。所有图标以 ArtIcon 共用组件显示。生成图标需要 Python3 + cairosvg。素材源于本项目已提供图形，不复制系统字体文件。

演示词典 105 种；云端读取真实词典（当前用户环境 69 种），不偷偷把演示新增品种写入数据库。菜谱仍为 24 道开发模板，不代表来源审核、营养审核或菜谱扩容已经完成。

## 接口接线

私有测试构建显式设置 VITE_PRIVATE_TEST_MODE=true 后才显示连接入口。用户自己填写可访问 /health/build 的 HTTPS 函数入口和测试口令。只接受项目允许的 CloudBase 函数地址，不使用数据库网关地址，不猜测 HTTP 路由。

- 读取 /health/build、/api/v1/households（只接受恰好一个现有厨房，不自动创建）、/inventory/snapshot、/storage/locations。
- 推荐使用只读 POST /recipes/recommendations，校验 freshness_source=server_snapshot 和 read_only=true。
- PUT /inventory/lots/{id}/freshness 使用新鲜度版本，不混用库存版本。
- POST /inventory/batches 与 /storage/locations；后者的旧接口不支持幂等，未知结果不允许盲目重试，必须先读取位置核对。
- POST /cooking-sessions/confirm 一次提交实际用量；POST /cooking-sessions/{id}/reverse 整餐撤销；历史读取 cooking-sessions 与 inventory/events。
- 推荐和浏览不扣库存。实际确认页默认空白，用户可明确填入建议值再修改，不能悄悄套用。

所有写入先存意图，再发送；超时、网络断开及 5xx 保留原路径、正文、目标环境与幂等键。重试不新造 key。明确的库存/版本冲突显示拒绝，不显示成功。

## 凭证与网络

CloudBase API Key、数据库密码、腾讯云密钥绝不进入前端。开发测试口令只驻留内存，不写 URL、缓存或日志。待确认记录不包含口令。重新打开私有包需重新输入口令；切回演示会清除内存口令。关闭 uniStatistics，不隐式向第三方上报。

默认可双击 HTML 不开放联网入口；本机演示和真实云端使用不同适配器。云端失败不回退为模拟成功。H5 跨域、小程序合法域名、AppID 与真机行为需要独立验证。

## 实际验证结果

对应 GitHub Actions 运行 47254184039（2026-12-04），已完成并成功：

- TypeScript/Vue 类型检查通过。
- 68 项逻辑与请求契约测试通过，0 失败。
- 微信、支付宝、H5 三端构建全部通过。
- 14 项 Chromium 浏览器测试通过，0 失败、0 跳过、0 不稳定重试；覆盖刷新持久化、105 图标加载、手机/中屏/桌面、选料、指定批次、分区、入库、新鲜度、实际用量与整餐撤销。
- 其中 2 项云端适配器浏览器用例使用 HTTP 测试替身，检查 URL、口令不落盘、只读推荐与失败隔离；不是连接用户 CloudBase 的验收。
- 下载到工作容器的完整构建 artifact SHA256：6ad492c094122e5fb32a30da0b3d3bcfc7744ffb95513d2ebc0ee162e3155aae。已核对三端包内 AI_FRIDGE_BUILD.json 和代码中的提交号。
- 另以实际交付的离线 HTML 做内联浏览器复查：11 项交互通过；刷新持久化在该容器不透明来源模式跳过，已由上述 CI 的真实 HTTP 来源测试覆盖。这不等于各用户浏览器 file:// 存储行为完全相同。

构建 artifact：frontend-v3-cb6c4f06dbe64211c9d3a1f7d62a5ee16322708a（ID 15803825792）。代码与需求总览、路线图、变更记录和本指南同分支维护。

本次依赖审计仍有 53 项告警（10 低、16 中、25 高、2 严重），完整报告随 artifact 保存。没有把构建成功当作安全审核通过，也没有使用强制升级隐藏风险。当前交付用于离线演示与受控开发测试，不可公开发布或承载真实个人数据；真实 UI→CloudBase 端到端和微信/支付宝真机尚未验证。

## 交付方式

源码工作目录为 apps/miniprogram。先 npm ci，安装 Python cairosvg 后运行 icons/typecheck/test/build；依赖已锁定。

电脑演示使用 VITE_PRIVATE_TEST_MODE=false 编译 H5，再运行 scripts/build-desktop.mjs。单 HTML 直接包含同一 H5 构建的代码、样式与图标，不依赖外部字体、CDN 或用户口令。浏览器禁用存储时明确提示仅会话保留。

小程序包解压到独立目录后导入对应开发者工具，默认进入演示；不是云函数 ZIP，不要上传到 CloudBase。正式连接与发布前仍须处理依赖风险、权限和真实设备验收。用户现有数据库、云函数与五项环境变量保持不变。

验证工作流：https://github.com/alvinshao0313/ai-fridge/actions/runs/47254184039
