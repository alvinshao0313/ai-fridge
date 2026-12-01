<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { getBatches, getIngredients } from '@/services/inventory'
import { getDefaultHousehold } from '@/services/household'
import type { Ingredient, IngredientBatch } from '@/types/inventory'

const loading = ref(false)
const errorMessage = ref('')
const keyword = ref('')
const ingredients = ref<Ingredient[]>([])
const batches = ref<IngredientBatch[]>([])
const householdId = ref('')

const ingredientMap = computed(() => new Map(ingredients.value.map(item => [item.id, item])))
const rows = computed(() => batches.value.map(batch => ({
  ...batch,
  ingredient: ingredientMap.value.get(batch.ingredient_id),
  weight: batch.lots.reduce((sum, lot) => sum + Number(lot.current_weight_g || 0), 0),
  count: batch.lots.reduce((sum, lot) => sum + Number(lot.current_count || 0), 0),
})).filter(row => !keyword.value || row.ingredient?.canonical_name.includes(keyword.value)))

async function loadInventory() {
  loading.value = true
  errorMessage.value = ''
  try {
    const household = await getDefaultHousehold()
    householdId.value = household.id
    const [ingredientData, batchData] = await Promise.all([
      getIngredients(),
      getBatches(householdId.value),
    ])
    ingredients.value = ingredientData
    batches.value = batchData
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '库存加载失败'
  } finally {
    loading.value = false
  }
}

const storageLabels: Record<string, string> = { fridge: '冷藏', freezer: '冷冻', pantry: '常温', other: '其他' }
function addIngredient() {
  uni.navigateTo({ url: '/pages/add-ingredient/index' })
}

function openBatch(id: string) {
  uni.navigateTo({ url: `/pages/batch-detail/index?id=${id}` })
}

onMounted(loadInventory)
onShow(() => {
  // 从添加食材页返回时重新读取库存，确保新批次立即显示。
  if (householdId.value) loadInventory()
})
</script>

<template>
  <view class="page">
    <view class="page-title">食材库存</view>
    <view class="page-subtitle">每一批食材，都有自己的库存记录</view>
    <button class="button-primary add-button" @tap="addIngredient">＋ 添加食材</button>

    <view class="search-box">
      <text class="search-icon">⌕</text>
      <input v-model="keyword" placeholder="搜索食材，例如：番茄、鸡蛋" confirm-type="search" />
    </view>

    <view class="summary-row">
      <view class="summary-card">
        <text class="summary-number">{{ batches.length }}</text>
        <text class="summary-label">库存批次</text>
      </view>
      <view class="summary-card">
        <text class="summary-number">{{ new Set(batches.map(item => item.ingredient_id)).size }}</text>
        <text class="summary-label">食材种类</text>
      </view>
    </view>

    <view v-if="loading" class="state-card card">正在读取库存…</view>
    <view v-else-if="errorMessage" class="state-card card">
      <view class="state-icon">🧺</view>
      <view>{{ errorMessage }}</view>
      <view class="state-hint">当前页面不会展示虚构的库存数据。</view>
    </view>
    <view v-else-if="rows.length === 0" class="state-card card">
      <view class="state-icon">🥬</view>
      <view>还没有找到食材</view>
      <view class="state-hint">添加第一批食材后，它们会显示在这里。</view>
    </view>
    <view v-else class="section">
      <view class="section-heading">全部批次 <text class="section-note">{{ rows.length }} 条</text></view>
      <view v-for="row in rows" :key="row.id" class="batch-card card" @tap="openBatch(row.id)">
        <view class="food-icon">🥗</view>
        <view class="batch-copy">
          <view class="batch-name">{{ row.ingredient?.canonical_name || '未知食材' }}</view>
          <view class="batch-date">购入 {{ new Date(row.purchased_at).toLocaleDateString() }}</view>
          <view class="batch-qty">
            <text v-if="row.count"> {{ row.count }} {{ row.lots[0]?.quantity_unit || '份' }} </text>
            <text v-if="row.weight">约 {{ Math.round(row.weight) }} g</text>
          </view>
        </view>
        <text class="chevron">›</text>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles/theme.scss';
.add-button { margin-top:22rpx; }
.search-box { display:flex; align-items:center; gap:12rpx; margin-top:28rpx; padding:0 22rpx; height:82rpx; border-radius:18rpx; background:#f7faf7; border:1rpx solid #edf2ed; }
.search-icon { color:#829187; font-size:42rpx; }
.search-box input { flex:1; font-size:24rpx; }
.summary-row { display:flex; gap:16rpx; margin-top:20rpx; }
.summary-card { flex:1; padding:22rpx; border-radius:20rpx; background:#f2f8f1; display:flex; flex-direction:column; }
.summary-number { color:#315c3a; font-size:38rpx; font-weight:750; }
.summary-label { margin-top:5rpx; color:#77847a; font-size:22rpx; }
.state-card { margin-top:30rpx; text-align:center; color:#526156; line-height:1.6; }
.state-icon { margin-bottom:14rpx; font-size:56rpx; }
.state-hint { margin-top:8rpx; color:#8a968d; font-size:22rpx; }
.batch-card { display:flex; align-items:center; gap:18rpx; margin-top:14rpx; }
.food-icon { width:74rpx; height:74rpx; display:flex; align-items:center; justify-content:center; border-radius:18rpx; background:#f1f7ef; font-size:38rpx; }
.batch-copy { flex:1; }
.batch-name { font-size:28rpx; font-weight:700; }
.batch-date { margin-top:5rpx; color:#8a968d; font-size:21rpx; }
.batch-qty { margin-top:8rpx; color:#54785a; font-size:22rpx; }
.chevron { color:#83a489; font-size:40rpx; }
</style>
