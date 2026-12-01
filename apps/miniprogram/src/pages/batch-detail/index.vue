<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { getBatches, getIngredients } from '@/services/inventory'
import { getDefaultHousehold } from '@/services/household'
import type { Ingredient, IngredientBatch } from '@/types/inventory'

const batchId = ref('')
const householdId = ref('')
const batch = ref<IngredientBatch | null>(null)
const ingredient = ref<Ingredient | null>(null)
const errorMessage = ref('')
const loading = ref(true)

onLoad((query) => {
  batchId.value = String(query?.id || '')
})

onMounted(async () => {
  if (!batchId.value) {
    errorMessage.value = '需要先完成家庭创建与登录，才能查看具体批次。'
    loading.value = false
    return
  }
  try {
    const household = await getDefaultHousehold()
    householdId.value = household.id
    const [batchList, ingredientList] = await Promise.all([
      getBatches(householdId.value),
      getIngredients(),
    ])
    batch.value = batchList.find(item => item.id === batchId.value) || null
    ingredient.value = ingredientList.find(item => item.id === batch.value?.ingredient_id) || null
    if (!batch.value) errorMessage.value = '没有找到这条库存批次。'
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批次加载失败'
  } finally {
    loading.value = false
  }
})

function openConsume(lotId: string, unit?: string) {
  uni.navigateTo({ url: '/pages/consume/index?lotId=' + lotId + '&unit=' + encodeURIComponent(unit || '份') })
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString()
}
</script>

<template>
  <view class="page">
    <view class="page-title">批次详情</view>
    <view class="page-subtitle">每次购买独立记录，新旧批次互不影响</view>

    <view v-if="loading" class="card state">正在读取批次信息…</view>
    <view v-else-if="errorMessage" class="card state">
      <view class="food-illustration">🍅</view>
      <view>{{ errorMessage }}</view>
    </view>
    <template v-else-if="batch">
      <view class="ingredient-hero card">
        <view class="food-illustration">🥬</view>
        <view>
          <view class="ingredient-name">{{ ingredient?.canonical_name || '食材' }}</view>
          <view class="muted">批次 {{ batch.id.slice(0, 8) }}</view>
        </view>
      </view>

      <view class="section">
        <view class="section-heading">批次信息</view>
        <view class="card info-card">
          <view class="info-row"><text class="muted">购入日期</text><text>{{ formatDate(batch.purchased_at) }}</text></view>
          <view class="info-row"><text class="muted">初始重量</text><text>{{ batch.initial_weight_g ?? '未记录' }} {{ batch.initial_weight_g ? 'g' : '' }}</text></view>
          <view class="info-row"><text class="muted">初始数量</text><text>{{ batch.initial_count ?? '未记录' }} {{ batch.initial_count != null ? (batch.lots[0]?.quantity_unit || '份') : '' }}</text></view>
          <view class="info-row"><text class="muted">录入来源</text><text>{{ batch.source_type }}</text></view>
        </view>
      </view>

      <view class="section">
        <view class="section-heading">当前库存单元</view>
        <view v-for="(lot, index) in batch.lots" :key="lot.id" class="card lot-card">
          <view class="lot-title">储存单元 {{ index + 1 }}</view>
          <view class="info-row"><text class="muted">剩余重量</text><text>{{ lot.current_weight_g ?? '未记录' }} {{ lot.current_weight_g != null ? 'g' : '' }}</text></view>
          <view class="info-row"><text class="muted">剩余数量</text><text>{{ lot.current_count ?? '未记录' }} {{ lot.current_count != null ? (lot.quantity_unit || '份') : '' }}</text></view>
          <view class="info-row"><text class="muted">数据版本</text><text>v{{ lot.version }}</text></view>
          <button class="button-primary consume-button" @tap="openConsume(lot.id, lot.quantity_unit)">记录本次消耗</button>
        </view>
      </view>
    </template>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles/theme.scss';
.state { margin-top:30rpx; text-align:center; color:#718075; line-height:1.7; }
.food-illustration { width:110rpx; height:110rpx; display:flex; align-items:center; justify-content:center; border-radius:28rpx; background:#f1f7ef; font-size:58rpx; }
.ingredient-hero { display:flex; align-items:center; gap:22rpx; margin-top:28rpx; background:#f7faf7; }
.ingredient-name { margin-bottom:8rpx; color:#315c3a; font-size:34rpx; font-weight:750; }
.info-card,.lot-card { padding-top:12rpx; padding-bottom:12rpx; }
.info-row { display:flex; justify-content:space-between; align-items:center; gap:20rpx; padding:18rpx 0; border-bottom:1rpx solid #edf1ed; font-size:25rpx; }
.info-row:last-child { border-bottom:0; }
.lot-card { margin-top:14rpx; }
.lot-title { margin-bottom:8rpx; color:#315c3a; font-size:27rpx; font-weight:700; }
.consume-button { margin-top:14rpx; min-height:72rpx; font-size:24rpx; }
</style>
