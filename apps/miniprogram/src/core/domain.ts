/** 可独立测试的计量规则；以千分位整数校验，避免 0.3 - 0.1 的显示误差。 */
export function amount(value: string, label = '数量'): number | undefined {
  const text = value.trim()
  if (!text) return undefined
  if (!/^\d+(\.\d{1,3})?$/.test(text)) throw new Error(`${label}须为非负数字，最多三位小数`)
  const n = Number(text)
  if (!Number.isFinite(n) || n > 999999999.999) throw new Error(`${label}超出允许范围`)
  return n
}
export function requirePositive(count?: number, weight?: number): void {
  if (!((count ?? 0) > 0 || (weight ?? 0) > 0)) throw new Error('数量和重量至少有一项大于零')
}
export function subtract(current: number | string | null | undefined, used?: number): number | null {
  if (used === undefined) return current == null ? null : Number(current)
  if (current == null) throw new Error('本批次未记录这一计量项，不能扣减')
  const result = Math.round(Number(current) * 1000) - Math.round(used * 1000)
  if (result < 0) throw new Error('使用量不能超过当前库存')
  return result / 1000
}
export function formatAmount(value: number | string | null | undefined, unit: string): string {
  return value == null ? '未记录' : `${Number(value)} ${unit}`
}
export function sumTracked(values: (number | string | null | undefined)[]): number | null {
  if (!values.length || values.some(v => v == null)) return null
  return values.reduce<number>((sum, value) => sum + Math.round(Number(value) * 1000), 0) / 1000
}
/** 日期按购买记录本身展示，避免 UTC 转换导致显示成前一天。 */
export function displayDate(value: string): string { return value.slice(0, 10).replace(/-/g, '.') }
export function today(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
export function purchaseTimestamp(date: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('请选择有效购买日期')
  const d = new Date(`${date}T12:00:00`)
  if (Number.isNaN(d.getTime()) || `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}` !== date) throw new Error('购买日期无效')
  if (date > today()) throw new Error('购买日期不能晚于今天')
  return d.toISOString()
}
/** 只允许用户明确配置的 HTTPS CloudBase 函数地址；拒绝密钥、查询串和数据库网关。 */
export function normalizeEndpoint(input: string): string {
  const clean = input.trim().replace(/\/+$/, '')
  const match = /^https:\/\/([a-z0-9.-]+)((?:\/[a-zA-Z0-9_\-./]*)?)$/.exec(clean)
  if (!match || !match[1].endsWith('.app.tcloudbase.com') || match[2].includes('..')) throw new Error('请填写 CloudBase HTTP 网关的 HTTPS 函数地址，不带查询参数')
  if (clean.endsWith('/api/v1')) throw new Error('地址不要包含 /api/v1，请填写函数入口地址')
  return clean
}
export function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']'
  if (value && typeof value === 'object') return '{' + Object.keys(value).sort().filter(k => (value as Record<string, unknown>)[k] !== undefined).map(k => JSON.stringify(k)+':'+canonical((value as Record<string, unknown>)[k])).join(',') + '}'
  return JSON.stringify(value)
}
let sequence = 0
/** 业务去重标识不是密码；生成后必须持久化并复用，不能在重试时重新生成。 */
export function operationKey(): string { return `ui-${Date.now().toString(36)}-${(++sequence).toString(36)}-${Math.random().toString(36).slice(2,14)}-${Math.random().toString(36).slice(2,14)}` }
export const storageLabels: Record<string, string> = { fridge: '冷藏', freezer: '冷冻', pantry: '常温', other: '其他' }
export const eventLabels: Record<string, string> = { purchase: '购入', consume: '使用', discard: '丢弃', adjust: '校正', reverse: '已撤销 / 冲正' }
