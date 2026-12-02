import { read, mutate } from './kitchen'
import type { Ingredient, IngredientBatch, BatchInput, ChangeInput, InventoryEvent, StorageLocation } from '@/types/inventory'
/** 全部库存写操作在共享层持久化幂等键；重试统一走待确认操作入口。 */
export const getIngredients = (q = '') => read<Ingredient[]>('/ingredients', { q })
export const getBatches = (householdId: string, ingredientId?: string) => read<IngredientBatch[]>('/inventory/batches', { household_id: householdId, ...(ingredientId ? { ingredient_id: ingredientId } : {}) })
export const getStorageLocations = (householdId: string) => read<StorageLocation[]>('/storage/locations', { household_id: householdId })
export const createBatch = (payload: BatchInput) => mutate<IngredientBatch>('/inventory/batches', { ...payload }, '新增食材批次')
export const consumeInventoryLot = (lotId: string, payload: ChangeInput) => mutate<InventoryEvent>(`/inventory/lots/${lotId}/events`, { ...payload }, '记录食材使用')
export const reverseInventoryEvent = (eventId: string) => mutate<InventoryEvent>(`/inventory/events/${eventId}/reverse`, {}, '撤销使用记录')
