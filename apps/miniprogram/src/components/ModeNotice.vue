<script setup lang="ts">
import { session } from '@/services/session'
import { pending } from '@/services/kitchen'
function settings() { uni.navigateTo({ url:'/pages/connection/index' }) }
function history() { uni.switchTab({ url:'/pages/history/index' }) }
</script>
<template>
  <view class="mode-notice" @tap="settings">
    <text class="mode-dot" :class="{ live: session.mode === 'cloud' }"></text>
    <text>{{ session.mode === 'demo' ? '演示厨房 · 不连接云端' : '私有云端测试 · 非正式账号' }}</text><text class="mode-link">设置 ›</text>
  </view>
  <view v-if="pending" class="pending-banner" @tap="history">有一笔操作结果待确认，先处理后再继续写入 ›</view>
</template>
<style scoped>
.mode-notice{display:flex;align-items:center;gap:12rpx;padding:18rpx 0;color:#596b5e;font-size:23rpx;border-bottom:1rpx solid #edf1ed;margin-bottom:28rpx}.mode-dot{width:12rpx;height:12rpx;border-radius:50%;background:#b49365}.mode-dot.live{background:#3f754a}.mode-link{margin-left:auto;color:#315c3a}.pending-banner{background:#fff4e9;border:1rpx solid #e7c7a5;padding:20rpx;border-radius:14rpx;color:#80582f;font-size:24rpx;margin-bottom:24rpx}
</style>
