<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getDefaultHousehold } from '@/services/household'
import {
  createBatch, createIngredient, createStorageLocation, getIngredients, getStorageLocations,
} from '@/services/inventory'
import type { Ingredient, StorageType } from '@/types/inventory'

const loading = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const keyword = ref('')
const ingredients = ref<Ingredient[]>([])
const selectedIngredientId = ref('')
const householdId = ref('')
const countValue = ref('')
const weightValue = ref('')
const unit = ref('个')
const category = ref('vegetable')
const countable = ref(true)
const densityValue = ref('')
const purchaseDate = ref(new Date().toISOString().slice(0, 10))
const storageType = ref<StorageType>('fridge')

const selectedIngredient = computed(() => ingredients.value.find(item => item.id === selectedIngredientId.value))
const filteredIngredients = computed(() => ingredients.value.filter(item => item.canonical_name.includes(keyword.value.trim())).slice(0, 8))
const categories = [
  { label: '蔬菜', value: 'vegetable' }, { label: '水果', value: 'fruit' },
  { label: '肉类', value: 'meat' }, { label: '蛋奶', value: 'dairy_egg' },
  { label: '水产', value: 'seafood' }, { label: '主食', value: 'staple' },
  { label: '调味', value: 'seasoning' }, { label: '其他', value: 'other' },
]

async function loadData() {
  loading.value = true
  try {
    const [household, list] = await Promise.all([getDefaultHousehold(), getIngredients()])
    householdId.value = household.id
    ingredients.value = list
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '初始化失败'
  } finally {
    loading.value = false
  }
}

function selectIngredient(item: Ingredient) {
  selectedIngredientId.value = item.id
  keyword.value = item.canonical_name
  unit.value = item.default_unit || (item.countable ? '个' : 'g')
  countable.value = item.countable
  category.value = item.category
  densityValue.value = item.density_g_per_unit ? String(item.density_g_per_unit) : ''
}

async function ensureIngredient(): Promise<Ingredient> {
  if (selectedIngredient.value) return selectedIngredient.value
  const name = keyword.value.trim()
  if (!name) throw new Error('请先输入或选择食材名称')
  const existing = ingredients.value.find(item => item.canonical_name === name)
  if (existing) return existing
  const created = await createIngredient({
    canonical_name: name, category: category.value,
    default_unit: countable.value ? unit.value : 'g',
    countable: countable.value,
    ...(densityValue.value ? { density_g_per_unit: Number(densityValue.value) } : {}),
  })
  ingredients.value = [...ingredients.value, created]
  selectedIngredientId.value = created.id
  return created
}

async function ensureStorageLocation(): Promise<string> {
  const locations = await getStorageLocations(householdId.value)
  const names: Record<StorageType, string> = {
    fridge: '冷藏室', freezer: '冷冻室', pantry: '常温储藏',
    other: '其他储存区',
  }
  const existing = locations.find(item => item.storage_type === storageType.value && item.name === names[storageType.value])
  if (existing) return existing.id
  const created = await createStorageLocation({
    household_id: householdId.value,
    name: names[storageType.value],
    storage_type: storageType.value,
  })
  return created.id
}

async function saveBatch() {
  if (saving.value) return
  const count = countValue.value === '' ? undefined : Number(countValue.value)
  const weight = weightValue.value === '' ? undefined : Number(weightValue.value)
  if (count === undefined && weight === undefined) {
    errorMessage.value = '数量和重量至少填写一项'
    return
  }
  if ((count !== undefined && (!Number.isFinite(count) || count < 0)) ||
      (weight !== undefined && (!Number.isFinite(weight) || weight < 0))) {
    errorMessage.value = '请填写有效的非负数量或重量'
    return
  }
  if (count === 0 && weight === 0) {
    errorMessage.value = '数量和重量不能同时为零'
    return
  }
  saving.value = true
  errorMessage.value = ''
  try {
    const ingredient = await ensureIngredient()
    const locationId = await ensureStorageLocation()
    await createBatch({
      household_id: householdId.value,
      ingredient_id: ingredient.id,
      purchased_at: new Date(purchaseDate.value + 'T12:00:00').toISOString(),
      source_type: 'manual',
      ...(weight !== undefined ? { initial_weight_g: weight, weight_confidence: 'user_confirmed' as const } : {}),
      ...(count !== undefined ? { initial_count: count, count_confidence: 'user_confirmed' as const } : {}),
      quantity_unit: unit.value,
      storage_location_id: locationId,
    })
    uni.showToast({ title: '食材已入库', icon: 'success' })
    setTimeout(() => uni.navigateBack(), 500)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '保存失败，请重试'
  } finally {
    saving.value = false
  }
}

onMounted(loadData)
</script>

