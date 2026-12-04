/** 真实 API 适配：只在用户明确连接后调用，不混入演示数据，不自动迁移。 */
import {ref} from 'vue'
import {request,ApiError} from './request'
import {session,target} from './session'
import {operationKey,canonical} from '@/core/domain'
import {WorkbenchDemo} from '@/core/workbench-demo'
import type {Snapshot,Place,Choices,RecipeResult,Cooking} from '@/core/workbench'
const STORAGE='ai-fridge-demo-v3',PENDING='ai-fridge-pending-v3'
export interface Intent {key:string;target:string;method:'POST'|'PUT';path:string;body:Record<string,unknown>;label:string;retryable:boolean}
const restored=()=>{try{return uni.getStorageSync(PENDING)||null}catch{return null}}
export const intent=ref<Intent|null>(restored()),saving=ref(false),storageWarning=ref('')
let demo:WorkbenchDemo|undefined
function local(){if(!demo){let old;try{old=uni.getStorageSync(STORAGE)}catch{}demo=new WorkbenchDemo(old||undefined)}return demo}
function persistDemo(){if(typeof window!=='undefined'&&(window as unknown as {__AF_MEMORY_ONLY__?:boolean}).__AF_MEMORY_ONLY__)storageWarning.value='浏览器不允许保存：本次演示仅保留到页面关闭。';try{uni.setStorageSync(STORAGE,local().state)}catch{storageWarning.value='浏览器不允许保存：本次演示仅保留到页面关闭。'}}
export async function loadWorkbench():Promise<{snapshot:Snapshot;places:Place[]}> {
 if(typeof window!=='undefined'&&(window as unknown as {__AF_MEMORY_ONLY__?:boolean}).__AF_MEMORY_ONLY__)storageWarning.value='浏览器不允许保存：本次演示仅保留到页面关闭。'
 if(session.mode==='demo')return {snapshot:local().snapshot(),places:JSON.parse(JSON.stringify(local().state.locations))}
 if(!session.connected)throw Error('请先完成私有连接检查')
 const homes=await request<{id:string}[]>({url:'/households'});if(homes.length!==1)throw Error('当前私有版需要恰好一个已存在厨房；不会自动创建或替你选择其他厨房')
 const [snapshot,places]=await Promise.all([request<Snapshot>({url:'/inventory/snapshot',data:{household_id:homes[0].id}}),request<Place[]>({url:'/storage/locations',data:{household_id:homes[0].id}})])
 if(snapshot.schema_version!=='recipes_cooking_v2'||snapshot.household_id!==homes[0].id)throw Error('快照版本或厨房范围不符，已停止载入')
 if(snapshot.lots.some(l=>l.household_id!==homes[0].id)||places.some(p=>p.household_id!==homes[0].id))throw Error('返回数据的厨房范围不一致')
 return {snapshot,places}
}
export async function recommendations(household_id:string,choices:Choices):Promise<RecipeResult>{
 if(session.mode==='demo')return local().recommend(choices)
 const result=await request<RecipeResult>({url:'/recipes/recommendations',method:'POST',data:{household_id,...choices},write:false})
 if(!Array.isArray(result.items)||result.read_only!==true||result.freshness_source!=='server_snapshot')throw Error('推荐响应契约不匹配')
 return result
}
export async function history(household_id:string):Promise<Cooking[]>{return session.mode==='demo'?JSON.parse(JSON.stringify(local().state.cooking)):request({url:'/cooking-sessions',data:{household_id}})}
export async function ledger(household_id:string):Promise<Record<string,unknown>[]>{return session.mode==='demo'?JSON.parse(JSON.stringify(local().state.events)):request({url:'/inventory/events',data:{household_id,limit:100}})}
function saveIntent(value:Intent|null){if(value)uni.setStorageSync(PENDING,value);else uni.removeStorageSync(PENDING);intent.value=value}
async function send<T>(item:Intent):Promise<T>{
 if(saving.value)throw Error('正在提交，请勿重复点击');if(item.target!==target())throw Error('待确认操作属于另一环境，请切回原环境核对')
 saving.value=true
 const originalMode=session.mode
 try{
  let result:any
  if(session.mode==='demo'){result=local().write(item.path,item.body,item.key,item.method);persistDemo()}
  else result=await request({url:item.path,method:item.method,data:item.body,key:item.key,write:true})
  const valid=item.path.endsWith('/freshness')?result&&result.lot_id&&Number.isInteger(result.version):result&&result.id
  if(!valid)throw new ApiError('服务端响应无法确认，保留原操作以便核对','INVALID_RESPONSE',502,true)
  saveIntent(null);return result as T
 }catch(e){
  if(originalMode==='demo'||e instanceof ApiError&&!e.uncertain&&e.status>=400&&e.status<500)saveIntent(null)
  throw e
 }finally{saving.value=false}
}
export async function write<T>(path:string,body:Record<string,unknown>,label:string,method:'POST'|'PUT'='POST'):Promise<T>{
 if(intent.value)throw Error('有一笔结果未确认的操作，请先到记录页面核对，不能新建第二笔')
 const item:Intent={key:operationKey(),target:target(),method,path,body:JSON.parse(canonical(body)),label,retryable:path!=='/storage/locations'}
 // 先持久化意图再发请求；无法落盘时不发送云端写入。
 saveIntent(item);return send(item)
}
export function retry<T>():Promise<T>{if(!intent.value)throw Error('没有待确认操作');if(!intent.value.retryable)throw Error('该位置创建接口不支持幂等重试，请先刷新分区核对');return send<T>(intent.value)}
export async function reconcileLocation():Promise<void>{
 const i=intent.value;if(!i||i.path!=='/storage/locations'||i.target!==target())throw Error('没有当前环境的位置待确认操作')
 const {places}=await loadWorkbench();const found=places.filter(p=>p.name===i.body.name&&(p.parent_id||null)===(i.body.parent_id||null)&&p.storage_type===i.body.storage_type)
 if(found.length!==1)throw Error('暂无法唯一确认创建结果，请保留待确认记录，勿重复创建')
 saveIntent(null)
}
export const errorMessage=(e:unknown)=>e instanceof Error?e.message:'操作未完成，请检查连接'
