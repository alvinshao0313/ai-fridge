<script setup lang="ts">
import { computed } from 'vue'
import type { Ingredient, IngredientBatch } from '@/types/inventory'
import { displayDate, formatAmount, sumTracked } from '@/core/domain'
const props = defineProps<{ batch: IngredientBatch; ingredient?: Ingredient }>()
const count = computed(() => sumTracked(props.batch.lots.map(l => l.current_count)))
const weight = computed(() => sumTracked(props.batch.lots.map(l => l.current_weight_g)))
const unit = computed(() => props.batch.quantity_unit || props.batch.lots[0]?.quantity_unit || '份')
const exhausted = computed(() => props.batch.lots.every(l => (l.current_count == null || Number(l.current_count) === 0) && (l.current_weight_g == null || Number(l.current_weight_g) === 0)))
function open() { uni.navigateTo({ url:'/pages/batch-detail/index?id='+encodeURIComponent(props.batch.id) }) }
</script>
<template>
  <view class="batch-card card" @tap="open">
    <view class="batch-top"><text class="batch-title">{{ ingredient?.canonical_name || '食材' }}</text><text class="badge">{{ exhausted ? '已用完' : '独立批次' }}</text></view>
    <view class="muted small">{{ displayDate(batch.purchased_at) }} 购入 · #{{ batch.id.slice(-6) }}</view>
    <view class="batch-measures"><text>{{ formatAmount(count,unit) }}</text><text>{{ formatAmount(weight,'克') }}</text><text class="next">›</text></view>
    <view class="batch-foot"><text>{{ batch.lots[0]?.storage_name || '未指定位置' }}</text><text v-if="batch.weight_confidence==='estimated'">重量含估算</text></view>
  </view>
</template>
<style scoped>
.batch-card{margin-top:22rpx}.batch-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:8rpx}.batch-title{font-size:32rpx;font-weight:650}.batch-measures{display:flex;align-items:center;gap:32rpx;font-size:31rpx;color:#315c3a;margin:24rpx 0 20rpx}.next{margin-left:auto;color:#78957c}.batch-foot{border-top:1rpx dashed #dce5dc;padding-top:16rpx;display:flex;justify-content:space-between;color:#637166;font-size:22rpx}
</style>