<template>
  <view class="page">
    <view class="page-title">添加食材</view>
    <view class="page-subtitle">每次购买都会建立独立批次，不会覆盖旧库存</view>

    <view class="section">
      <view class="section-heading">食材名称</view>
      <view class="input-card">
        <input v-model="keyword" placeholder="搜索或输入食材，例如：西红柿" @input="selectedIngredientId = ''" />
      </view>
      <view v-if="keyword && !selectedIngredientId && filteredIngredients.length" class="suggestions card">
        <view v-for="item in filteredIngredients" :key="item.id" class="suggestion-row" @tap="selectIngredient(item)">
          <text>{{ item.canonical_name }}</text>
          <text class="muted">{{ item.category }}</text>
        </view>
      </view>
      <view v-if="keyword && !selectedIngredient" class="hint">没有匹配项时，保存后会将它加入自定义食材词典。</view>
    </view>

    <view v-if="!selectedIngredient" class="section card">
      <view class="section-heading">食材分类</view>
      <view class="chips">
        <view v-for="item in categories" :key="item.value" class="chip" :class="{ active: category === item.value }" @tap="category = item.value">{{ item.label }}</view>
      </view>
      <view class="section-heading subheading">计量方式</view>
      <view class="chips">
        <view class="chip" :class="{ active: countable }" @tap="countable = true">可计数</view>
        <view class="chip" :class="{ active: !countable }" @tap="countable = false">按重量</view>
      </view>
      <view v-if="countable" class="field-control density-control">
        <input v-model="densityValue" type="digit" placeholder="单个平均重量（可选）" />
        <text class="unit-static">g / 个</text>
      </view>
    </view>

    <view class="section">
      <view class="section-heading">本批次库存</view>
      <view class="card form-card">
        <view class="field-label">数量（可选）</view>
        <view class="field-control">
          <input v-model="countValue" type="digit" placeholder="例如 5" />
          <picker :range="['个','枚','根','颗','把','袋','盒','瓶','份']" @change="unit = ['个','枚','根','颗','把','袋','盒','瓶','份'][Number($event.detail.value)]">
            <view class="unit-picker">{{ unit }}　⌄</view>
          </picker>
        </view>
        <view class="field-label">重量（克，可选）</view>
        <view class="field-control">
          <input v-model="weightValue" type="digit" placeholder="例如 500" />
          <text class="unit-static">g</text>
        </view>
        <view class="hint">数量和重量独立记录。估算重量不会被当作实际称重。</view>
      </view>
    </view>

    <view class="section">
      <view class="section-heading">购买日期</view>
      <picker mode="date" :value="purchaseDate" @change="purchaseDate = $event.detail.value">
        <view class="input-card date-control">{{ purchaseDate }} <text class="muted">修改 ›</text></view>
      </picker>
    </view>

    <view class="section">
      <view class="section-heading">储存方式</view>
      <view class="chips">
        <view v-for="item in [{label:'冷藏',value:'fridge'},{label:'冷冻',value:'freezer'},{label:'常温',value:'pantry'}]" :key="item.value" class="chip" :class="{ active: storageType === item.value }" @tap="storageType = item.value as StorageType">{{ item.label }}</view>
      </view>
      <view class="hint">保存后会自动建立对应储存区域，后续可在虚拟冰箱中细分位置。</view>
    </view>

    <view v-if="errorMessage" class="error-message">{{ errorMessage }}</view>
    <button class="button-primary save-button" :loading="saving || loading" :disabled="saving || loading" @tap="saveBatch">确认入库</button>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles/theme.scss';
.input-card { display:flex; align-items:center; min-height:86rpx; padding:0 22rpx; border:1rpx solid #e8eee8; border-radius:18rpx; background:#fff; }
.input-card input { width:100%; font-size:26rpx; }
.suggestions { margin-top:10rpx; padding:8rpx 20rpx; }
.suggestion-row { display:flex; justify-content:space-between; padding:18rpx 0; border-bottom:1rpx solid #edf1ed; font-size:25rpx; }
.suggestion-row:last-child { border:0; }
.chips { display:flex; flex-wrap:wrap; gap:14rpx; }
.chip { padding:14rpx 22rpx; border:1rpx solid #e5ece5; border-radius:999rpx; color:#637166; background:#fff; font-size:23rpx; }
.chip.active { border-color:#8dbb91; background:#eaf4e9; color:#315c3a; }
.subheading { margin-top:26rpx; }
.form-card { padding-top:10rpx; }
.field-label { margin:18rpx 0 12rpx; color:#657268; font-size:23rpx; }
.field-control { display:flex; align-items:center; min-height:78rpx; padding:0 18rpx; border-radius:14rpx; background:#f7faf7; }
.field-control input { flex:1; font-size:27rpx; }
.unit-picker,.unit-static { padding:12rpx 14rpx; color:#4e8055; font-size:24rpx; }
.density-control { margin-top:16rpx; }
.hint { margin-top:12rpx; color:#8a968d; font-size:21rpx; line-height:1.6; }
.date-control { justify-content:space-between; color:#354339; font-size:26rpx; }
.error-message { margin-top:22rpx; color:#c85f54; font-size:23rpx; }
.save-button { margin-top:34rpx; }
</style>
