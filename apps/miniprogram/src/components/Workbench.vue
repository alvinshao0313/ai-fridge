<script setup lang="ts">
import {ref,computed,nextTick,onMounted,onBeforeUnmount} from 'vue'
import ArtIcon from './ArtIcon.vue'
import StockLotCard from './StockLotCard.vue'
import art from '@/assets/art.json'
import icons from '@/assets/icon-manifest.json'
import taxonomy from '@/assets/taxonomy.json'
import {appConfig} from '@/config'
import {session,connectSettings,useDemo} from '@/services/session'
import {request} from '@/services/request'
import {loadWorkbench,recommendations,write,history,ledger,retry,reconcileLocation,intent,saving,storageWarning,errorMessage} from '@/services/workbench'
import {quality,available,locationPath,inZone,makeCookingItem,selectionPayload,fitNames,storageNames,type Snapshot,type Place,type Lot,type Food,type Recipe,type RecipeResult,type Choices,type Cooking,type Freshness} from '@/core/workbench'
import {amount,requirePositive,purchaseTimestamp,today} from '@/core/domain'
const tab=ref('home'),drawer=ref(''),snapshot=ref<Snapshot|null>(null),places=ref<Place[]>([]),loading=ref(false),error=ref(''),notice=ref('')
const groups=Object.fromEntries(taxonomy.map(g=>[g.id,g.label]));const browse=(f:Food|undefined)=>taxonomy.find(g=>g.children.some(c=>c.names.includes(f?.canonical_name||'')))?.id||f?.category;const subclass=(f:Food|undefined)=>taxonomy.flatMap(g=>g.children).find(c=>c.names.includes(f?.canonical_name||''))?.id||''
const inventorySub=ref('all'),recipeSub=ref('all')
const nav=[['home','首页','home'],['inventory','食材库存','inventory'],['storage','冰箱分区','fridge'],['recipes','吃什么','bowl']]
const navTitle=computed(()=>nav.find(n=>n[0]===tab.value)?.[1]||'我的厨房')
const lots=computed(()=>snapshot.value?.lots.filter(available)||[]),foods=computed(()=>snapshot.value?.ingredients||[])
const stockKinds=computed(()=>new Set(lots.value.map(l=>l.ingredient_id)).size)
const attention=computed(()=>lots.value.filter(l=>quality(l).priority>0)),blocked=computed(()=>lots.value.filter(l=>quality(l).blocked))
const selected=ref<string[]>([]),pinned=ref<Record<string,string[]>>({}),expanded=ref<string[]>([]),mode=ref<'auto'|'selected'>('auto')
const search=ref(''),category=ref('all'),zone=ref('all'),recipeSearch=ref(''),recipeCategory=ref('all'),recipeZone=ref('all')
const servings=ref(2),allowMissing=ref(false),onlySelected=ref(false),matchAll=ref(true),quick=ref(false)
const showingRecommendations=ref(false),recipeError=ref('')
const filterDraft=ref({sub:'all',zone:'all',servings:2,allowMissing:false,onlySelected:false,matchAll:true,quick:false})
const selectionDock=computed(()=>tab.value==='recipes'&&mode.value==='selected'&&!showingRecommendations.value&&!!snapshot.value)
const selectedFoods=computed(()=>selected.value.map(id=>foods.value.find(f=>f.id===id)).filter((food):food is Food=>!!food))
const homeResult=ref<RecipeResult|null>(null),recipeResult=ref<RecipeResult|null>(null),recLoading=ref(false),activeRecipe=ref<Recipe|null>(null),activeBook=ref(''),activeLot=ref<Lot|null>(null)
const sessions=ref<Cooking[]>([]),events=ref<Record<string,unknown>[]>([])
const freshState=ref<Freshness['state']>('unknown'),freshNote=ref(''),freshDate=ref(''),freshTime=ref('23:59'),freshSource=ref('user'),freshCondition=ref('unknown')
const connectionUrl=ref(session.endpoint),connectionToken=ref(''),connecting=ref(false),connectionInfo=ref('')
const addSearch=ref(''),addFood=ref<Food|null>(null),addCount=ref(''),addWeight=ref(''),addDate=ref(today()),addPlace=ref(''),addEstimated=ref(false)
const locationName=ref(''),locationParent=ref(''),locationType=ref('fridge'),iconSearch=ref('')
const cookRows=ref<{lot:Lot;count:string;weight:string;suggestion?:{amount:number;unit:string}}[]>([]),cookNote=ref(''),cookEstimated=ref(false),receipt=ref<Cooking|null>(null)
const showMoreCookLots=ref(false)
const drawerTitles:Record<string,string>={
 detail:'这批食材',freshness:'新鲜度参考',add:'记一笔新食材',recipe:'菜谱与建议批次',cook:'确认实际用量',
 receipt:'本次记录已保存',location:'自定义储存位置',history:'厨房记录',connect:'连接设置',icons:'食材图鉴',
 'recipe-filters':'推荐筛选',selection:'已选食材','storage-tree':'切换分区',
}
const drawerTitle=computed(()=>drawerTitles[drawer.value])
const hasSheetFooter=computed(()=>drawer.value==='recipe-filters'||drawer.value==='add'&&!!addFood.value||drawer.value==='cook')
let recRequest=0
const selectable=computed(()=>foods.value.filter(f=>lots.value.some(l=>l.ingredient_id===f.id)))
const findFood=(l:Lot)=>foods.value.find(f=>f.id===l.ingredient_id)
const matches=(f:Food|undefined,q:string)=>!q||!!f&&[f.canonical_name,...(f.aliases||[])].some(n=>n.toLowerCase().includes(q.trim().toLowerCase()))
const visibleLots=computed(()=>lots.value.filter(l=>matches(findFood(l),search.value)&&(category.value==='all'||browse(findFood(l))===category.value)&&(inventorySub.value==='all'||subclass(findFood(l))===inventorySub.value)))
const pickerFoods=computed(()=>selectable.value.filter(f=>matches(f,recipeSearch.value)&&(recipeCategory.value==='all'||browse(f)===recipeCategory.value)&&(recipeSub.value==='all'||subclass(f)===recipeSub.value)&&lots.value.some(l=>l.ingredient_id===f.id&&inZone(l.storage_location_id,recipeZone.value,places.value))))
const addFoods=computed(()=>foods.value.filter(f=>matches(f,addSearch.value)))
const iconFoods=computed(()=>Object.entries(icons.labels).filter(([name])=>!iconSearch.value||name.includes(iconSearch.value)))
const placeOptions=computed(()=>[{id:'',label:'暂未分配'},...places.value.map(p=>({id:p.id,label:locationPath(p.id,places.value)}))])
const zoneOptions=computed(()=>[{id:'all',label:'所有分区'},{id:'unassigned',label:'暂未分配'},...places.value.map(p=>({id:p.id,label:locationPath(p.id,places.value)}))])
const tree=computed(()=>{const out:{place:Place;depth:number}[]=[];const seen=new Set<string>();function visit(parent:string|null,depth:number){for(const p of places.value.filter(x=>(x.parent_id||null)===parent)){if(seen.has(p.id))continue;seen.add(p.id);out.push({place:p,depth});visit(p.id,depth+1)}}visit(null,0);return out})
const zoneLots=computed(()=>lots.value.filter(l=>inZone(l.storage_location_id,zone.value,places.value)))
const zoneLabel=computed(()=>zoneOptions.value.find(z=>z.id===zone.value)?.label||'所有分区')
const spaces=computed(()=>places.value.filter(p=>!p.parent_id))
const activeSpace=computed(()=>spaces.value.find(p=>inZone(zone.value,p.id,places.value)))
const activeSections=computed(()=>activeSpace.value?places.value.filter(p=>p.parent_id===activeSpace.value?.id):[])
const zoneName=computed(()=>places.value.find(p=>p.id===zone.value)?.name||zoneLabel.value)
const recipeSubclasses=computed(()=>taxonomy.find(g=>g.id===recipeCategory.value)?.children||[])
const activeFilters=computed(()=>Number(allowMissing.value)+Number(quick.value)+(mode.value==='selected'
 ?Number(onlySelected.value)+Number(!matchAll.value)+Number(recipeZone.value!=='all')+Number(recipeSub.value!=='all'):0))
