import { appConfig } from '@/config'
 
/** 统一网络请求入口，后续微信和支付宝差异在此适配。 */
export function request<T>(options: {
  url: string
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  data?: Record<string, unknown>
}): Promise<T> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: appConfig.apiBaseUrl + options.url,
      method: options.method || 'GET',
      data: options.data,
      timeout: appConfig.requestTimeout,
      success: (response) => {
        if (response.statusCode >= 200 && response.statusCode < 300) {
          resolve(response.data as T)
          return
        }
        reject(new Error(`请求失败（HTTP ${response.statusCode}）`))
      },
      fail: (error) => reject(new Error(error.errMsg || '网络连接失败')),
    })
  })
}
