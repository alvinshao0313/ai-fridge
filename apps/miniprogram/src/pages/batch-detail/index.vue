<script setup lang="ts">
import {ref} from 'vue'
import {onLoad,onShow} from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import {loadKitchen,message,pending} from '@/services/kitchen'
import {formatAmount,displayDate} from '@/core/domain'
import type {IngredientBatch,Ingredient} from '@/types/inventory'
const id=ref(''),batch=ref<IngredientBatch|null>(null),ingredient=ref<Ingredient|null>(null),error=ref(''),loading=ref(true)
onLoad(q=>{id.value=String(q?.id||'')})
async function load(){loading.value=true;error.value='';batch.value=null;try{const s=await loadKitchen();batch.value=s.batches.find(b=>b.id===id.value)||null;ingredient.value=s.ingredients.find(i=>i.id===batch.value?.ingredient_id)||null;if(!batch.value)throw new Error('当前环境没有这条批次，请返回库存重新选择')}catch(e){error.value=message(e)}finally{loading.value=false}}
function use(lotId:string){uni.navigateTo({url:'/pages/consume/index?batchId='+id.value+'&lotId='+lotId})}
function history(){uni.switchTab({url:'/pages/history/index'})}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">BATCH / 独立批次</view><view class="page-title">{{ingredient?.canonical_name||'批次详情'}}</view>
 <view v-if="loading" class="card state">正在读取…</view><view v-else-if="error" class="error">{{error}}</view>
 <template v-else-if="batch">
 <view class="page-subtitle">{{displayDate(batch.purchased_at)}} 购入 · #{{batch.id.slice(-6)}}</view>
 <view class="card"><view class="section-heading">最初买了多少</view><view class="row"><text class="muted">数量</text><text>{{formatAmount(batch.initial_count,batch.quantity_unit||'份')}}</text></view><view class="row"><text class="muted">重量</text><text>{{formatAmount(batch.initial_weight_g,'克')}}</text></view><view class="hint">这是原始入库记录，使用和撤销不会改写它。{{batch.weight_confidence==='estimated'?'重量为估算。':''}}</view></view>
 <view class="section-heading">现在还剩多少</view>
 <view v-for="lot in batch.lots" :key="lot.id" class="card">
  <view class="row"><text class="badge">{{lot.storage_name||'未指定位置'}}</text><text class="muted small">库存版本 v{{lot.version}}</text></view><view class="space"></view>
  <view class="grid-two"><view><view class="small muted">剩余数量</view><view class="measure">{{formatAmount(lot.current_count,lot.quantity_unit||'份')}}</view></view><view><view class="small muted">剩余重量</view><view class="measure">{{formatAmount(lot.current_weight_g,'克')}}</view></view></view>
  <button class="button-primary" :disabled="!!pending||(Number(lot.current_count||0)===0&&Number(lot.current_weight_g||0)===0)" @tap="use(lot.id)">记录这次使用量</button>
 </view><view class="note">每批单独扣减，不会动到新买的另一批。保鲜建议与新鲜度评分尚未启用。</view><button class="button-secondary" @tap="history">查看流水 / 撤销操作</button>
 </template></view>
</template>
