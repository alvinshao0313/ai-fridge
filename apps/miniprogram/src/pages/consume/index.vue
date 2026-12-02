<script setup lang="ts">
import {computed,ref} from 'vue'
import {onLoad,onShow} from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import {loadKitchen,message,pending,writing} from '@/services/kitchen'
import {consumeInventoryLot} from '@/services/inventory'
import {amount,subtract,requirePositive,formatAmount} from '@/core/domain'
import type {InventoryLot,InventoryEvent} from '@/types/inventory'
const batchId=ref(''),lotId=ref(''),lot=ref<InventoryLot|null>(null),name=ref(''),count=ref(''),weight=ref(''),estimated=ref(false),error=ref(''),loading=ref(true),result=ref<InventoryEvent|null>(null)
onLoad(q=>{batchId.value=String(q?.batchId||'');lotId.value=String(q?.lotId||'')})
async function load(){if(result.value)return;loading.value=true;error.value='';try{const s=await loadKitchen();const b=s.batches.find(b=>b.id===batchId.value);lot.value=b?.lots.find(l=>l.id===lotId.value)||null;name.value=s.ingredients.find(i=>i.id===b?.ingredient_id)?.canonical_name||'食材';if(!lot.value)throw new Error('未找到当前环境的库存单元')}catch(e){error.value=message(e)}finally{loading.value=false}}
function step(delta:number){try{count.value=String(Math.max(0,(amount(count.value)||0)+delta))}catch(e){error.value=message(e)}}
function estimate(percent:number){if(lot.value?.current_weight_g==null)return;weight.value=String(Math.round(Number(lot.value.current_weight_g)*percent*1000)/1000);estimated.value=true}
const preview=computed(()=>{try{if(!lot.value)return '';return '更新后：'+formatAmount(subtract(lot.value.current_count,amount(count.value)),lot.value.quantity_unit||'份')+' / '+formatAmount(subtract(lot.value.current_weight_g,amount(weight.value)),'克')}catch(e){return message(e)}})
async function submit(){if(writing.value||pending.value||!lot.value||result.value)return;error.value='';try{const c=amount(count.value,'使用数量'),w=amount(weight.value,'使用重量');requirePositive(c,w);subtract(lot.value.current_count,c);subtract(lot.value.current_weight_g,w);result.value=await consumeInventoryLot(lot.value.id,{event_type:'consume',...(c===undefined?{}:{count_delta:-c}),...(w===undefined?{}:{weight_delta_g:-w}),...(lot.value.quantity_unit?{quantity_unit:lot.value.quantity_unit}:{}),source_type:'manual',confidence:estimated.value?'estimated':'user_confirmed',note:'通过食材页面确认的实际使用量'})}catch(e){error.value=message(e)}}
function back(){uni.navigateBack()}
function history(){uni.switchTab({url:'/pages/history/index'})}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">USE / 以实际用量为准</view><view class="page-title">这次用了多少？</view><view class="page-subtitle">只更新所选的这一批 {{name}}，不套用菜谱配比。</view>
 <view v-if="result" class="note"><view>已记录，库存已更新。</view><view class="hint">后悔了也没关系，记录页可以撤销。</view><button class="button-primary" @tap="back">返回查看剩余库存</button><button class="button-secondary" @tap="history">查看记录 / 撤销</button></view>
 <template v-else-if="lot&&!loading">
 <view class="card"><view class="row"><text>当前数量</text><text>{{formatAmount(lot.current_count,lot.quantity_unit||'份')}}</text></view><view class="row"><text>当前重量</text><text>{{formatAmount(lot.current_weight_g,'克')}}</text></view></view>
 <view class="label">使用数量（可留空）</view><view v-if="lot.current_count==null" class="hint">这批没有记录数量，不进行数量扣减。</view><view v-else class="field-row"><button class="input-button" :disabled="!!pending" @tap="step(-1)">−</button><input class="field" v-model="count" type="digit" placeholder="使用数量" :disabled="!!pending"/><button class="input-button" :disabled="!!pending" @tap="step(1)">＋</button></view>
 <view class="label">使用重量（克，可留空）</view><view v-if="lot.current_weight_g==null" class="hint">这批没有记录重量，不进行重量扣减。</view><template v-else><input class="field" v-model="weight" type="digit" placeholder="使用重量" :disabled="!!pending" @input="estimated=false"/><view class="chips"><view class="chip" @tap="estimate(0.25)">约 1/4</view><view class="chip" @tap="estimate(0.5)">约一半</view><view class="chip" @tap="estimate(1)">全部重量</view></view><view v-if="estimated" class="hint">快捷比例按估算记录，不会自动扣数量。</view></template>
 <view class="note">{{preview}}</view><view class="hint">空白项不变；数量与重量分别扣减。需要撤销时会保留原始流水。</view><button class="button-primary" :disabled="writing||!!pending" :loading="writing" @tap="submit">确认这次使用量</button>
 </template><view v-else-if="loading" class="card state">正在读取库存…</view><view v-if="error" class="error">{{error}}</view>
 </view>
</template>
