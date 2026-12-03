import { reactive } from 'vue'
import { normalizeEndpoint } from '@/core/domain'
import { appConfig } from '@/config'

/** 测试口令仅驻留当前进程内存；不写缓存、URL、日志或构建环境。 */
let testToken = ''
export const session = reactive({ mode: 'demo' as 'demo' | 'cloud', endpoint: '', connected: false, revision: 0 })
export function target(): string { return session.mode === 'demo' ? 'demo:v1' : 'cloud:' + session.endpoint }
export function token(): string { return testToken }
export function connectSettings(endpoint: string, value: string): void {
  if (!appConfig.privateTest) throw new Error('当前包仅提供离线演示，未开启私有联调')
  const root = normalizeEndpoint(endpoint)
  if (value.length < 32 || /\s/.test(value)) throw new Error('测试口令至少 32 位且不能有空格或换行')
  testToken = value
  session.endpoint = root; session.mode = 'cloud'; session.connected = false; session.revision++
}
export function useDemo(): void {
  testToken = ''; session.mode = 'demo'; session.endpoint = ''; session.connected = false; session.revision++
}
