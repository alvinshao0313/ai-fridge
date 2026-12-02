<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import BatchCard from '@/components/BatchCard.vue'
import { loadKitchen, message } from '@/services/kitchen'
import type { Ingredient, IngredientBatch } from '@/types/inventory'
const ingredients=ref<Ingredient[]>([]), batches=ref<IngredientBatch[]>([]), loading=ref(false), error=ref('')
const species=computed(()=>new Set(batches.value.map(b=>b.ingredient_id)).size)
const first=computed(()=>batches.value.slice(0,3))
function ingredient(id:string){return ingredients.value.find(i=>i.id===id)}
async function load(){loading.value=true;error.value='';batches.value=[];try{const s=await loadKitchen();ingredients.value=s.ingredients;batches.value=s.batches}catch(e){error.value=message(e)}finally{loading.value=false}}
function add(){uni.navigateTo({url:'/pages/add-ingredient/index'})}
function inventory(){uni.switchTab({url:'/pages/inventory/index'})}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/>
  <view class="hero"><view class="hero-copy"><view class="eyebrow">AI FRIDGE / 我的厨房</view><view class="page-title">食材有数，<br/>做饭从容。</view><view class="page-subtitle">买了什么，剩下多少。<br/>每一批，都清清楚楚。</view></view><view class="fridge-doodle"><view class="fridge-line"></view><view class="handle upper"></view><view class="handle lower"></view><view class="fridge-note">今日<br/>不浪费</view></view></view>
  <view v-if="error" class="error">{{error}}<button class="button-secondary" @tap="load">重新读取</button></view>
  <view v-else class="grid-two"><view class="summary"><view class="measure">{{loading?'—':batches.length}}</view><view class="small muted">独立批次 / batches</view></view><view class="summary"><view class="measure">{{loading?'—':species}}</view><view class="small muted">食材种类 / ingredients</view></view></view>
  <button class="button-primary" @tap="add">＋ 记一笔新食材</button>
  <view class="section-heading"><text>厨房里的食材</text><text class="link" @tap="inventory">查看全部 ›</text></view>
  <view class="hint">按购买日期排列，不是食品安全或新鲜度评级。</view>
  <view v-if="loading" class="card state">正在读取库存…</view>
  <view v-else-if="!error&&!batches.length" class="card state">厨房清单还是空的<br/><text class="small">从一批食材开始，记录数量或重量。</text></view>
  <BatchCard v-for="batch in first" :key="batch.id" :batch="batch" :ingredient="ingredient(batch.ingredient_id)"/>
  <view class="note"><view>分批记，才不会忘记旧食材。</view><view class="hint">同一种食材再次购买，始终新建批次；数量和重量独立记录。</view></view>
  <view class="footer-note">不做多余的事，先把库存记清楚。</view>
 </view>
</template>
<style scoped>
.hero{display:flex;align-items:center;justify-content:space-between;margin:20rpx 0 36rpx}.hero-copy{flex:1}.fridge-doodle{position:relative;width:142rpx;height:220rpx;border:4rpx solid #4a684d;border-radius:28rpx 23rpx 20rpx 24rpx;background:#f1f7ed;transform:rotate(4deg);margin:20rpx 20rpx 20rpx 12rpx;box-shadow:9rpx 7rpx 0 #f1f5ed}.fridge-line{height:70rpx;border-bottom:3rpx solid #4a684d}.handle{position:absolute;left:16rpx;width:5rpx;height:27rpx;background:#67856a;border-radius:6rpx}.upper{top:22rpx}.lower{top:92rpx}.fridge-note{position:absolute;bottom:21rpx;right:-14rpx;background:#fff;border:2rpx solid #7b9479;padding:12rpx;font-size:20rpx;transform:rotate(-8deg);color:#456149}.summary{background:#f4f8f1;border:1rpx solid #e4ebdf;padding:24rpx;border-radius:18rpx 24rpx 15rpx 22rpx}
</style>
