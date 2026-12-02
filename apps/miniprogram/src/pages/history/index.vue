<script setup lang="ts">
import {computed,ref} from 'vue'
import {onShow} from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import {events,loadKitchen,message,pending,retryPending,writing} from '@/services/kitchen'
import {reverseInventoryEvent} from '@/services/inventory'
import {eventLabels,formatAmount} from '@/core/domain'
import type {InventoryEvent,Ingredient,IngredientBatch} from '@/types/inventory'
const list=ref<InventoryEvent[]>([]),ingredients=ref<Ingredient[]>([]),batches=ref<IngredientBatch[]>([]),loading=ref(false),error=ref(''),notice=ref('')
const reversed=computed(()=>new Set(list.value.map(e=>e.reversed_event_id).filter(Boolean)))
function title(event:InventoryEvent){const b=batches.value.find(b=>b.id===event.batch_id);return ingredients.value.find(i=>i.id===b?.ingredient_id)?.canonical_name||'食材'}
function delta(v:number|string|null,unit:string){return v==null?'未变更':(Number(v)>0?'+':'')+formatAmount(v,unit)}
async function load(){loading.value=true;error.value='';list.value=[];try{const s=await loadKitchen();ingredients.value=s.ingredients;batches.value=s.batches;list.value=await events(s.home.id)}catch(e){error.value=message(e)}finally{loading.value=false}}
function reverse(e:InventoryEvent){if(writing.value||pending.value)return;uni.showModal({title:'撤销这次使用？',content:'会恢复这次使用的数量 / 重量，并新增冲正流水。不会删除原记录。',confirmText:'确认撤销',success:async r=>{if(!r.confirm)return;error.value='';try{await reverseInventoryEvent(e.id);notice.value='已撤销；原始记录仍保留';await load()}catch(err){error.value=message(err)}}})}
async function retry(){error.value='';try{await retryPending();notice.value='原操作已确认，没有生成新的重复请求';await load()}catch(e){error.value=message(e)}}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">HISTORY / 每次变化都有记录</view><view class="page-title">厨房记录</view><view class="page-subtitle">记录不擦掉，撤销也有来有回。</view>
 <view v-if="pending" class="note warning"><view>待确认：{{pending.label}}</view><view class="hint">上次结果未知。不要另建同一笔操作；下面会用原来的内容和防重复标识重新确认。</view><view class="small">{{pending.createdAt.slice(0,19).replace('T',' ')}}</view><button class="button-primary" :loading="writing" :disabled="writing" @tap="retry">用原请求重试 / 确认结果</button><view class="hint">属于其他环境时，先在设置页切回原环境。口令未保存，重新打开后需重新输入。</view></view>
 <view v-if="notice" class="note">{{notice}}</view><view v-if="error" class="error">{{error}}</view><view class="section-heading"><text>最近 {{list.length}} 条</text><text class="link" @tap="load">刷新</text></view><view v-if="list.length>=500" class="hint">仅展示最近 500 条，不代表全部历史。</view><view v-if="loading" class="card state">正在读取流水…</view><view v-else-if="!list.length&&!error" class="card state">还没有记录，先记一批新食材。</view>
 <view v-for="event in list" :key="event.id" class="card">
  <view class="row"><text>{{title(event)}}</text><text class="badge">{{eventLabels[event.event_type]||event.event_type}}</text></view><view class="hint">{{event.created_at.slice(0,19).replace('T',' ')}} · 批次 #{{event.batch_id.slice(-6)}}</view>
  <view class="row section"><text>{{delta(event.count_delta,event.quantity_unit||'份')}}</text><text>{{delta(event.weight_delta_g,'克')}}</text></view><view v-if="event.confidence==='estimated'" class="hint">本次用量含估算</view>
  <view v-if="event.reversed_event_id" class="hint">关联原事件 #{{event.reversed_event_id.slice(-6)}}</view><view v-else-if="reversed.has(event.id)" class="hint">这次操作已撤销，保留原始记录供核对。</view>
  <button v-else-if="['consume','discard','adjust'].includes(event.event_type)" class="button-secondary" :disabled="writing||!!pending" @tap="reverse(event)">撤销这次操作</button>
 </view></view>
</template>
