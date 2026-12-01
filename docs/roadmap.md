# 开发路线图（Roadmap）

## V0.1：库存基础版

- [x] FastAPI 后端基础结构
- [x] 家庭、食材、批次和储存位置模型
- [x] 批次拆分为多个库存单元
- [x] 库存事件和冲正接口
- [x] 幂等键基础支持
- [x] 初始 API 测试代码
- [ ] 完成数据库迁移验证
- [ ] 用户认证与家庭成员授权
- [ ] 小票 OCR 和入库确认流程
- [ ] 有来源的食材储存规则库
- [ ] 新鲜度规则 API
- [x] uni-app + Vue 3 + TypeScript 前端工程骨架
- [x] 首页、库存列表、批次详情基础页面
- [x] 默认家庭单人开发入口（仅本地演示）
- [x] 手动添加食材和创建独立批次页面
- [x] 冷藏、冷冻、常温储存位置自动建立
- [x] 首批 69 种常见食材标准词典与别名
- [x] 食材词典幂等导入脚本
- [ ] 微信、支付宝真机编译与联调
- [ ] 在 CI 中运行并验证测试

## UI 设计方向（已确定）
- [x] 白色清爽背景 + 手绘便签风
- [x] 低饱和绿色为主色，橙色用于临期提醒
- [x] 中文界面优先，英文辅助标签
- [x] 微信、支付宝共享设计规范
- [x] 详细规范见 [界面设计规范](ui-design.md)

## 云端部署准备
- [x] 确定 CloudBase PostgreSQL + HTTP 云函数架构
- [x] 增加 SCF Web 函数启动脚本（9000 端口）
- [x] 增加 CloudBase 部署和免费额度安全指南
- [ ] 创建免费环境并验证账号资格
- [ ] 配置 PostgreSQL 连接和数据库迁移
- [ ] 部署 HTTP 云函数并验证 HTTPS API

## V0.2：虚拟冰箱与采购导入

- 虚拟冰箱界面
- 自定义储存位置
- 临期提醒
- 购物平台订单截图适配
- 小票识别体验优化

## V0.3：烹饪与菜谱

- 烹饪会话
- 实际食材消耗交互
- 菜谱推荐
- 按批次分配消耗
- 家庭成员协作

## English

V0.1 prioritizes reliable inventory primitives and household authorization. V0.2 adds the virtual fridge and shopping imports. V0.3 adds cooking sessions and recipe recommendations.
