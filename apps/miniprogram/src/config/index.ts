/** 前端运行配置；发布前通过环境配置替换 API 地址。 */
export const appConfig = {
  // 本地开发可使用电脑局域网 IP；真机不能使用 localhost。
  apiBaseUrl: 'http://127.0.0.1:8000/api/v1',
  requestTimeout: 15000,
}
