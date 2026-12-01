import { request } from './request'
import type { Ingredient, IngredientBatch } from '@/types/inventory'

/** 获取标准食材词典。 */
export function getIngredients(): Promise<Ingredient[]> {
  return request<Ingredient[]>({ url: '/ingredients' })
}

/** 获取家庭下的库存批次，可按食材筛选。 */
export function getBatches(householdId: string, ingredientId?: string): Promise<IngredientBatch[]> {
  return request<IngredientBatch[]>({
    url: '/inventory/batches',
    data: { household_id: householdId, ingredient_id: ingredientId },
  })
}


export interface StorageLocation {
  id: string
  household_id: string
  parent_id?: string | null
  name: string
  storage_type: StorageType
}

/** 获取家庭储存位置。 */
export function getStorageLocations(householdId: string): Promise<StorageLocation[]> {
  return request<StorageLocation[]>({ url: '/storage/locations', data: { household_id: householdId } })
}

/** 创建储存位置；用于首次使用时自动建立冷藏、冷冻和常温区域。 */
export function createStorageLocation(payload: {
  household_id: string
  name: string
  storage_type: StorageType
}): Promise<StorageLocation> {
  return request<StorageLocation>({ url: '/storage/locations', method: 'POST', data: payload })
}


/** 记录库存消耗；传入正数，客户端统一转换为负向库存事件。 */
export function consumeInventoryLot(
  lotId: string,
  payload: { weight_g?: number; count?: number; quantity_unit?: string; note?: string },
): Promise<unknown> {
  return request({
    url: `/inventory/lots/${lotId}/events`,
    method: 'POST',
    data: {
      event_type: 'consume',
      ...(payload.weight_g !== undefined ? { weight_delta_g: -payload.weight_g } : {}),
      ...(payload.count !== undefined ? { count_delta: -payload.count } : {}),
      quantity_unit: payload.quantity_unit,
      source_type: 'manual',
      confidence: 'user_confirmed',
      note: payload.note || '用户确认的手动消耗',
    },
  })
}

/** 记录库存校正；传入正负变化量。 */
export function adjustInventoryLot(
  lotId: string,
  payload: { weight_delta_g?: number; count_delta?: number; quantity_unit?: string; note?: string },
): Promise<unknown> {
  return request({
    url: `/inventory/lots/${lotId}/events`,
    method: 'POST',
    data: {
      event_type: 'adjust',
      ...payload,
      source_type: 'manual',
      confidence: 'user_confirmed',
    },
  })
}
