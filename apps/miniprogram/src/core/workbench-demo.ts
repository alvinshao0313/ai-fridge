/** 与云端隔离的演示适配器；示例推荐在本机计算，明确不是线上验证。 */
import seed from '@/assets/demo-ingredients.json'
import catalogue from '@/assets/recipes.json'
import {canonical,operationKey,subtract,requirePositive} from './domain'
import {quality,available,locationPath,type Food,type Lot,type Snapshot,type Place,type Choices,type Cooking,type Recipe,type RecipeResult} from './workbench'
type State={schema:3;lots:Lot[];locations:Place[];cooking:Cooking[];events:Record<string,unknown>[];receipts:Record<string,{fingerprint:string;result:unknown}>}
const copy=<T>(v:T):T=>JSON.parse(JSON.stringify(v))
const now=()=>new Date().toISOString()
const rounded=(v:number)=>Math.round(v*1000)/1000
export class WorkbenchDemo {
 readonly household='demo-kitchen-v3'; foods:Food[]=seed.map((f,i)=>({...f,id:'demo-food-'+i}));state:State
 constructor(saved?:State){
  this.state=saved?.schema===3?copy(saved):{schema:3,lots:[],locations:[],cooking:[],events:[],receipts:{}}
  if(!saved){
   const zone=(id:string,name:string,type:string,parent_id:string|null=null)=>({id,household_id:this.household,name,storage_type:type,parent_id})
   this.state.locations=[zone('fridge','厨房冰箱','other'),zone('chill','冷藏室','fridge','fridge'),zone('shelf','第一层','fridge','chill'),zone('drawer','蔬菜抽屉','fridge','chill'),zone('door','门架','fridge','chill'),zone('freeze','冷冻室','freezer','fridge'),zone('pantry','常温储物柜','pantry')]
   const records:[string,number|null,number|null,string][]=[['西红柿',5,750,'drawer'],['西红柿',3,450,'shelf'],['鸡蛋',8,null,'door'],['菠菜',null,300,'drawer'],['胡萝卜',2,200,'drawer'],['豆腐',1,300,'shelf']]
   records.forEach(([name,count,weight,place],i)=>{const food=this.foods.find(f=>f.canonical_name===name)!;const date=new Date(Date.now()-(i===0?2:1)*86400000).toISOString();this.state.lots.push({id:'demo-lot-'+i,batch_id:'demo-batch-'+i,household_id:this.household,ingredient_id:food.id,ingredient_name:name,version:1,freshness:{state:i===0||i===3?'use_soon':'unknown',source:i===0||i===3?'user':'unknown',version:i===0||i===3?1:0,note:'演示数据：优先使用标记不代表真实临期'},current_count:count,current_weight_g:weight,initial_count:count,initial_weight_g:weight,quantity_unit:food.default_unit,purchased_at:date,storage_location_id:place,storage_path:locationPath(place,this.state.locations),updated_at:now()})})
  }
 }
 snapshot():Snapshot{return copy({schema_version:'recipes_cooking_v2',household_id:this.household,as_of:now(),lots:this.state.lots,ingredients:this.foods})}
 recommend(c:Choices):RecipeResult {
  const s=this.snapshot(),selectedIds=new Set(c.selected_lot_ids),selectedNames=new Set(s.lots.filter(l=>selectedIds.has(l.id)||c.selected_ingredient_ids.includes(l.ingredient_id)).map(l=>l.ingredient_name)),pinnedNames=new Set(s.lots.filter(l=>selectedIds.has(l.id)).map(l=>l.ingredient_name))
  if(c.mode==='selected'&&!selectedNames.size)throw Error('请先选择在库食材')
  const usable=s.lots.filter(l=>available(l)&&!quality(l).blocked);const items: (Recipe&{priority:number})[]=[]
  for(const r of catalogue.recipes){
   const names=r.primary_ingredients.map(n=>n.name);if(c.max_minutes&&r.minutes>c.max_minutes)continue
   const matches=[...selectedNames].filter(n=>names.includes(n));if(c.mode==='selected'&&(c.selection_match==='all'?matches.length!==selectedNames.size:!matches.length))continue
   if(c.only_selected&&names.some(n=>!selectedNames.has(n)))continue
   let priority=0,matched=0
   const requirements=r.primary_ingredients.map(need=>{
    const required=rounded(need.amount*c.servings/r.servings);let remaining=required,unknown=false
    const pool=usable.filter(l=>l.ingredient_name===need.name&&(!pinnedNames.has(need.name)||selectedIds.has(l.id))).sort((a,b)=>quality(b).priority-quality(a).priority||a.purchased_at.localeCompare(b.purchased_at))
    const allocations=[]
    for(const lot of pool){const units=need.unit==='g'||lot.quantity_unit===need.unit||(['鸡蛋','鸭蛋'].includes(need.name)&&['个','枚'].includes(need.unit)&&['个','枚'].includes(lot.quantity_unit||''));const n=need.unit==='g'?lot.current_weight_g:units?lot.current_count:null;if(n==null){unknown=true;continue}const take=Math.min(remaining,Number(n));if(take<=0)continue;remaining=rounded(remaining-take);priority=Math.max(priority,quality(lot).priority);allocations.push({lot_id:lot.id,amount:take,unit:need.unit,ingredient_name:need.name,storage_path:lot.storage_path,expected_version:lot.version,expected_freshness_version:lot.freshness.version})}
    if(pool.length)matched++;return {name:need.name,unit:need.unit,required_amount:required,status:remaining<=0?'enough':unknown?'confirm_quantity':'missing',shortage_amount:unknown?null:remaining,allocations}
   })
   const fit=requirements.some(x=>x.status==='missing')?'missing':requirements.some(x=>x.status==='confirm_quantity')?'confirm_quantity':'ready_main'
   if(!matched||c.only_available&&fit!=='ready_main')continue
   items.push({...r,servings:c.servings,requirements,fit,priority,review_status:'project_template',reasons:[...(priority?['优先使用已标记的批次']:[]),...(c.mode==='selected'?['包含所选：'+matches.join('、')]:[]),fit==='ready_main'?'主料足量，调味另核':'有缺料或用量待确认'],pantry_check:r.pantry.map(name=>({name,status:usable.some(l=>l.ingredient_name===name)?'present_amount_unchecked':'not_recorded'}))})
  }
  const rank:Record<string,number>={ready_main:0,confirm_quantity:1,missing:2};items.sort((a,b)=>rank[a.fit]-rank[b.fit]||b.priority-a.priority||a.minutes-b.minutes)
  return {items:items.slice(0,c.limit),catalogue_version:'demo-24-v3',catalogue_size:catalogue.recipes.length,read_only:true,freshness_source:'local_demo',warnings:items.length?[]:['没有符合当前条件的基础菜谱，不会自动放宽选择。']}
 }
 write(path:string,data:any,key:string,method='POST'):any {
  const fingerprint=canonical({path,data,method}),old=this.state.receipts[key];if(old){if(old.fingerprint!==fingerprint)throw Error('防重复标识冲突');return copy(old.result)}
  const before=copy(this.state);let result:any
  try {
   if(path.endsWith('/freshness')){
    const lot=this.state.lots.find(l=>path.includes('/'+l.id+'/'));if(!lot)throw Error('库存不存在');if(lot.freshness.version!==data.expected_version)throw Error('新鲜度版本已经变化，请刷新')
    lot.freshness={...data,version:lot.freshness.version+1,storage_changed:false};result={...lot.freshness,lot_id:lot.id}
   }else if(path==='/storage/locations'){
    if(!String(data.name||'').trim())throw Error('请填写分区名称');if(data.parent_id&&!this.state.locations.some(p=>p.id===data.parent_id))throw Error('上级分区不存在');result={...data,id:operationKey()};this.state.locations.push(result)
   }else if(path==='/inventory/batches'){
    const f=this.foods.find(f=>f.id===data.ingredient_id);if(!f)throw Error('食材不存在');requirePositive(data.initial_count,data.initial_weight_g)
    const l:Lot={id:operationKey(),batch_id:operationKey(),household_id:this.household,ingredient_id:f.id,ingredient_name:f.canonical_name,version:1,freshness:{state:'unknown',version:0,source:'unknown'},current_count:data.initial_count??null,current_weight_g:data.initial_weight_g??null,initial_count:data.initial_count??null,initial_weight_g:data.initial_weight_g??null,quantity_unit:data.quantity_unit||f.default_unit,purchased_at:data.purchased_at,storage_location_id:data.storage_location_id||null,storage_path:locationPath(data.storage_location_id,this.state.locations),updated_at:now()};this.state.lots.push(l);result={id:l.batch_id,lots:[l]}
    this.state.events.unshift({id:operationKey(),event_type:'purchase',created_at:now(),inventory_lot_id:l.id,count_delta:l.current_count,weight_delta_g:l.current_weight_g,note:'本批次初始入库'})
   }else if(path==='/cooking-sessions/confirm'){
    if(!data.items?.length)throw Error('请填写实际用量');if(new Set(data.items.map((i:any)=>i.lot_id)).size!==data.items.length)throw Error('库存单元重复')
    const items=data.items.map((i:any)=>{const l=this.state.lots.find(l=>l.id===i.lot_id);if(!l||l.version!==i.expected_version||l.freshness.version!==i.expected_freshness_version)throw Error('库存或新鲜度版本已变化，请刷新');if(quality(l).blocked)throw Error('这批食材需要先检查');requirePositive(i.count_used,i.weight_used_g);if(i.count_used!==undefined&&i.quantity_unit!==l.quantity_unit)throw Error('计数单位不匹配');const c=subtract(l.current_count,i.count_used),w=subtract(l.current_weight_g,i.weight_used_g);l.current_count=c;l.current_weight_g=w;l.version++;l.updated_at=now();const event={id:operationKey(),event_type:'consume',source_type:'cooking',created_at:now(),inventory_lot_id:l.id,count_delta:i.count_used===undefined?null:-i.count_used,weight_delta_g:i.weight_used_g===undefined?null:-i.weight_used_g,note:data.note};this.state.events.unshift(event);return {lot_id:l.id,version:l.version,current_count:c,current_weight_g:w,reversal_event_id:null,event}})
    result={id:operationKey(),status:'confirmed',note:data.note||'',recipe_id:data.recipe_id||null,created_at:now(),reversed_at:null,items};this.state.cooking.unshift(result)
   }else if(path.startsWith('/cooking-sessions/')&&path.endsWith('/reverse')){
    const record=this.state.cooking.find(c=>path.includes('/'+c.id+'/'));if(!record)throw Error('整餐记录不存在');if(record.status==='reversed')return copy(record)
    for(const item of record.items){const l=this.state.lots.find(l=>l.id===item.lot_id)!;if(item.event.count_delta!=null)l.current_count=rounded(Number(l.current_count)-Number(item.event.count_delta));if(item.event.weight_delta_g!=null)l.current_weight_g=rounded(Number(l.current_weight_g)-Number(item.event.weight_delta_g));l.version++;l.updated_at=now();item.version=l.version;item.current_count=l.current_count==null?null:Number(l.current_count);item.current_weight_g=l.current_weight_g==null?null:Number(l.current_weight_g);item.reversal_event_id=operationKey();this.state.events.unshift({...item.event,id:item.reversal_event_id,event_type:'reverse',created_at:now(),count_delta:item.event.count_delta==null?null:-Number(item.event.count_delta),weight_delta_g:item.event.weight_delta_g==null?null:-Number(item.event.weight_delta_g),reversed_event_id:item.event.id})}
    record.status='reversed';record.reversed_at=now();result=record
   }else throw Error('演示模式暂不支持此操作')
   this.state.receipts[key]={fingerprint,result:copy(result)};return copy(result)
  }catch(e){this.state=before;throw e}
 }
}
