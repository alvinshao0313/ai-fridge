<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import { loadKitchen, pending, writing, message } from '@/services/kitchen'
import { createBatch, getIngredients } from '@/services/inventory'
import { amount, requirePositive, purchaseTimestamp, today } from '@/core/domain'
import type { Ingredient, StorageLocation, BatchInput } from '@/types/inventory'
const homeId=ref(''), loading=ref(true), error=ref(''), query=ref(''), list=ref<Ingredient[]>([]), selected=ref<Ingredient|null>(null),locations=ref<StorageLocation[]>([])
const count=ref(''),weight=ref(''),unit=ref('个'),date=ref(today()),estimated=ref(false),locationIndex=ref(0),saved=ref('')
const locationNames=computed(()=>['暂不指定位置',...locations.value.map(l=>l.name)])
const choices=computed(()=>list.value.slice(0,12))
async function load(){loading.value=true;error.value='';try{const s=await loadKitchen();homeId.value=s.home.id;locations.value=s.locations;if(!selected.value)list.value=s.ingredients}catch(e){error.value=message(e)}finally{loading.value=false}}
let seq=0
async function search(){const n=++seq;selected.value=null;error.value='';try{const data=await getIngredients(query.value.trim());if(n===seq)list.value=data}catch(e){if(n===seq)error.value=message(e)}}
function choose(i:Ingredient){selected.value=i;query.value=i.canonical_name;unit.value=i.countable?i.default_unit:'份';count.value='';weight.value='';estimated.value=false}
function locationChange(e:{detail:{value:string|number}}){locationIndex.value=Number(e.detail.value)}
function dateChange(e:{detail:{value:string}}){date.value=e.detail.value}
async function submit(){if(writing.value||pending.value||saved.value)return;error.value='';try{
 if(!selected.value)throw new Error('请先搜索并选择标准食材，避免把别名重复建成新食材')
 const c=amount(count.value,'数量'),w=amount(weight.value,'重量');requirePositive(c,w)
 if(c!==undefined&&!unit.value.trim())throw new Error('记录数量时需填写单位')
 const payload:BatchInput={household_id:homeId.value,ingredient_id:selected.value.id,purchased_at:purchaseTimestamp(date.value),source_type:'manual',quantity_unit:unit.value.trim(),
 ...(c===undefined?{}:{initial_count:c,count_confidence:'user_confirmed'}),...(w===undefined?{}:{initial_weight_g:w,weight_confidence:estimated.value?'estimated':'user_confirmed'})}
 const location=locations.value[locationIndex.value-1];if(location)payload.storage_location_id=location.id
 const batch=await createBatch(payload);saved.value=batch.id
}catch(e){error.value=message(e)}}
function viewBatch(){uni.redirectTo({url:'/pages/batch-detail/index?id='+saved.value})}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">ADD / 一次购买，一条记录</view><view class="page-title">记一批新食材</view>
 <view v-if="saved" class="note"><view>已入库，新批次已建立。</view><button class="button-primary" @tap="viewBatch">查看这批食材</button></view>
 <template v-else>
 <view class="label">1. 选择食材</view><view class="field-row"><input class="field" v-model="query" placeholder="试试输入：番茄" @input="selected=null" @confirm="search" confirm-type="search"/><button class="button-secondary inline-button" @tap="search">查找</button></view>
 <view v-if="selected" class="note"><view>已选择：{{selected.canonical_name}}</view><view class="hint">{{selected.countable?'可记录数量，也可以补充重量':'主要按重量记录，也可单独记录包装数量'}}。词典参考克重不会自动作为实测值入库。</view></view>
 <view v-else class="chips"><view v-for="item in choices" :key="item.id" class="chip" @tap="choose(item)">{{item.canonical_name}}</view></view><view v-if="!selected&&!list.length" class="hint">没有匹配项，请更换名称。当前先使用标准食材词典。</view>
 <view class="label">2. 填写本次实际入库量</view><view class="card">
  <view class="small muted">数量（可不填）</view><view class="field-row"><input class="field" v-model="count" type="digit" placeholder="例如 5" :disabled="!!pending"/><input class="field unit-field" v-model="unit" maxlength="12" placeholder="个" :disabled="!!pending"/></view>
  <view class="label">重量（克，可不填）</view><view class="field-row"><input class="field" v-model="weight" type="digit" placeholder="例如 750" :disabled="!!pending"/><text class="unit">克</text></view>
  <view class="chips"><view class="chip" :class="{active:!estimated}" @tap="estimated=false">称重 / 已确认</view><view class="chip" :class="{active:estimated}" @tap="estimated=true">大致估算</view></view><view class="hint">空白＝未记录，0＝明确没有。至少填写一项大于零；两项不会自动换算。</view>
 </view>
 <view class="label">3. 购买日期</view><picker mode="date" :value="date" :end="today()" @change="dateChange"><view class="field row"><text>{{date}}</text><text class="muted">选择 ›</text></view></picker>
 <view class="label">存放位置（可选）</view><picker :range="locationNames" :value="locationIndex" @change="locationChange"><view class="field row"><text>{{locationNames[locationIndex]}}</text><text class="muted">选择 ›</text></view></picker><view class="hint">位置未创建时可先不指定，不影响分批库存。新鲜度规则本阶段尚未启用。</view>
 <view v-if="error" class="error">{{error}}</view><button class="button-primary" :loading="writing" :disabled="loading||writing||!!pending" @tap="submit">确认入库 · 新建独立批次</button>
 </template></view>
</template>
<style scoped>.unit-field{max-width:120rpx}.card .field-row{margin-top:12rpx}</style>
