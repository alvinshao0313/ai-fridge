<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { consumeInventoryLot } from '@/services/inventory'

const lotId = ref('')
const unit = ref('个')
const count = ref('')
const weight = ref('')
const saving = ref(false)
const message = ref('')

onLoad((query) => {
  lotId.value = String(query?.lotId || '')
  unit.value = String(query?.unit || '个')
})

async function submit() {
  const countValue = count.value === '' ? undefined : Number(count.value)
  const weightValue = weight.value === '' ? undefined : Number(weight.value)
  if (!lotId.value) { message.value = '缺少库存单元信息'; return }
  if (countValue === undefined && weightValue === undefined) { message.value = '请填写数量或重量'; return }
  if ((countValue !== undefined && (!Number.isFinite(countValue) || countValue <= 0)) ||
      (weightValue !== undefined && (!Number.isFinite(weightValue) || weightValue <= 0))) {
    message.value = '消耗量必须是大于零的数字'; return
  }
  saving.value = true
  message.value = ''
  try {
    await consumeInventoryLot(lotId.value, { count: countValue, weight_g: weightValue, quantity_unit: unit.value })
    uni.showToast({ title: '库存已更新', icon: 'success' })
    setTimeout(() => uni.navigateBack(), 500)
  } catch (error) {
    message.value = error instanceof Error ? error.message : '库存更新失败'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <view class="page">
    <view class="page-title">记录食材消耗</view>
    <view class="page-subtitle">按这次实际使用的数量填写，不必遵循菜谱标准配比</view>
    <view class="section card">
      <view class="field-label">使用数量</view>
      <view class="field-row"><input v-model="count" type="digit" placeholder="例如 2" /><text class="unit">{{ unit }}</text></view>
      <view class="field-label">使用重量</view>
      <view class="field-row"><input v-model="weight" type="digit" placeholder="例如 150" /><text class="unit">g</text></view>
      <view class="hint">数量和重量独立扣减。只填写你能确认的计量项即可。</view>
    </view>
    <view v-if="message" class="error">{{ message }}</view>
    <button class="button-primary submit" :loading="saving" :disabled="saving" @tap="submit">确认本次消耗</button>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles/theme.scss';
.field-label { margin:16rpx 0 10rpx; color:#657268; font-size:24rpx; }
.field-row { display:flex; align-items:center; min-height:84rpx; padding:0 20rpx; border-radius:16rpx; background:#f7faf7; }
.field-row input { flex:1; font-size:28rpx; }
.unit { color:#4e8055; font-size:24rpx; }
.hint { margin-top:16rpx; color:#89958b; font-size:22rpx; line-height:1.6; }
.error { margin-top:20rpx; color:#c85f54; font-size:23rpx; }
.submit { margin-top:32rpx; }
</style>