const foodLots=(id:string)=>lots.value.filter(l=>l.ingredient_id===id)
const qty=(n:unknown,unit:string)=>n==null?'未记录':`${Number(n)} ${unit}`
const date=(iso:string)=>iso?iso.slice(0,10).replace(/-/g,'.'):'未记录'
const time=(iso:string)=>new Date(iso).toLocaleString()
const countIn=(id:string)=>lots.value.filter(l=>inZone(l.storage_location_id,id,places.value)).length
const pickerPositions=new Map<string,number>()
const pickerKey=()=>JSON.stringify([recipeSearch.value,recipeCategory.value,recipeSub.value,recipeZone.value])
let pagePosition=0
let scrollChange=0
function recordScroll(scrollTop:number){pagePosition=scrollTop}
defineExpose({recordScroll})
function rememberPicker(){
 if(selectionDock.value)pickerPositions.set(pickerKey(),pagePosition)
}
async function scrollPage(scrollTop:number){
 const change=++scrollChange
 await nextTick()
 if(change!==scrollChange)return
 pagePosition=scrollTop
 uni.pageScrollTo({scrollTop,duration:0})
}
function restorePicker(){return scrollPage(pickerPositions.get(pickerKey())||0)}
function updatePickerFilters(update:()=>void){
 const previous=pickerKey()
 rememberPicker()
 update()
 if(previous!==pickerKey())void restorePicker()
}
const recipeSearchModel=computed({
 get:()=>recipeSearch.value,
 set:(value:string)=>updatePickerFilters(()=>{recipeSearch.value=value}),
})
function setRecipeCategory(next:string){
 if(recipeCategory.value===next)return
 updatePickerFilters(()=>{recipeCategory.value=next;recipeSub.value='all'})
}
function invalidateRecommendation(){
 recRequest++
 recLoading.value=false
 recipeResult.value=null
 recipeError.value=''
}
function navigate(next:string){
 if(next===tab.value&&!drawer.value)return
 rememberPicker()
 tab.value=next
 drawer.value=''
 error.value=''
 notice.value=''
 if(selectionDock.value)void restorePicker()
 else void scrollPage(0)
 if(next==='recipes'&&mode.value==='auto'&&!recipeResult.value&&!recLoading.value)void runRecipes()
}
function setRecipeMode(next:'auto'|'selected'){
 if(mode.value===next)return
 rememberPicker()
 invalidateRecommendation()
 mode.value=next
 showingRecommendations.value=false
 if(next==='selected')void restorePicker()
 else {void scrollPage(0);void runRecipes()}
}
function viewRecommendations(){
 if(!selected.value.length)return
 rememberPicker()
 showingRecommendations.value=true
 void scrollPage(0)
 void runRecipes()
}
function returnToPicker(){
 invalidateRecommendation()
 showingRecommendations.value=false
 void restorePicker()
}
function openRecipeFilters(){
 filterDraft.value={sub:recipeSub.value,zone:recipeZone.value,servings:servings.value,allowMissing:allowMissing.value,
  onlySelected:onlySelected.value,matchAll:matchAll.value,quick:quick.value}
 open('recipe-filters')
}
function applyRecipeFilters(){
 const draft=filterDraft.value
 if(mode.value==='selected')updatePickerFilters(()=>{recipeSub.value=draft.sub;recipeZone.value=draft.zone})
 servings.value=draft.servings
 allowMissing.value=draft.allowMissing
 onlySelected.value=draft.onlySelected
 matchAll.value=draft.matchAll
 quick.value=draft.quick
 close()
 invalidateRecommendation()
 if(mode.value==='auto')void runRecipes()
}
function chooseStorageZone(id:string){
 zone.value=id
 if(drawer.value==='storage-tree')close()
}
function open(which:string){drawer.value=which;error.value='';notice.value='';if(which==='history')loadHistory()}
function close(){if(saving.value)return;drawer.value='';error.value='';notice.value=''}
function openLot(l:Lot){activeLot.value=l;open('detail')}
function pickFood(f:Food){const old=selected.value.indexOf(f.id);if(old>=0){selected.value.splice(old,1);delete pinned.value[f.id]}else selected.value.push(f.id);invalidateRecommendation()}
function pinBatch(f:Food,l:Lot){if(!selected.value.includes(f.id))selected.value.push(f.id);const ids=pinned.value[f.id]||[];pinned.value[f.id]=ids.includes(l.id)?ids.filter(i=>i!==l.id):[...ids,l.id];invalidateRecommendation()}
function clearSelection(){selected.value=[];pinned.value={};invalidateRecommendation()}
function resetKitchenView(){
 clearSelection()
 pickerPositions.clear()
 expanded.value=[]
 showingRecommendations.value=false
 zone.value='all'
 recipeZone.value='all'
}
function choices(auto=false):Choices {return {mode:auto?'auto':mode.value,...(!auto&&mode.value==='selected'?selectionPayload(selected.value,pinned.value,lots.value):{selected_ingredient_ids:[],selected_lot_ids:[]}),selection_match:matchAll.value?'all':'any',only_selected:!auto&&mode.value==='selected'&&onlySelected.value,servings:servings.value,only_available:auto?false:!allowMissing.value,limit:auto?3:12,...(quick.value?{max_minutes:20}:{})}}
async function reload(){
 if(loading.value)return;loading.value=true;error.value='';const revision=session.revision
 try{const data=await loadWorkbench();if(revision!==session.revision)return;snapshot.value=data.snapshot;places.value=data.places;if(activeLot.value)activeLot.value=data.snapshot.lots.find(l=>l.id===activeLot.value?.id)||null
  // 不在首页放选料；自动推荐与吃什么页独立保存，避免迟到结果覆盖。
  homeResult.value=await recommendations(data.snapshot.household_id,choices(true))
 }catch(e){error.value=errorMessage(e)}finally{loading.value=false}
}
async function runRecipes(){
 if(!snapshot.value)return
 invalidateRecommendation()
 const serial=recRequest,revision=session.revision
 recLoading.value=true
 try{
  const result=await recommendations(snapshot.value.household_id,choices())
  if(serial===recRequest&&revision===session.revision)recipeResult.value=result
 }catch(e){
  if(serial===recRequest&&revision===session.revision)recipeError.value=errorMessage(e)
 }finally{if(serial===recRequest)recLoading.value=false}
}
function showRecipe(r:Recipe,result:RecipeResult|null){activeRecipe.value=r;activeBook.value=result?.catalogue_version||'';open('recipe')}
function openFreshness(){if(!activeLot.value)return;const f=activeLot.value.freshness;freshState.value=f.state;freshNote.value=f.note||'';freshSource.value=f.source==='package_label'?'package_label':'user';freshCondition.value=f.condition||'unknown';freshDate.value='';freshTime.value='23:59';if(f.reference_until){const d=new Date(f.reference_until);freshDate.value=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;freshTime.value=`${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`}open('freshness')}
async function saveFreshness(){if(!activeLot.value||!snapshot.value||saving.value)return;error.value='';try{const reference=freshDate.value?new Date(`${freshDate.value}T${freshTime.value}:00`).toISOString():null;await write(`/inventory/lots/${activeLot.value.id}/freshness`,{household_id:snapshot.value.household_id,expected_version:activeLot.value.freshness.version,state:freshState.value,reference_until:reference,source:freshSource.value,condition:freshCondition.value,note:freshNote.value},'保存新鲜度参考','PUT');await reload();notice.value='参考信息已保存，库存数量没有改变。';drawer.value='detail'}catch(e){error.value=errorMessage(e)}}
function openAdd(){addSearch.value='';addFood.value=null;addCount.value='';addWeight.value='';addDate.value=today();addPlace.value=tab.value==='storage'&&places.value.some(p=>p.id===zone.value)?zone.value:'';open('add')}
async function addBatch(){if(!snapshot.value||!addFood.value||saving.value)return;error.value='';try{const c=amount(addCount.value,'个数'),w=amount(addWeight.value,'克重');requirePositive(c,w);await write('/inventory/batches',{household_id:snapshot.value.household_id,ingredient_id:addFood.value.id,purchased_at:purchaseTimestamp(addDate.value),source_type:'manual',...(c!==undefined?{initial_count:c,quantity_unit:addFood.value.default_unit,count_confidence:'user_confirmed'}:{}),...(w!==undefined?{initial_weight_g:w,weight_confidence:addEstimated.value?'estimated':'user_confirmed'}:{}),...(addPlace.value?{storage_location_id:addPlace.value}:{})},'新增独立批次');drawer.value='';tab.value='inventory';await reload();notice.value='已入库，新采购批次独立保留。'}catch(e){error.value=errorMessage(e)}}
function openLocation(){locationName.value='';locationParent.value=places.value.some(p=>p.id===zone.value)?zone.value:'';locationType.value=places.value.find(p=>p.id===locationParent.value)?.storage_type||'other';open('location')}
async function addLocation(){if(!snapshot.value||saving.value)return;error.value='';try{const name=locationName.value.trim();if(!name)throw Error('请先填写分区名称');if(places.value.some(p=>p.name===name&&(p.parent_id||'')===locationParent.value))throw Error('这个层级已有同名分区，请换个易区分的名字');await write('/storage/locations',{household_id:snapshot.value.household_id,name,storage_type:locationType.value,parent_id:locationParent.value||null},'创建自定义分区');drawer.value='';await reload();notice.value='分区已创建；原库存和位置没有被改动。'}catch(e){error.value=errorMessage(e)}}
function startCooking(fromRecipe=false){
 const chosen=fromRecipe?activeRecipe.value?.requirements.flatMap(r=>r.allocations)||[]:[]
 const ids=fromRecipe?[...new Set(chosen.map(a=>a.lot_id))]:activeLot.value?[activeLot.value.id]:[]
 const currentLots=ids.map(id=>lots.value.find(l=>l.id===id))
 if(currentLots.some(l=>!l)){
  error.value='建议批次已经变化，请刷新库存并重新查看推荐。'
  return
 }
 cookRows.value=currentLots.filter((lot):lot is Lot=>!!lot).map(l=>{
  const a=chosen.find(a=>a.lot_id===l.id)
  return {lot:{...l,version:a?.expected_version??l.version,freshness:{...l.freshness,version:a?.expected_freshness_version??l.freshness.version}},
   count:'',weight:'',suggestion:a?{amount:a.amount,unit:a.unit}:undefined}
 })
 if(!fromRecipe){activeRecipe.value=null;activeBook.value=''}
 cookNote.value='';receipt.value=null;cookEstimated.value=false;showMoreCookLots.value=false;open('cook')
}
function addCookLot(l:Lot){if(!cookRows.value.some(r=>r.lot.id===l.id))cookRows.value.push({lot:JSON.parse(JSON.stringify(l)),count:'',weight:''})}
function fillSuggestion(row:typeof cookRows.value[number]){if(!row.suggestion)return;if(row.suggestion.unit==='g')row.weight=String(row.suggestion.amount);else row.count=String(row.suggestion.amount)}
async function confirmCooking(){if(!snapshot.value||saving.value)return;error.value='';try{const items=cookRows.value.map(r=>makeCookingItem(r.lot,r.count,r.weight,cookEstimated.value)).filter(Boolean);if(!items.length)throw Error('至少填写一项实际使用量，空白不会自动套用菜谱用量');receipt.value=await write<Cooking>('/cooking-sessions/confirm',{household_id:snapshot.value.household_id,note:cookNote.value,...(activeRecipe.value?{recipe_id:activeRecipe.value.id,catalogue_version:activeBook.value}:{}),items},'确认本次实际用量');await reload();notice.value='已记录本次用量，整餐只提交一次。';drawer.value='receipt'}catch(e){error.value=errorMessage(e)}}
async function loadHistory(){if(!snapshot.value)return;try{[sessions.value,events.value]=await Promise.all([history(snapshot.value.household_id),ledger(snapshot.value.household_id)])}catch(e){error.value=errorMessage(e)}}
async function reverseCooking(c:Cooking){if(!snapshot.value||saving.value)return;const confirmed=await new Promise<boolean>(resolve=>uni.showModal({title:'撤销这次用量？',content:'一次恢复这餐所有食材。原消耗流水会保留，不会删除历史。',confirmText:'确认撤销',cancelText:'保留记录',success:r=>resolve(r.confirm),fail:()=>resolve(false)}));if(!confirmed)return;try{await write(`/cooking-sessions/${c.id}/reverse`,{household_id:snapshot.value.household_id},'撤销整餐');await reload();await loadHistory();notice.value='已整餐撤销，原始记录仍保留。';drawer.value='history'}catch(e){error.value=errorMessage(e)}}
async function retryLast(){try{if(intent.value?.retryable)await retry();else await reconcileLocation();await reload();await loadHistory();notice.value='原操作已核对完成，没有创建新的请求标识。'}catch(e){error.value=errorMessage(e)}}
async function connect(){if(connecting.value||saving.value)return;error.value='';connectionInfo.value='';connecting.value=true;try{connectSettings(connectionUrl.value,connectionToken.value);connectionToken.value='';snapshot.value=null;homeResult.value=null;resetKitchenView();const b=await request<{database_backend:string;commit:string}>({url:'/health/build',root:true});if(b.database_backend!=='cloudbase_http')throw Error('目标不是 CloudBase HTTP 后端');session.connected=true;const d=await loadWorkbench();snapshot.value=d.snapshot;places.value=d.places;connectionInfo.value=`已连接 · 后端 ${b.commit.slice(0,7)} · ${d.snapshot.ingredients.length} 种食材`;homeResult.value=await recommendations(d.snapshot.household_id,choices(true))}catch(e){session.connected=false;error.value=errorMessage(e)}finally{connecting.value=false}}
async function switchDemo(){if(saving.value||connecting.value)return;useDemo();connectionToken.value='';snapshot.value=null;resetKitchenView();connectionInfo.value='已断开云端；演示数据与真实库存分开。';await reload()}
function pickPlace(e:{detail:{value:string|number}},kind:'add'|'parent'){
 const value=placeOptions.value[Number(e.detail.value)]?.id||''
 if(kind==='add')addPlace.value=value
 else locationParent.value=value
}
const viewportStyle=ref<Record<string,string>>({})
function measureViewport(){
 // #ifdef H5
 const viewport=window.visualViewport
 if(viewport){
  viewportStyle.value={'--viewport-offset-top':`${viewport.offsetTop}px`,
   '--keyboard-offset':`${Math.max(0,window.innerHeight-viewport.height-viewport.offsetTop)}px`}
 }
 // #endif
}
// H5 自定义按钮保留键盘入口，不影响小程序原生 tap。
function keyboard(event:any){
 // #ifdef H5
 if(!['Enter',' '].includes(event.key))return;const el=event.target as HTMLElement;const button=el.closest('[role=button]') as HTMLElement|null;if(button&&button===el&&!button.hasAttribute('disabled')){event.preventDefault();button.click()}
 // #endif
}
onMounted(()=>{
 // #ifdef H5
 window.visualViewport?.addEventListener('resize',measureViewport)
 window.visualViewport?.addEventListener('scroll',measureViewport)
 measureViewport()
 // #endif
 // #ifndef H5
 const info=uni.getSystemInfoSync()
 const menu=typeof uni.getMenuButtonBoundingClientRect==='function'?uni.getMenuButtonBoundingClientRect():undefined
 const safeBottom=info.safeAreaInsets?.bottom??(info.safeArea?Math.max(0,info.screenHeight-info.safeArea.bottom):0)
 viewportStyle.value={'--native-safe-top':`${Math.max(menu?.bottom||0,(info.statusBarHeight||0)+40)}px`,
  '--native-safe-bottom':`${safeBottom}px`}
 // #endif
 void reload()
})
onBeforeUnmount(()=>{
 // #ifdef H5
 window.visualViewport?.removeEventListener('resize',measureViewport)
 window.visualViewport?.removeEventListener('scroll',measureViewport)
 // #endif
})
</script>
<template>
<view class="shell" :class="{'has-selection-dock':selectionDock,'has-drawer':!!drawer}" :style="viewportStyle" @keydown="keyboard">
 <view class="desktop-rail"><view class="rail-brand"><image :src="art.fridge" mode="aspectFit"/><text>AI Fridge</text></view><text class="rail-sub">好好存，也好好吃。</text><view class="rail-links"><button role="button" tabindex="0" v-for="n in nav" :key="n[0]" :class="{active:tab===n[0]}" @tap="navigate(n[0])"><ArtIcon :name="n[2]"/><text>{{n[1]}}</text></button></view><view class="rail-bottom"><button role="button" tabindex="0" @tap="open('icons')"><ArtIcon name="leaf"/>食材图鉴</button><button role="button" tabindex="0" @tap="open('history')"><ArtIcon name="history"/>厨房记录</button><button role="button" tabindex="0" @tap="open('connect')"><ArtIcon name="settings"/>连接设置</button><text>手绘便签 · 私有测试版</text></view></view>
 <view class="workspace">
  <view class="topbar"><view><text class="brand">AI Fridge</text><text class="top-title">{{navTitle}}</text></view><view class="top-actions"><text class="mode-pill" :class="{cloud:session.mode==='cloud'}">{{session.mode==='demo'?'本机演示 · 不连接云端':session.connected?'云端测试厨房':'云端未连接'}}</text><button role="button" tabindex="0" class="icon-btn" aria-label="刷新库存" :disabled="loading||saving" @tap="reload"><ArtIcon name="refresh"/></button><button role="button" tabindex="0" class="icon-btn" aria-label="连接设置" @tap="open('connect')"><ArtIcon name="settings"/></button></view></view>
  <view v-if="intent" class="banner warning" @tap="open('history')">上一笔“{{intent.label}}”结果待确认，请先到厨房记录核对。<ArtIcon name="arrow" :size="18"/></view>
  <view v-if="storageWarning" class="banner warning">{{storageWarning}}</view>
  <view v-if="error&&!drawer" class="banner danger" role="alert">{{error}}</view><view v-if="notice&&!drawer" class="banner green" role="status">{{notice}}</view>
  <view v-if="loading&&!snapshot" class="empty">正在读取当前厨房…</view>
  <view v-else-if="!snapshot" class="empty card"><ArtIcon name="fridge" :size="64"/><text>还没有读到当前厨房</text><button role="button" tabindex="0" class="primary" @tap="open('connect')">检查连接</button></view>
  <view v-else>
   <template v-if="tab==='home'">
    <view class="hero">
     <view class="hero-title">今天，<text class="brush">吃点什么？</text></view>
     <image class="cat-hero" :src="art['cat-peek']" mode="aspectFit"/>
    </view>
    <view class="home-summary">
     <text><text class="strong">{{stockKinds}}</text> 种食材</text>
     <text><text class="strong">{{lots.length}}</text> 项库存</text>
     <text class="warning"><text class="strong">{{attention.length+blocked.length}}</text> 项待关注</text>
    </view>
    <view class="home-grid">
     <view class="attention-section">
      <view class="section-head">
       <view class="section-title"><ArtIcon name="clock"/>别忘了它们</view>
       <button v-if="attention.length+blocked.length>3" role="button" tabindex="0" class="text-btn" @tap="navigate('inventory')">查看库存 <ArtIcon name="arrow" :size="16"/></button>
      </view>
      <view class="note-card attention-card">
       <view v-if="!attention.length&&!blocked.length" class="empty">暂无待关注库存。</view>
       <button role="button" tabindex="0" v-for="l in [...blocked,...attention].slice(0,3)" :key="l.id" class="attention-row" @tap="openLot(l)">
        <ArtIcon :name="l.ingredient_name" food :size="38"/>
        <view><text class="strong">{{l.ingredient_name}}</text><text class="tiny muted">{{l.storage_path}}</text></view>
        <text class="tag" :class="quality(l).tone">{{quality(l).label}}</text>
       </button>
      </view>
      <text class="footnote">新鲜度仅作参考，不是食品安全保证。</text>
      <view class="entry-grid">
       <button role="button" tabindex="0" @tap="openAdd"><ArtIcon name="plus" :size="24"/><text>记录新食材</text></button>
       <button role="button" tabindex="0" @tap="navigate('storage')"><ArtIcon name="fridge" :size="24"/><text>看看冰箱</text></button>
       <button role="button" tabindex="0" @tap="open('history')"><ArtIcon name="history" :size="24"/><text>厨房记录</text></button>
       <button role="button" tabindex="0" @tap="open('icons')"><ArtIcon name="leaf" :size="24"/><text>食材图鉴</text></button>
      </view>
     </view>
     <view class="recommend-section">
      <view class="section-head">
       <view class="section-title"><ArtIcon name="bowl"/>今天做什么</view>
       <button role="button" tabindex="0" class="text-btn" @tap="navigate('recipes')">更多推荐 <ArtIcon name="arrow" :size="16"/></button>
      </view>
      <view v-if="!homeResult?.items.length" class="empty card">暂无匹配菜谱。可以先添加食材，或去「吃什么」调整条件。</view>
      <button role="button" tabindex="0" v-for="r in homeResult?.items.slice(0,2)||[]" :key="r.id" class="recipe-card note-card" @tap="showRecipe(r,homeResult)">
       <view class="recipe-art"><ArtIcon v-for="f in r.primary_ingredients.slice(0,2)" :key="f.name" :name="f.name" food :size="50"/></view>
       <view class="recipe-info">
        <text class="recipe-title">{{r.title}}</text>
        <view class="inline-tags"><text class="tag" :class="r.fit==='ready_main'?'green':'warning'">{{fitNames[r.fit]||r.fit}}</text><text class="muted small">{{r.minutes}} 分钟 · {{r.servings}} 人份</text></view>
       </view>
       <ArtIcon name="arrow" :size="16"/>
      </button>
     </view>
    </view>
   </template>

   <template v-if="tab==='inventory'">
    <view class="page-heading compact-heading">
     <view class="page-title brush">食材库存</view>
     <button role="button" tabindex="0" class="primary" @tap="openAdd"><ArtIcon name="plus" :size="18"/>记一笔食材</button>
    </view>
    <view class="searchbar"><ArtIcon name="search" :size="20"/><input v-model="search" placeholder="搜索食材或别名，如番茄、鸡蛋"/></view>
    <scroll-view class="chip-scroll" scroll-x>
     <view class="chip-track chips">
      <button role="button" tabindex="0" :class="{chosen:category==='all'}" @tap="category='all';inventorySub='all'">全部</button>
      <button role="button" tabindex="0" v-for="(label,id) in groups" :key="id" :class="{chosen:category===id}" @tap="category=String(id);inventorySub='all'">{{label}}</button>
     </view>
    </scroll-view>
    <scroll-view v-if="category!=='all'" class="chip-scroll" scroll-x>
     <view class="chip-track chips">
      <button role="button" tabindex="0" :class="{chosen:inventorySub==='all'}" @tap="inventorySub='all'">全部细类</button>
      <button role="button" tabindex="0" v-for="sub in taxonomy.find(g=>g.id===category)?.children||[]" :key="sub.id" :class="{chosen:inventorySub===sub.id}" @tap="inventorySub=sub.id">{{sub.label}}</button>
     </view>
    </scroll-view>
    <view class="section-head"><text class="muted small">{{visibleLots.length}} 个库存单元</text><button role="button" tabindex="0" class="text-btn" @tap="navigate('storage')"><ArtIcon name="location" :size="17"/>按分区查看</button></view>
    <view class="lot-grid"><StockLotCard v-for="lot in visibleLots" :key="lot.id" :lot="lot" @open="openLot"/></view>
    <view v-if="!visibleLots.length" class="empty card">没有符合筛选条件的库存。</view>
   </template>

   <template v-if="tab==='storage'">
    <view class="page-heading compact-heading">
     <view class="page-title brush">冰箱分区</view>
     <button role="button" tabindex="0" class="primary" @tap="openLocation"><ArtIcon name="plus" :size="18"/>添加空间 / 分区</button>
    </view>
    <view class="storage-controls note-card">
     <view class="storage-caption">
      <image :src="art.fridge" mode="aspectFit"/>
      <view><text class="strong">我的储存空间</text><text class="tiny muted">{{places.length}} 个位置</text></view>
      <button role="button" tabindex="0" class="storage-tree-toggle secondary" @tap="open('storage-tree')"><ArtIcon name="location" :size="17"/>切换分区</button>
     </view>
     <scroll-view class="chip-scroll" scroll-x>
      <view class="chip-track chips">
       <button role="button" tabindex="0" :class="{chosen:zone==='all'}" @tap="chooseStorageZone('all')">全部空间</button>
       <button role="button" tabindex="0" :class="{chosen:zone==='unassigned'}" @tap="chooseStorageZone('unassigned')">暂未分配</button>
       <button role="button" tabindex="0" v-for="space in spaces" :key="space.id" :class="{chosen:activeSpace?.id===space.id}" @tap="chooseStorageZone(space.id)">{{space.name}}</button>
      </view>
     </scroll-view>
     <scroll-view v-if="activeSections.length" :key="activeSpace?.id" class="chip-scroll" scroll-x>
      <view class="chip-track chips">
       <button role="button" tabindex="0" :class="{chosen:zone===activeSpace?.id}" @tap="chooseStorageZone(activeSpace?.id||'all')">整个空间</button>
       <button role="button" tabindex="0" v-for="place in activeSections" :key="place.id" :class="{chosen:inZone(zone,place.id,places)}" @tap="chooseStorageZone(place.id)">{{place.name}}</button>
      </view>
     </scroll-view>
    </view>
    <view class="section-head zone-title">
     <view><text class="section-title">{{zoneName}}</text><text class="tiny muted">{{zoneLots.length}} 个库存单元<template v-if="activeSpace"> · 含下级分区</template></text></view>
     <button role="button" tabindex="0" class="text-btn" @tap="openAdd"><ArtIcon name="plus" :size="17"/>放入食材</button>
    </view>
    <view class="lot-grid"><StockLotCard v-for="lot in zoneLots" :key="lot.id" :lot="lot" @open="openLot"/></view>
    <view v-if="!zoneLots.length" class="empty card">这个分区还没有库存。</view>
   </template>

   <template v-if="tab==='recipes'">
    <view class="page-heading compact-heading recipe-heading">
     <view class="page-title brush">吃什么</view>
     <image class="small-chef" :src="art['cat-chef']" mode="aspectFit"/>
    </view>
    <view class="segments">
     <button role="button" tabindex="0" :class="{chosen:mode==='auto'}" :aria-pressed="mode==='auto'" @tap="setRecipeMode('auto')"><ArtIcon name="bowl" :size="20"/>库存自动推荐</button>
     <button role="button" tabindex="0" :class="{chosen:mode==='selected'}" :aria-pressed="mode==='selected'" @tap="setRecipeMode('selected')"><ArtIcon name="leaf" :size="20"/>自己选食材</button>
    </view>
    <template v-if="selectionDock">
     <view class="recipe-toolbar">
      <view class="searchbar"><ArtIcon name="search" :size="20"/><input v-model="recipeSearchModel" placeholder="在库存中搜索，不限于蔬菜"/></view>
      <button role="button" tabindex="0" class="secondary" @tap="openRecipeFilters">筛选<text v-if="activeFilters"> {{activeFilters}}</text></button>
     </view>
     <scroll-view class="chip-scroll recipe-category-scroll" scroll-x>
      <view class="chip-track chips">
       <button role="button" tabindex="0" :class="{chosen:recipeCategory==='all'}" @tap="setRecipeCategory('all')">全部</button>
       <button role="button" tabindex="0" v-for="(label,id) in groups" :key="id" :class="{chosen:recipeCategory===id}" @tap="setRecipeCategory(String(id))">{{label}}</button>
      </view>
     </scroll-view>
     <view class="food-picker">
      <view v-for="f in pickerFoods" :key="f.id" class="food-choice" :class="{selected:selected.includes(f.id)}">
       <view class="food-line">
        <button role="button" tabindex="0" class="food-main" :aria-pressed="selected.includes(f.id)" @tap="pickFood(f)">
         <view class="check-square" :class="{checked:selected.includes(f.id)}"><ArtIcon v-if="selected.includes(f.id)" name="check" :size="16"/></view>
         <ArtIcon :name="f.canonical_name" food :size="40"/>
         <view><text class="strong food-name">{{f.canonical_name}}</text><text class="tiny muted">{{pinned[f.id]?.length?'已指定 '+pinned[f.id].length+' 批':foodLots(f.id).length+' 批库存'}}</text></view>
        </button>
        <button role="button" tabindex="0" class="batch-toggle" :aria-expanded="expanded.includes(f.id)" @tap="expanded=expanded.includes(f.id)?expanded.filter(id=>id!==f.id):[...expanded,f.id]">{{expanded.includes(f.id)?'收起批次':'指定采购批次'}} <ArtIcon name="arrow" :size="13"/></button>
       </view>
       <view v-if="expanded.includes(f.id)" class="batch-choices">
        <text class="tiny muted">可选多批。未指定时由推荐分配。</text>
        <button role="button" tabindex="0" v-for="l in foodLots(f.id)" :key="l.id" :class="{chosen:pinned[f.id]?.includes(l.id)}" :aria-pressed="!!pinned[f.id]?.includes(l.id)" @tap="pinBatch(f,l)">
         <ArtIcon :name="pinned[f.id]?.includes(l.id)?'check':'inventory'" :size="17"/>
         <view class="batch-details">
          <text>{{date(l.purchased_at)}} · #{{l.batch_id.slice(-6)}} · {{qty(l.current_count,l.quantity_unit||'份')}} / {{qty(l.current_weight_g,'克')}}</text>
          <text class="tiny muted">{{l.storage_path}} · {{quality(l).label}}</text>
         </view>
        </button>
       </view>
      </view>
     </view>
     <view v-if="!pickerFoods.length" class="empty card">当前筛选下没有在库食材；已选择的食材仍保留。</view>
    </template>
    <template v-else>
     <view v-if="mode==='selected'" class="results-heading">
      <button role="button" tabindex="0" class="result-back secondary" @tap="returnToPicker">返回选料</button>
      <text class="small muted">已选 {{selected.length}} 种食材</text>
     </view>
     <view v-else class="results-actions">
      <button role="button" tabindex="0" class="secondary" @tap="openRecipeFilters">筛选<text v-if="activeFilters"> {{activeFilters}}</text> · {{servings}} 人份</button>
      <button role="button" tabindex="0" class="primary" :disabled="recLoading" @tap="runRecipes">更新推荐</button>
     </view>
     <view v-if="recipeError" class="banner danger" role="alert">{{recipeError}}</view>
     <view v-if="recLoading" class="empty" role="status">正在匹配菜谱…</view>
     <view v-if="recipeResult" class="section-head">
      <view class="section-title">{{recipeResult.items.length?'找到 '+recipeResult.items.length+' 道菜':'推荐结果'}}</view>
      <text class="small muted">推荐不预留库存</text>
     </view>
     <view v-if="recipeResult&&!recipeResult.items.length" class="empty note-card">暂无符合当前条件的菜谱。可以主动打开“允许缺少主料”，或修改所选食材；系统不会偷偷放宽条件。</view>
     <view class="recipe-grid">
      <view v-for="r in recipeResult?.items||[]" :key="r.id" class="note-card recipe-tile">
       <view class="dish-illustration"><ArtIcon v-for="f in r.primary_ingredients.slice(0,3)" :key="f.name" :name="f.name" food :size="60"/></view>
       <text class="recipe-title">{{r.title}}</text>
       <view class="inline-tags"><text class="tag" :class="r.fit==='ready_main'?'green':'warning'">{{fitNames[r.fit]||'匹配状态待核'}}</text><text class="small muted">{{r.minutes}} 分钟 · {{r.servings}} 人份</text></view>
       <text class="recipe-reason">{{r.reasons.join('；')}}</text>
       <button role="button" tabindex="0" class="secondary" @tap="showRecipe(r,recipeResult)">查看做法与建议批次 <ArtIcon name="arrow" :size="15"/></button>
      </view>
     </view>
     <view v-if="recipeResult" class="footnote">24 道开发用基础模板，尚待内容审核。</view>
    </template>
   </template>
  </view>
  <view class="page-footer"><text>{{appConfig.build.slice(0,7)}} · {{session.mode==='demo'?'本机演示':'私有测试，尚未接入正式登录'}}</text></view>
 </view>
 <view class="bottom-dock">
  <view v-if="selectionDock" class="selection-bar">
   <button role="button" tabindex="0" class="selection-count" :disabled="!selected.length" :aria-disabled="!selected.length" @tap="open('selection')">
    <ArtIcon name="check" :size="19"/><text>已选 {{selected.length}} 种</text>
   </button>
   <button role="button" tabindex="0" class="primary" :disabled="!selected.length" :aria-disabled="!selected.length" @tap="viewRecommendations">查看推荐 <ArtIcon name="arrow" :size="16"/></button>
  </view>
  <view class="mobile-nav">
   <button role="button" tabindex="0" v-for="n in nav" :key="n[0]" :class="{chosen:tab===n[0]}" :aria-current="tab===n[0]?'page':undefined" @tap="navigate(n[0])"><ArtIcon :name="n[2]" :size="24"/><text>{{n[1]}}</text></button>
  </view>
 </view>
 <view v-if="drawer" class="scrim" @tap.self="close">
  <view class="sheet" :class="{'has-sheet-footer':hasSheetFooter}" role="dialog" aria-modal="true" :aria-label="drawerTitle">
   <view class="sheet-heading">
    <text class="section-title">{{drawerTitle}}</text>
    <button role="button" tabindex="0" class="icon-btn" :disabled="saving" aria-label="关闭窗口" @tap="close"><ArtIcon name="close"/></button>
   </view>
   <view v-if="error" class="banner danger sheet-feedback" role="alert">{{error}}</view>
   <view v-if="notice" class="banner green sheet-feedback" role="status">{{notice}}</view>
   <scroll-view :key="drawer" class="sheet-body" scroll-y>
    <view class="sheet-content">
    <template v-if="drawer==='recipe-filters'">
     <view class="filter-section">
      <text class="label">几个人吃</text>
      <view class="servings">
       <button role="button" tabindex="0" aria-label="减少人数" :disabled="filterDraft.servings<=1" @tap="filterDraft.servings--">−</button>
       <text>{{filterDraft.servings}} 人份</text>
       <button role="button" tabindex="0" aria-label="增加人数" :disabled="filterDraft.servings>=12" @tap="filterDraft.servings++">＋</button>
      </view>
     </view>
     <view class="filter-section">
      <text class="label">推荐条件</text>
      <view class="filter-options chips">
       <button role="button" tabindex="0" :class="{chosen:filterDraft.allowMissing}" :aria-pressed="filterDraft.allowMissing" @tap="filterDraft.allowMissing=!filterDraft.allowMissing">允许缺少主料</button>
       <button role="button" tabindex="0" :class="{chosen:filterDraft.quick}" :aria-pressed="filterDraft.quick" @tap="filterDraft.quick=!filterDraft.quick">20 分钟以内</button>
       <button v-if="mode==='selected'" role="button" tabindex="0" :class="{chosen:filterDraft.onlySelected}" :aria-pressed="filterDraft.onlySelected" @tap="filterDraft.onlySelected=!filterDraft.onlySelected">只用所选主料</button>
      </view>
      <view v-if="mode==='selected'" class="filter-options chips">
       <button role="button" tabindex="0" :class="{chosen:filterDraft.matchAll}" :aria-pressed="filterDraft.matchAll" @tap="filterDraft.matchAll=true">必须包含全部所选</button>
       <button role="button" tabindex="0" :class="{chosen:!filterDraft.matchAll}" :aria-pressed="!filterDraft.matchAll" @tap="filterDraft.matchAll=false">至少包含一种所选</button>
      </view>
     </view>
     <view v-if="mode==='selected'" class="filter-section">
      <text class="label">按存放位置浏览</text>
      <picker :range="zoneOptions" range-key="label" :value="Math.max(0,zoneOptions.findIndex(z=>z.id===filterDraft.zone))" @change="filterDraft.zone=zoneOptions[Number($event.detail.value)]?.id||'all'">
       <view class="field">{{zoneOptions.find(z=>z.id===filterDraft.zone)?.label||'所有分区'}} <text>⌄</text></view>
      </picker>
     </view>
     <view v-if="mode==='selected'&&recipeSubclasses.length" class="filter-section">
      <text class="label">按细分类浏览</text>
      <view class="filter-options chips">
       <button role="button" tabindex="0" :class="{chosen:filterDraft.sub==='all'}" @tap="filterDraft.sub='all'">全部细类</button>
       <button role="button" tabindex="0" v-for="sub in recipeSubclasses" :key="sub.id" :class="{chosen:filterDraft.sub===sub.id}" @tap="filterDraft.sub=sub.id">{{sub.label}}</button>
      </view>
     </view>
    </template>
    <template v-if="drawer==='selection'">
     <view class="section-head">
      <text class="section-title">已选 {{selected.length}} 种</text>
      <button role="button" tabindex="0" class="text-btn" :disabled="!selected.length" @tap="clearSelection();close()">清空选择</button>
     </view>
     <view v-for="food in selectedFoods" :key="food.id" class="data-row">
      <view><text class="strong">{{food.canonical_name}}</text><text class="small muted">{{pinned[food.id]?.length?'已指定 '+pinned[food.id].length+' 批':'由推荐分配批次'}}</text></view>
      <button role="button" tabindex="0" class="text-btn" @tap="pickFood(food);if(!selected.length)close()">移除</button>
     </view>
    </template>
    <template v-if="drawer==='storage-tree'">
     <view class="place-tree">
      <button role="button" tabindex="0" class="place-button" :class="{chosen:zone==='all'}" @tap="chooseStorageZone('all')"><ArtIcon name="box" :size="21"/><text class="place-name">全部空间</text><text class="count-pill">{{lots.length}}</text></button>
      <button role="button" tabindex="0" class="place-button" :class="{chosen:zone==='unassigned'}" @tap="chooseStorageZone('unassigned')"><ArtIcon name="location" :size="21"/><text class="place-name">暂未分配</text><text class="count-pill">{{countIn('unassigned')}}</text></button>
      <button role="button" tabindex="0" v-for="row in tree" :key="row.place.id" class="place-button" :class="{chosen:zone===row.place.id}" :style="{paddingLeft:12+Math.min(row.depth,4)*12+'px'}" @tap="chooseStorageZone(row.place.id)">
       <ArtIcon :name="row.place.storage_type==='freezer'?'snow':row.depth===0?'fridge':'box'" :size="21"/>
       <text class="place-name">{{row.place.name}}</text>
       <text class="count-pill">{{countIn(row.place.id)}}</text>
      </button>
     </view>
     <text class="footnote">云端已支持新增和查看位置。改名、移动、排序与删除待接入。</text>
    </template>
  <template v-if="drawer==='detail'&&activeLot"><view class="detail-hero"><ArtIcon :name="activeLot.ingredient_name" food :size="96"/><view><text class="page-title">{{activeLot.ingredient_name}}</text><text class="muted">{{date(activeLot.purchased_at)}} 购入 · #{{activeLot.batch_id.slice(-6)}}</text><text class="tag" :class="quality(activeLot).tone">{{quality(activeLot).label}}</text></view></view><view class="two-values"><view><text class="muted">剩余数量</text><text>{{qty(activeLot.current_count,activeLot.quantity_unit||'份')}}</text></view><view><text class="muted">剩余重量</text><text>{{qty(activeLot.current_weight_g,'克')}}</text></view></view><button role="button" tabindex="0" class="detail-location" @tap="zone=activeLot.storage_location_id||'unassigned';navigate('storage')"><ArtIcon name="location"/>{{activeLot.storage_path}}<ArtIcon name="arrow" :size="17"/></button><view class="data-row"><text>库存版本 / 新鲜度版本</text><text>v{{activeLot.version}} / v{{activeLot.freshness.version}}</text></view><view class="data-row"><text>参考使用日期</text><text>{{activeLot.freshness.reference_until?time(activeLot.freshness.reference_until):'未填写，不推算'}}</text></view><text class="muted small">{{activeLot.freshness.note||'尚未填写备注。新鲜度仅作参考，不是食品安全保证。'}}</text><view class="form-actions"><button role="button" tabindex="0" class="secondary" @tap="openFreshness">编辑参考状态</button><button role="button" tabindex="0" class="primary" :disabled="quality(activeLot).blocked" @tap="startCooking(false)">记录这次使用量</button></view></template>
  <template v-if="drawer==='freshness'&&activeLot"><text class="muted">只更新“{{activeLot.ingredient_name}}”这一库存单元，不改购买日期或数量。</text><view class="label">参考状态</view><view class="chips"><button role="button" tabindex="0" v-for="s in [['unknown','资料未知'],['normal','暂不优先'],['use_soon','优先使用'],['do_not_use','不宜使用']]" :key="s[0]" :class="{chosen:freshState===s[0]}" @tap="freshState=s[0] as Freshness['state']">{{s[1]}}</button></view><view class="label">参考使用日期（可留空，按本机时区）</view><view class="inline-fields"><picker mode="date" :value="freshDate||today()" @change="freshDate=$event.detail.value"><view class="field">{{freshDate||'不设置日期'}}</view></picker><picker mode="time" :value="freshTime" @change="freshTime=$event.detail.value"><view class="field">{{freshTime}}</view></picker><button role="button" tabindex="0" class="text-btn" @tap="freshDate=''">清除日期</button></view><view class="label">记录来源</view><view class="chips"><button role="button" tabindex="0" :class="{chosen:freshSource==='user'}" @tap="freshSource='user'">我的记录</button><button role="button" tabindex="0" :class="{chosen:freshSource==='package_label'}" @tap="freshSource='package_label'">包装标签</button></view><view class="label">食材状态</view><picker :range="['未知','完整','已开封','已切配','已解冻','已烹饪']" @change="freshCondition=['unknown','intact','opened','cut','thawed','cooked'][Number($event.detail.value)]"><view class="field">{{({unknown:'未知',intact:'完整',opened:'已开封',cut:'已切配',thawed:'已解冻',cooked:'已烹饪'} as Record<string,string>)[freshCondition]}}</view></picker><view class="label">备注</view><textarea class="field" v-model="freshNote" maxlength="500" placeholder="例如包装上的日期或自己想优先使用的原因"/><view class="footnote">不要将“优先使用”当成变质判断。日期和标记不会自动影响另一批食材。</view><button role="button" tabindex="0" class="primary full" :disabled="saving" @tap="saveFreshness">保存这一批的参考信息</button></template>
  <template v-if="drawer==='add'"><view v-if="!addFood" class="searchbar"><ArtIcon name="search"/><input v-model="addSearch" :cursor-spacing="20" placeholder="搜索食材名称或别名"/></view><view v-if="!addFood" class="add-food-grid"><button role="button" tabindex="0" v-for="f in addFoods" :key="f.id" @tap="addFood=f"><ArtIcon :name="f.canonical_name" food :size="52"/><text>{{f.canonical_name}}</text></button></view><template v-else><view class="chosen-food"><ArtIcon :name="addFood.canonical_name" food :size="64"/><text class="strong">{{addFood.canonical_name}}</text><button role="button" tabindex="0" class="text-btn" @tap="addFood=null">换一种</button></view><view class="inline-fields"><view class="grow"><view class="label">数量（{{addFood.default_unit}}，可留空）</view><input class="field" v-model="addCount" type="digit" :cursor-spacing="20" placeholder="未记录"/></view><view class="grow"><view class="label">重量（克，可留空）</view><input class="field" v-model="addWeight" type="digit" :cursor-spacing="20" placeholder="未记录"/></view></view><text class="footnote">至少一项大于零。不用词典参考克重替你填写实际重量。</text><view class="label">购买日期</view><picker mode="date" :value="addDate" :end="today()" @change="addDate=$event.detail.value"><view class="field">{{addDate}}</view></picker><view class="label">存放位置</view><picker :range="placeOptions" range-key="label" @change="pickPlace($event,'add')"><view class="field">{{placeOptions.find(p=>p.id===addPlace)?.label}}</view></picker><button role="button" tabindex="0" class="option-chip" :class="{chosen:addEstimated}" @tap="addEstimated=!addEstimated">重量为估算值：{{addEstimated?'是':'否'}}</button></template></template>
  <template v-if="drawer==='location'"><view class="banner green">名称、分区数量与层级由你决定，不要求每家使用同一种冰箱。</view><view class="label">位置名称</view><input class="field" v-model="locationName" maxlength="120" placeholder="例如：客厅小冰箱 / 左边抽屉"/><view class="label">放在哪个上级空间</view><picker :range="[{id:'',label:'顶层空间（新冰箱 / 储物柜）'},...places.map(p=>({id:p.id,label:locationPath(p.id,places)}))]" range-key="label" @change="pickPlace($event,'parent')"><view class="field">{{locationParent?locationPath(locationParent,places):'顶层空间（新冰箱 / 储物柜）'}}</view></picker><view class="label">储存类型</view><view class="chips"><button role="button" tabindex="0" v-for="(label,key) in storageNames" :key="key" :class="{chosen:locationType===key}" @tap="locationType=String(key)">{{label}}</button></view><text class="footnote">名称不会改变储存类型。分区可以先建立，再在新食材入库时选择；不会自动移动旧库存。</text><button role="button" tabindex="0" class="primary full" :disabled="saving" @tap="addLocation">创建这个位置</button></template>
  <template v-if="drawer==='recipe'&&activeRecipe"><view class="detail-hero"><view class="recipe-art"><ArtIcon v-for="f in activeRecipe.primary_ingredients.slice(0,2)" :key="f.name" :name="f.name" food :size="68"/></view><view><text class="page-title">{{activeRecipe.title}}</text><text class="small muted">{{activeRecipe.minutes}} 分钟 · {{activeRecipe.servings}} 人份</text><text class="tag" :class="activeRecipe.fit==='ready_main'?'green':'warning'">{{fitNames[activeRecipe.fit]}}</text></view></view><text class="banner warning small">开发用基础菜谱，尚未完成专业审核。建议用量不是实际消耗，主料足量也不代表调料已齐。</text><view class="section-title">用什么，取哪一批</view><view v-for="r in activeRecipe.requirements" :key="r.name" class="requirement"><view class="row-between"><text class="strong">{{r.name}}</text><text>{{r.required_amount}} {{r.unit==='g'?'克':r.unit}} · {{r.status==='enough'?'足量':r.status==='confirm_quantity'?'计量待确认':'不足'}}</text></view><view v-for="a in r.allocations" :key="a.lot_id" class="allocation"><ArtIcon name="location" :size="16"/><text>{{a.storage_path}} · #{{a.lot_id.slice(-6)}} · 建议 {{a.amount}} {{a.unit==='g'?'克':a.unit}}</text></view><text v-if="r.shortage_amount" class="small danger-text">还缺 {{r.shortage_amount}} {{r.unit==='g'?'克':r.unit}}</text></view><view class="label">调味料仍需核对</view><view class="chips"><text v-for="p in activeRecipe.pantry_check||[]" :key="p.name" class="tag muted">{{p.name}} · {{p.status==='not_recorded'?'未记录':'用量待核'}}</text></view><view class="label">参考做法</view><view v-for="(s,i) in activeRecipe.steps" :key="i" class="step"><text>{{i+1}}</text><view>{{s}}</view></view><text class="footnote">来源：{{activeRecipe.source}}。不同菜谱分别匹配库存，不表示可以同时做完所有候选。</text><button role="button" tabindex="0" class="primary full" :disabled="!activeRecipe.requirements.some(r=>r.allocations.length)" @tap="startCooking(true)">做完后，记录实际用量</button></template>
  <template v-if="drawer==='cook'"><view class="banner green">这一步才会更新库存。填写你实际用掉的量；空白维度不自动扣减。</view><view v-for="row in cookRows" :key="row.lot.id" class="cook-row"><view class="row-between"><view class="inline"><ArtIcon :name="row.lot.ingredient_name" food :size="42"/><text class="strong">{{row.lot.ingredient_name}} · #{{row.lot.batch_id.slice(-6)}}</text></view><button role="button" tabindex="0" class="text-btn" @tap="cookRows=cookRows.filter(r=>r.lot.id!==row.lot.id)">移除</button></view><text class="small muted">现有 {{qty(row.lot.current_count,row.lot.quantity_unit||'份')}} / {{qty(row.lot.current_weight_g,'克')}} · {{row.lot.storage_path}}</text><view class="inline-fields"><view class="grow"><text class="label">实际数量（{{row.lot.quantity_unit||'未记录'}}）</text><input class="field" type="digit" :cursor-spacing="20" v-model="row.count" :disabled="row.lot.current_count===null" placeholder="不填写则不改数量"/></view><view class="grow"><text class="label">实际重量（克）</text><input class="field" type="digit" :cursor-spacing="20" v-model="row.weight" :disabled="row.lot.current_weight_g===null" placeholder="不填写则不改重量"/></view></view><button role="button" tabindex="0" v-if="row.suggestion" class="text-btn" @tap="fillSuggestion(row)">填入建议 {{row.suggestion.amount}} {{row.suggestion.unit==='g'?'克':row.suggestion.unit}}，再按实际修改</button></view><button role="button" tabindex="0" class="secondary" :aria-expanded="showMoreCookLots" @tap="showMoreCookLots=!showMoreCookLots">{{showMoreCookLots?'收起其他批次':'再加入一批实际使用的食材'}}</button><view v-if="showMoreCookLots" class="chips"><button role="button" tabindex="0" v-for="l in lots.filter(l=>!cookRows.some(r=>r.lot.id===l.id)&&!quality(l).blocked)" :key="l.id" @tap="addCookLot(l)">{{l.ingredient_name}} #{{l.batch_id.slice(-4)}}</button></view><view class="label">备注</view><input class="field" v-model="cookNote" :cursor-spacing="20" maxlength="500" placeholder="这次做了什么？可不填"/><button role="button" tabindex="0" class="option-chip" :class="{chosen:cookEstimated}" @tap="cookEstimated=!cookEstimated">实际用量含估算：{{cookEstimated?'是':'否'}}</button><text class="footnote">提交时核对库存和新鲜度版本；有变化会拒绝并要求刷新，不会偷偷覆盖。</text></template>
  <template v-if="drawer==='receipt'&&receipt"><view class="success-block"><image :src="art['cat-chef']" mode="aspectFit"/><view><text class="page-title">库存更新好了</text><text class="muted">本次 {{receipt.items.length}} 个库存单元已一起更新。</text></view></view><view v-for="i in receipt.items" :key="i.lot_id" class="data-row"><text>#{{i.lot_id.slice(-6)}}</text><text>{{qty(i.current_count,lots.find(l=>l.id===i.lot_id)?.quantity_unit||'份')}} / {{qty(i.current_weight_g,'克')}}</text></view><button role="button" tabindex="0" class="primary full" @tap="open('history')">查看记录 / 整餐撤销</button></template>
  <template v-if="drawer==='history'"><view v-if="intent" class="banner warning"><text>待确认：{{intent.label}}。不要重新发起另一笔操作。</text><button role="button" tabindex="0" class="secondary" :disabled="saving||intent.target!==(session.mode==='demo'?'demo:v1':'cloud:'+session.endpoint)" @tap="retryLast">{{intent.retryable?'用原请求核对 / 重试':'刷新分区，核对是否已创建'}}</button></view><text class="section-title">整餐记录</text><view v-if="!sessions.length" class="empty">还没有整餐记录。</view><view v-for="c in sessions" :key="c.id" class="history-card"><view class="row-between"><text class="strong">{{c.note||'一次做饭记录'}}</text><text class="tag" :class="c.status==='reversed'?'muted':'green'">{{c.status==='reversed'?'已撤销':'已记录'}}</text></view><text class="tiny muted">{{time(c.created_at)}} · #{{c.id.slice(-6)}}</text><view v-for="i in c.items" :key="i.lot_id" class="small">{{snapshot?.lots.find(l=>l.id===i.lot_id)?.ingredient_name||'食材'}} · {{i.event.count_delta!=null?i.event.count_delta+' '+(snapshot?.lots.find(l=>l.id===i.lot_id)?.quantity_unit||''):''}} {{i.event.weight_delta_g!=null?i.event.weight_delta_g+' 克':''}}</view><button role="button" tabindex="0" v-if="c.status!=='reversed'" class="secondary" :disabled="saving||!!intent" @tap="reverseCooking(c)">撤销这餐的用量</button><text v-else class="tiny muted">已通过冲正恢复；原消耗流水仍保留。</text></view><view class="label">最近库存流水</view><view v-for="e in events.slice(0,16)" :key="String(e.id)" class="data-row small"><view><text>{{({purchase:'入库',consume:'使用',reverse:'冲正',discard:'丢弃',adjust:'校正'} as Record<string,string>)[String(e.event_type)]||e.event_type}}</text><text class="tiny muted">{{time(String(e.created_at))}}</text></view><text>{{e.count_delta??'—'}} / {{e.weight_delta_g??'—'}} 克</text></view></template>
  <template v-if="drawer==='connect'"><view class="banner green">默认演示无需任何账号。演示内容只在本机保存，不会复制到你的云端厨房。</view><button role="button" tabindex="0" class="secondary full" :disabled="saving||connecting" @tap="switchDemo">{{session.mode==='cloud'?'断开云端，回到本机演示':'使用本机演示'}}</button><template v-if="appConfig.privateTest"><view class="label">连接自己的 CloudBase 测试后端</view><text class="muted small">仅本人私有联调，不是正式用户登录。不要共享口令或公开发布这个测试环境。</text><view class="label">HTTPS 函数入口</view><input class="field" v-model="connectionUrl" :disabled="connecting||saving" placeholder="https://…app.tcloudbase.com/函数路由"/><text class="tiny muted">填写能访问 /health/build 的函数入口，不含 /api/v1。不猜测或自动修改 HTTP 网关路由。</text><view class="label">AI_FRIDGE_TEST_TOKEN</view><input class="field" v-model="connectionToken" password :disabled="connecting||saving" placeholder="仅当前会话，不保存到本机"/><text class="tiny danger-text">不是 CloudBase API Key、数据库密码或腾讯云密钥。不要把它们填到前端。</text><button role="button" tabindex="0" class="primary full" :disabled="connecting||saving" @tap="connect">{{connecting?'正在验证连接…':'验证后端并读取真实库存'}}</button></template><view v-else class="footnote">这个可双击的电脑演示包不开放联网入口。真实联调请使用同源码的私有 H5 / 小程序测试包。</view><view v-if="connectionInfo" class="banner green">{{connectionInfo}}</view><text class="footnote">H5 跨域、微信/支付宝合法域名需要分别配置；代码构建成功不等于真机联调完成。连接失败时不会显示演示数据冒充云端。</text><button role="button" tabindex="0" class="text-btn" @tap="open('icons')">查看统一图标库（105 种食材）</button></template>
  <template v-if="drawer==='icons'"><text class="muted small">105 种食材各有独立图形。相似蔬菜结合轮廓、叶梗、切面和名称区分；图标不用于鉴定食物。</text><view class="searchbar"><ArtIcon name="search"/><input v-model="iconSearch" placeholder="搜索图标名称"/></view><view class="icon-gallery"><view v-for="[name,detail] in iconFoods" :key="name"><ArtIcon :name="name" food :size="80"/><text class="strong">{{name}}</text><text class="tiny muted">{{detail}}</text></view></view></template>
    </view>
   </scroll-view>
   <view v-if="hasSheetFooter" class="sheet-footer">
    <button v-if="drawer==='recipe-filters'" role="button" tabindex="0" class="primary" @tap="applyRecipeFilters">应用筛选</button>
    <button v-else-if="drawer==='add'" role="button" tabindex="0" class="primary" :disabled="saving" @tap="addBatch">确认入库 · 新建独立批次</button>
    <button v-else role="button" tabindex="0" class="primary" :disabled="saving||!!intent" @tap="confirmCooking">{{saving?'正在提交…':'一次确认本次用量'}}</button>
   </view>
  </view>
 </view>
</view>
</template>
<style lang="scss" src="@/styles/workbench.scss"></style>
