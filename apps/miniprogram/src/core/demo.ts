import { canonical, operationKey, requirePositive, subtract, today } from './domain'
import type { Ingredient, IngredientBatch, InventoryEvent, StorageLocation, Household, BatchInput, ChangeInput } from '../types/inventory'
export interface DemoState { schema: 1; household: Household; batches: IngredientBatch[]; events: InventoryEvent[]; receipts: Record<string, { fingerprint: string; result: unknown }> }
const copy = <T>(v: T): T => JSON.parse(JSON.stringify(v))
const number = (v: number | string | null | undefined): number | null => v == null ? null : Number(v)
/** 仅用于明确标注的演示模式，绝不向云端发送 demo ID。 */
export class DemoKitchen {
  state: DemoState
  locations: StorageLocation[]
  constructor(public ingredients: Ingredient[], previous?: DemoState) {
    this.state = previous?.schema === 1 ? copy(previous) : { schema: 1, household: { id: 'demo-home', name: '演示厨房', created_at: new Date().toISOString() }, batches: [], events: [], receipts: {} }
    this.locations = [
      { id: 'demo-fridge', household_id: 'demo-home', name: '冷藏室', storage_type: 'fridge' },
      { id: 'demo-freezer', household_id: 'demo-home', name: '冷冻室', storage_type: 'freezer' },
      { id: 'demo-pantry', household_id: 'demo-home', name: '常温储藏', storage_type: 'pantry' },
    ]
  }
  read(path: string, data: Record<string, unknown> = {}): unknown {
    if (path === '/households/default') return copy(this.state.household)
    if (path === '/ready') return { status: 'ok', backend: 'demo', ingredient_count: this.ingredients.length, mode: 'demo', schema_version: 'demo_v1' }
    if (path === '/ingredients') {
      const q = String(data.q || '').trim().toLowerCase()
      return copy(this.ingredients.filter(i => !q || [i.canonical_name, ...(i.aliases || [])].some(n => n.toLowerCase().includes(q))))
    }
    if (path === '/storage/locations') return copy(this.locations)
    if (path === '/inventory/batches') return copy(this.state.batches.filter(b => !data.ingredient_id || b.ingredient_id === data.ingredient_id).sort((a,b) => a.purchased_at.localeCompare(b.purchased_at)))
    if (path === '/inventory/events') return copy([...this.state.events].reverse().slice(0, Number(data.limit || 500)))
    throw new Error('演示模式不支持此操作')
  }
  write(path: string, data: Record<string, unknown>, key: string): unknown {
    const fingerprint = canonical({ path, data })
    const old = this.state.receipts[key]
    if (old) {
      if (old.fingerprint !== fingerprint) throw new Error('防重复标识与原请求不一致')
      return copy(old.result)
    }
    const draft = copy(this.state)
    const now = new Date().toISOString()
    let result: unknown
    if (path === '/inventory/batches') {
      const p = data as unknown as BatchInput
      if (p.household_id !== draft.household.id || !this.ingredients.some(i => i.id === p.ingredient_id)) throw new Error('食材或厨房不存在')
      requirePositive(p.initial_count, p.initial_weight_g)
      if ((p.initial_count ?? 0) < 0 || (p.initial_weight_g ?? 0) < 0) throw new Error('库存不能为负数')
      const id = 'demo-batch-' + operationKey(), lotId = 'demo-lot-' + operationKey()
      const location = this.locations.find(l => l.id === p.storage_location_id)
      const b: IngredientBatch = { ...p, id, initial_count: p.initial_count ?? null, initial_weight_g: p.initial_weight_g ?? null,
        lots: [{ id: lotId, batch_id: id, version: 1, current_count: p.initial_count ?? null, current_weight_g: p.initial_weight_g ?? null,
          quantity_unit: p.quantity_unit || null, storage_location_id: location?.id || null, storage_name: location?.name || null, storage_type: location?.storage_type || null, updated_at: now }] }
      draft.batches.push(b)
      draft.events.push({ id: 'demo-event-' + operationKey(), batch_id: id, inventory_lot_id: lotId, household_id: draft.household.id,
        event_type: 'purchase', count_delta: p.initial_count ?? null, weight_delta_g: p.initial_weight_g ?? null, quantity_unit: p.quantity_unit || null,
        created_at: now, reversed_event_id: null, note: '演示：本批次初始入库' })
      result = b
    } else {
      const eventMatch = /^\/inventory\/lots\/([^/]+)\/events$/.exec(path)
      const reverseMatch = /^\/inventory\/events\/([^/]+)\/reverse$/.exec(path)
      const original = reverseMatch ? draft.events.find(e => e.id === reverseMatch[1]) : undefined
      if (reverseMatch && (!original || !['consume','discard','adjust'].includes(original.event_type))) throw new Error('此记录不能撤销')
      if (original && draft.events.some(e => e.reversed_event_id === original.id)) throw new Error('这条记录已经撤销')
      const lotId = original?.inventory_lot_id || eventMatch?.[1]
      const batch = draft.batches.find(b => b.lots.some(l => l.id === lotId))
      const lot = batch?.lots.find(l => l.id === lotId)
      if (!batch || !lot) throw new Error('库存单元不存在')
      const p = data as unknown as ChangeInput
      const cd = original ? (original.count_delta == null ? undefined : -Number(original.count_delta)) : p.count_delta
      const wd = original ? (original.weight_delta_g == null ? undefined : -Number(original.weight_delta_g)) : p.weight_delta_g
      if (!original && (p.event_type !== 'consume' || (cd ?? 0) > 0 || (wd ?? 0) > 0 || (!cd && !wd))) throw new Error('请填写有效的消耗量')
      lot.current_count = subtract(lot.current_count, cd == null ? undefined : -cd)
      lot.current_weight_g = subtract(lot.current_weight_g, wd == null ? undefined : -wd)
      lot.version++; lot.updated_at = now
      const event: InventoryEvent = { id: 'demo-event-' + operationKey(), batch_id: batch.id, inventory_lot_id: lot.id, household_id: draft.household.id,
        event_type: original ? 'reverse' : 'consume', count_delta: cd ?? null, weight_delta_g: wd ?? null, quantity_unit: lot.quantity_unit,
        created_at: now, reversed_event_id: original?.id || null, confidence: p.confidence || 'user_confirmed', note: original ? '演示：撤销使用记录' : p.note }
      draft.events.push(event); result = event
    }
    draft.receipts[key] = { fingerprint, result: copy(result) }
    this.state = draft
    return copy(result)
  }
  seed(): void {
    if (this.state.batches.length) return
    const choose = (name: string) => this.ingredients.find(i => i.canonical_name === name)
    for (const [name, count, weight, location] of [['西红柿',5,750,'demo-fridge'],['西红柿',3,450,'demo-fridge'],['鸡蛋',8,null,'demo-fridge'],['香菜',null,80,'demo-fridge']] as const) {
      const ingredient = choose(name)
      if (!ingredient) continue
      this.write('/inventory/batches', { household_id:'demo-home', ingredient_id:ingredient.id, purchased_at:today()+'T12:00:00+08:00',
        source_type:'manual', ...(count == null ? {} : {initial_count:count}), ...(weight == null ? {} : {initial_weight_g:weight}),
        quantity_unit:ingredient.default_unit, count_confidence:'user_confirmed', weight_confidence:'estimated', storage_location_id:location }, 'seed-' + operationKey())
    }
  }
}
