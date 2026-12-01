/** 库存领域类型；字段名使用英文，注释和界面文案使用中文。 */
export interface Ingredient {
  id: string
  canonical_name: string
  category: string
  default_unit: string
  countable: boolean
  density_g_per_unit?: number | null
}

export interface InventoryLot {
  id: string
  storage_location_id?: string | null
  current_weight_g?: number | null
  current_count?: number | null
  quantity_unit?: string | null
  version: number
}

export interface IngredientBatch {
  id: string
  household_id: string
  ingredient_id: string
  purchased_at: string
  source_type: string
  initial_weight_g?: number | null
  initial_count?: number | null
  lots: InventoryLot[]
}

export type StorageType = 'fridge' | 'freezer' | 'pantry' | 'other'
