import { appConfig } from '@/config'
import { session, token } from './session'
export class ApiError extends Error {
  constructor(message: string, public code = 'NETWORK_ERROR', public status = 0, public uncertain = false) { super(message) }
}
export interface RequestOptions { url: string; method?: 'GET' | 'POST' | 'PUT'; data?: Record<string, unknown>; key?: string; root?: boolean; write?: boolean }
const errorText: Record<string, string> = {
  STALE_INVENTORY: '库存已变化，请刷新后重新确认', STALE_FRESHNESS: '新鲜度记录已变化，请刷新后重新确认', LOT_NOT_USABLE: '这批食材需要先检查，不可用于本次操作', FRESHNESS_REVIEW_REQUIRED: '存放位置已变化，请先复核新鲜度记录', COOKING_SESSION_REQUIRED: '请通过整餐记录撤销，不要单独冲正', TEST_ACCESS_DENIED: '测试口令不正确，请重新连接', TEST_ACCESS_NOT_CONFIGURED: '服务端未配置测试口令',
  CLOUDBASE_AUTH_FAILED: '服务端 CloudBase 凭证无效，请在云端检查，不要把 API Key 填入本页面',
  DB_SCHEMA_NOT_INITIALIZED: '数据库未就绪，请核对已部署版本', INSUFFICIENT_STOCK: '库存不足，请刷新后核对用量',
  IDEMPOTENCY_CONFLICT: '防重复标识冲突，请核对这笔操作，不要反复提交',
  UNTRACKED_MEASUREMENT: '本批次没有记录该计量项', ALREADY_REVERSED: '这条记录已经撤销，请刷新',
  UNIT_MISMATCH: '计数单位与库存不同', CLOUDBASE_RATE_LIMITED: '请求被限流，请停止重试并检查额度',
}
/** 统一处理 HTTP 错误；写入的网络/5xx 结果一律标为未知，不自动重试。 */
export function request<T>(options: RequestOptions): Promise<T> {
  if (session.mode !== 'cloud' || !token()) return Promise.reject(new ApiError('请先连接私有测试环境', 'NOT_CONNECTED'))
  const endpoint = session.endpoint, revision = session.revision
  const path = options.root ? options.url : '/api/v1' + options.url
  const method = options.method || 'GET'
  const isWrite = options.write ?? (method !== 'GET')
  return new Promise((resolve, reject) => {
    uni.request({
      url: endpoint + path, method, data: options.data, timeout: appConfig.requestTimeout,
      header: { 'Content-Type': 'application/json', 'X-AI-Fridge-Test-Token': token(), ...(options.key ? { 'Idempotency-Key': options.key } : {}) },
      success(response) {
        if (session.revision !== revision) {
          reject(new ApiError('环境已经切换，请在当前环境重新读取；原写入仍需确认', 'ENVIRONMENT_CHANGED', 0, isWrite)); return
        }
        if (response.statusCode >= 200 && response.statusCode < 300) { resolve(response.data as T); return }
        const result = response.data as { error?: { code?: string }; detail?: unknown }
        const code = result?.error?.code || `HTTP_${response.statusCode}`
        const text = errorText[code] || (response.statusCode === 422 ? '输入格式不符合接口要求，请检查必填项和小数位' : `请求未完成（${code}），请核对连接状态`)
        reject(new ApiError(text, code, response.statusCode, isWrite && (response.statusCode >= 500 || code === 'IDEMPOTENCY_CONFLICT')))
      },
      fail() { reject(new ApiError('网络未返回结果，请核对地址、合法域名和网络；写入可能已生效', 'NETWORK_ERROR', 0, isWrite)) },
    })
  })
}
