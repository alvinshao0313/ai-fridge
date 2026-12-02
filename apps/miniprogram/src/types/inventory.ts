/** API 领域类型。null 表示未记录，不等于零库存。 */
export type Measurement = number | string | null
export type StorageType = 'fridge' | 'freezer' | 'pantry' | 'other'
export type Confidence = 'measured' | 'estimated' | 'user_confirmed' | 'imported'
export interface Household { id: string; name: string; created_at: string }
export interface Ingredient {
  id: string; canonical_name: string; category: string; default_unit: string; countable: boolean
  density_g_per_unit?: Measurement; aliases?: string[]
}
export interface StorageLocation { id: string; household_id: string; name: string; storage_type: StorageType; parent_id?: string | null }
export interface InventoryLot {
  id: string; batch_id: string; current_weight_g: Measurement; current_count: Measurement
  quantity_unit: string | null; version: number; storage_location_id: string | null
  storage_name?: string | null; storage_type?: StorageType | null; updated_at?: string
}
export interface IngredientBatch {
  id: string; household_id: string; ingredient_id: string; purchased_at: string; source_type: string
  initial_weight_g: Measurement; initial_count: Measurement; quantity_unit?: string | null
  count_confidence?: Confidence | null; weight_confidence?: Confidence | null; lots: InventoryLot[]
}
export interface InventoryEvent {
  id: string; batch_id: string; inventory_lot_id: string; household_id: string
  event_type: string; count_delta: Measurement; weight_delta_g: Measurement; quantity_unit: string | null
  created_at: string; confidence?: Confidence; note?: string; reversed_event_id: string | null
}
export interface BatchInput {
  household_id: string; ingredient_id: string; purchased_at: string; source_type: string
  initial_count?: number; initial_weight_g?: number; quantity_unit?: string
  count_confidence?: Confidence; weight_confidence?: Confidence; storage_location_id?: string
}
export interface ChangeInput {
  event_type: 'consume' | 'discard' | 'adjust'; count_delta?: number; weight_delta_g?: number
  quantity_unit?: string; confidence: Confidence; source_type: string; note?: string
}
export interface Ready { status: string; backend: string; ingredient_count: number; mode: string; schema_version: string }
