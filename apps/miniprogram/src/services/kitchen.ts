import { ref } from 'vue'
import seed from '../../../../data/ingredients/common_ingredients.json'
import { DemoKitchen, type DemoState } from '@/core/demo'
import { WriteJournal, type PendingWrite } from '@/core/journal'
import { request, ApiError } from './request'
import { session, target } from './session'
import type { Ingredient, IngredientBatch, InventoryEvent, Household, StorageLocation, Ready } from '@/types/inventory'

const PENDING = 'ai-fridge-pending-write-v1', DEMO = 'ai-fridge-demo-v1'
function savedPending(): PendingWrite | null { return uni.getStorageSync(PENDING) || null }
export const pending = ref<PendingWrite | null>(savedPending())
export const writing = ref(false)
const journal = new WriteJournal({ get: savedPending, put(item) { uni.setStorageSync(PENDING, item); pending.value = item }, clear() { uni.removeStorageSync(PENDING); pending.value = null } })
let demo: DemoKitchen | undefined
function demoKitchen(): DemoKitchen {
  if (!demo) {
    const ingredients: Ingredient[] = seed.map((i, index) => ({ ...i, id: `demo-ingredient-${index}` }))
    demo = new DemoKitchen(ingredients, uni.getStorageSync(DEMO) as DemoState || undefined)
    demo.seed()
    uni.setStorageSync(DEMO, demo.state)
  }
  return demo
}
export async function read<T>(url: string, data?: Record<string, unknown>): Promise<T> {
  if (session.mode === 'demo') return demoKitchen().read(url, data) as T
  return request<T>({ url, data })
}
async function send<T>(item: PendingWrite): Promise<T> {
  if (writing.value) throw new Error('正在提交，请勿重复点击')
  if (item.target !== target()) throw new Error('请先切回这笔操作原来的环境')
  writing.value = true
  try {
    let result: T
    if (session.mode === 'demo') {
      result = demoKitchen().write(item.path, item.data, item.key) as T
      uni.setStorageSync(DEMO, demoKitchen().state)
    } else {
      result = await request<T>({ url: item.path, method: 'POST', data: item.data, key: item.key })
    }
    if (!result || typeof result !== 'object' || !('id' in result)) throw new ApiError('服务端返回无法确认，请保留原操作重试', 'INVALID_RESPONSE', 502, true)
    journal.finish(item.key)
    return result
  } catch (error) {
    // 网络异常、5xx、幂等冲突保留意图；明确的业务拒绝不产生第二笔操作。
    if (error instanceof ApiError && !error.uncertain && error.status >= 400 && error.status < 500) journal.finish(item.key)
    if (session.mode === 'demo' && !(error instanceof ApiError)) journal.finish(item.key)
    throw error
  } finally { writing.value = false }
}
export function mutate<T>(url: string, data: Record<string, unknown>, label: string): Promise<T> {
  if (writing.value) return Promise.reject(new Error('正在提交，请勿重复点击'))
  return send<T>(journal.begin(target(), url, data, label))
}
export function retryPending(): Promise<unknown> { return send(journal.retry(target())) }
export async function loadKitchen() {
  const revision = session.revision
  const ensureScope = () => { if (session.revision !== revision) throw new Error('环境已切换，请重新读取当前厨房') }
  const home = await read<Household>('/households/default')
  ensureScope()
  const [ingredients, batches, locations] = await Promise.all([
    read<Ingredient[]>('/ingredients'), read<IngredientBatch[]>('/inventory/batches', { household_id: home.id }),
    read<StorageLocation[]>('/storage/locations', { household_id: home.id }),
  ])
  ensureScope()
  return { home, ingredients, batches, locations }
}
export function events(homeId: string): Promise<InventoryEvent[]> { return read('/inventory/events', { household_id: homeId, limit: 500 }) }
export function probe(): Promise<Ready> { return read('/ready') }
export function message(error: unknown): string { return error instanceof Error ? error.message : '操作未完成，请检查连接状态' }
