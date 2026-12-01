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
