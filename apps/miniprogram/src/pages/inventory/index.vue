<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import ModeNotice from '@/components/ModeNotice.vue'
import BatchCard from '@/components/BatchCard.vue'
import { loadKitchen, message } from '@/services/kitchen'
import { getIngredients } from '@/services/inventory'
import type { Ingredient, IngredientBatch } from '@/types/inventory'
const ingredients=ref<Ingredient[]>([]),batches=ref<IngredientBatch[]>([]),loading=ref(false),error=ref(''),query=ref(''),filter=ref('all'),matched=ref<string[]|null>(null)
const filters=[{id:'all',name:'全部'},{id:'fridge',name:'冷藏'},{id:'freezer',name:'冷冻'},{id:'pantry',name:'常温'},{id:'none',name:'未指定'}]
const rows=computed(()=>batches.value.filter(b=>(matched.value===null||matched.value.includes(b.ingredient_id))&&(filter.value==='all'||b.lots.some(l=>filter.value==='none'?!l.storage_location_id:l.storage_type===filter.value))))
function ingredient(id:string){return ingredients.value.find(i=>i.id===id)}
async function load(){loading.value=true;error.value='';batches.value=[];try{const s=await loadKitchen();ingredients.value=s.ingredients;batches.value=s.batches;if(query.value.trim())await search()}catch(e){error.value=message(e)}finally{loading.value=false}}
let searchSeq=0
async function search(){const seq=++searchSeq;error.value='';if(!query.value.trim()){matched.value=null;return}try{const found=await getIngredients(query.value.trim());if(seq===searchSeq)matched.value=found.map(i=>i.id)}catch(e){if(seq===searchSeq)error.value=message(e)}}
function add(){uni.navigateTo({url:'/pages/add-ingredient/index'})}
onShow(load)
</script>
<template>
 <view class="page"><ModeNotice/><view class="eyebrow">INVENTORY / 分批记录</view><view class="page-title">我的食材</view><view class="page-subtitle">新买的归新批，旧批次不会被覆盖。</view>
 <view class="field-row section"><input class="field" v-model="query" placeholder="名称或别名，如番茄" confirm-type="search" @confirm="search"/><button class="button-secondary inline-button" @tap="search">搜索</button></view>
 <view class="chips"><view v-for="f in filters" :key="f.id" class="chip" :class="{active:filter===f.id}" @tap="filter=f.id">{{f.name}}</view></view>
 <view class="section-heading"><text>{{rows.length}} 个独立批次</text><text class="link" @tap="load">刷新</text></view>
 <view v-if="error" class="error">{{error}}</view><view v-else-if="loading" class="card state">正在读取…</view><view v-else-if="!rows.length" class="card state">没有匹配的批次<br/><text class="small">可更换关键词，或记录一批新食材。</text></view>
 <BatchCard v-for="batch in rows" :key="batch.id" :batch="batch" :ingredient="ingredient(batch.ingredient_id)"/>
 <button class="button-primary" @tap="add">＋ 添加一批食材</button>
 </view>
</template>
