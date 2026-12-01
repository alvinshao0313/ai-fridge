<script setup lang="ts">
import { ref } from 'vue'

const today = new Date()
const dateLabel = `${today.getMonth() + 1}月${today.getDate()}日`

// V0.1 首页先呈现库存入口和待开发能力；接入家庭认证后再加载真实汇总数据。
const featureCards = [
  { icon: '🥬', title: '食材库存', desc: '按批次查看数量、重量和存放位置', target: '/pages/inventory/index' },
  { icon: '＋', title: '添加食材', desc: '手动录入食材名称、数量、重量和储存方式', target: '/pages/add-ingredient/index' },
  { icon: '🧊', title: '虚拟冰箱', desc: '冷藏、冷冻和常温储存位置', target: '' },
  { icon: '🧾', title: '小票导入', desc: '拍摄小票，识别后确认入库', target: '' },
]
const tips = ref('先记录一批食材，AI Fridge 就能开始帮你管理家庭库存。')

function openPage(path: string) {
  if (!path) {
    uni.showToast({ title: '该功能正在开发中', icon: 'none' })
    return
  }
  uni.navigateTo({ url: path })
}
</script>

<template>
  <view class="page home-page">
    <view class="hero">
      <view class="brand-row">
        <view class="brand-icon">▣</view>
        <view>
          <view class="brand-name">AI Fridge</view>
          <view class="brand-caption">聪明管理食材，让每一份食材都更有价值</view>
        </view>
      </view>
      <view class="greeting">今天，冰箱里有什么？</view>
      <view class="date-label">{{ dateLabel }} · 家庭食材管理</view>
      <view class="doodle">🥬　🍅　🥚</view>
    </view>

    <view class="section">
      <view class="section-heading">
        <text>从这里开始</text>
        <text class="section-note">GET STARTED</text>
      </view>
      <view v-for="item in featureCards" :key="item.title" class="feature-card card" @tap="openPage(item.target)">
        <view class="feature-icon">{{ item.icon }}</view>
        <view class="feature-copy">
          <view class="feature-title">{{ item.title }}</view>
          <view class="feature-desc">{{ item.desc }}</view>
        </view>
        <text class="chevron">›</text>
      </view>
    </view>

    <view class="section tip-card">
      <view class="tip-title">🌱 小小提示</view>
      <view class="tip-copy">{{ tips }}</view>
    </view>

    <view class="footer-note">让库存清楚一点，让每顿饭轻松一点。</view>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles/theme.scss';
.hero { padding: 12rpx 4rpx 30rpx; }
.brand-row { display:flex; align-items:center; gap:18rpx; }
.brand-icon { width:72rpx; height:72rpx; display:flex; align-items:center; justify-content:center; border-radius:22rpx; background:#eaf4e9; color:#4e8c57; font-size:44rpx; }
.brand-name { color:#315c3a; font-size:38rpx; font-weight:800; }
.brand-caption { margin-top:4rpx; color:#7a857c; font-size:21rpx; }
.greeting { margin-top:52rpx; font-size:42rpx; font-weight:750; color:#26332a; }
.date-label { margin-top:10rpx; color:#7a857c; font-size:24rpx; }
.doodle { margin-top:24rpx; padding:22rpx; border-radius:22rpx; background:#f7faf7; font-size:42rpx; letter-spacing:8rpx; }
.section-note { color:#91a095; font-size:19rpx; font-weight:500; }
.feature-card { display:flex; align-items:center; gap:18rpx; margin-top:14rpx; }
.feature-icon { width:76rpx; height:76rpx; display:flex; align-items:center; justify-content:center; border-radius:20rpx; background:#f1f7ef; font-size:38rpx; }
.feature-copy { flex:1; }
.feature-title { font-size:29rpx; font-weight:700; }
.feature-desc { margin-top:7rpx; color:#7a857c; font-size:22rpx; }
.chevron { color:#83a489; font-size:42rpx; }
.tip-card { margin-top:30rpx; background:#f7faf7; border-color:#edf3ed; }
.tip-title { color:#315c3a; font-size:26rpx; font-weight:700; }
.tip-copy { margin-top:12rpx; color:#69766c; font-size:23rpx; line-height:1.7; }
.footer-note { margin-top:42rpx; text-align:center; color:#9aa49b; font-size:21rpx; }
</style>
