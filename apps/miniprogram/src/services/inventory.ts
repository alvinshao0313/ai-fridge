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
