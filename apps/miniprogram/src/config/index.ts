/** 前端运行配置；开发、模拟器和真机使用不同的 API 地址。 */
const developmentApiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'

export const appConfig = {
  // 微信开发者工具模拟器可访问本机回环地址；真机调试请改成电脑局域网 IP。
  apiBaseUrl: developmentApiBaseUrl,
  requestTimeout: 15000,
}
