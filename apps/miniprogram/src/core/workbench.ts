/** 页面与 CloudBase v2 的共同契约；数值不从密度推断，日期不是食品安全结论。 */
import { amount, requirePositive, subtract } from './domain'
export interface Food {id:string; canonical_name:string; category:string; aliases?:string[]; default_unit:string; countable:boolean}
export interface Freshness {state:'unknown'|'normal'|'use_soon'|'do_not_use';version:number;source?:string;reference_until?:string|null;note?:string;condition?:string;storage_changed?:boolean}
export interface Lot {id:string;batch_id:string;household_id:string;ingredient_id:string;ingredient_name:string;version:number;freshness:Freshness;current_count:number|string|null;current_weight_g:number|string|null;quantity_unit:string|null;initial_count?:number|null;initial_weight_g?:number|null;purchased_at:string;storage_path:string;storage_type?:string|null;storage_location_id:string|null;updated_at?:string}
export interface Place {id:string;household_id:string;name:string;parent_id?:string|null;storage_type:string}
export interface Snapshot {schema_version:string;household_id:string;as_of:string;lots:Lot[];ingredients:Food[]}
export interface Allocation {lot_id:string;amount:number;unit:string;ingredient_name:string;storage_path:string;expected_version:number;expected_freshness_version:number}
export interface Requirement {name:string;unit:string;required_amount:number;status:string;shortage_amount:number|null;allocations:Allocation[]}
export interface Recipe {id:string;title:string;minutes:number;servings:number;primary_ingredients:{name:string;amount:number;unit:string}[];pantry:string[];steps:string[];source:string;requirements:Requirement[];fit:string;reasons:string[];review_status?:string;pantry_check?:{name:string;status:string}[]}
export interface RecipeResult {items:Recipe[];catalogue_version:string;catalogue_size:number;read_only:boolean;freshness_source:string;warnings:string[]}
export interface Choices {mode:'auto'|'selected';selected_ingredient_ids:string[];selected_lot_ids:string[];selection_match:'all'|'any';only_selected:boolean;servings:number;only_available:boolean;limit:number;max_minutes?:number}
export interface CookingItem {lot_id:string;expected_version:number;expected_freshness_version:number;count_used?:number;weight_used_g?:number;quantity_unit?:string;confidence:'user_confirmed'|'estimated'}
export interface Cooking {id:string;status:string;created_at:string;reversed_at:string|null;note:string;recipe_id:string|null;items:{lot_id:string;version:number;current_count:number|null;current_weight_g:number|null;reversal_event_id:string|null;event:Record<string,unknown>}[]}
export const groups:Record<string,string>={vegetable:'蔬菜',fruit:'水果',meat:'肉类',seafood:'水产',dairy_egg:'蛋奶',soy:'豆制品',staple:'主食',seasoning:'调味'}
export const storageNames:Record<string,string>={fridge:'冷藏',freezer:'冷冻',pantry:'常温',other:'其他'}
export const fitNames:Record<string,string>={ready_main:'主料足量',missing:'需要补充主料',confirm_quantity:'用量待确认'}
export function available(lot:Lot):boolean {return Number(lot.current_count||0)>0||Number(lot.current_weight_g||0)>0}
export function quality(lot:Lot,now=Date.now()):{label:string;tone:string;priority:number;blocked:boolean} {
 const f=lot.freshness||{state:'unknown',version:0}
 if(f.state==='do_not_use')return {label:'不宜使用',tone:'danger',priority:0,blocked:true}
 if(f.reference_until&&new Date(f.reference_until).getTime()<=now)return {label:'超过参考日期 · 待检查',tone:'danger',priority:0,blocked:true}
 if(f.storage_changed)return {label:'位置变化 · 请复核',tone:'warning',priority:0,blocked:true}
 if(f.state==='use_soon')return {label:'优先使用',tone:'warning',priority:3,blocked:false}
 if(f.reference_until&&new Date(f.reference_until).getTime()-now<=2*86400000)return {label:'临近参考日期',tone:'warning',priority:2,blocked:false}
 return {label:f.state==='normal'?'已记录状态':f.reference_until?'已设参考日期':'新鲜度待补充',tone:f.state==='normal'?'green':'muted',priority:0,blocked:false}
}
export function locationPath(id:string|null,places:Place[]):string {
 if(!id)return '暂未分配';const names:string[]=[];const seen=new Set<string>();let current=places.find(x=>x.id===id)
 while(current&&!seen.has(current.id)){seen.add(current.id);names.unshift(current.name);current=places.find(x=>x.id===current?.parent_id)}
 return names.join(' / ')||'位置资料待补全'
}
export function inZone(id:string|null,zone:string,places:Place[]):boolean {
 if(zone==='all')return true;if(zone==='unassigned')return !id
 const seen=new Set<string>();let current=id
 while(current&&!seen.has(current)){if(current===zone)return true;seen.add(current);current=places.find(p=>p.id===current)?.parent_id||null}return false
}
export function makeCookingItem(lot:Lot,count:string,weight:string,estimated=false):CookingItem|null {
 const c=amount(count,'实际个数'),w=amount(weight,'实际克重')
 if((c===undefined||c===0)&&(w===undefined||w===0))return null
 requirePositive(c,w);subtract(lot.current_count,c);subtract(lot.current_weight_g,w)
 if(quality(lot).blocked)throw Error(`${lot.ingredient_name}需要先检查状态，不能提交`)
 return {lot_id:lot.id,expected_version:lot.version,expected_freshness_version:lot.freshness.version,...(c!==undefined?{count_used:c,quantity_unit:lot.quantity_unit||undefined}:{}),...(w!==undefined?{weight_used_g:w}:{}),confidence:estimated?'estimated':'user_confirmed'}
}
/** “只指定某批”与“选整种食材”互斥，避免不知不觉扩大范围。 */
export function selectionPayload(selected:string[],pinned:Record<string,string[]>,lots:Lot[]):Pick<Choices,'selected_ingredient_ids'|'selected_lot_ids'> {
 const known=new Set(lots.filter(available).map(l=>l.ingredient_id));if(selected.some(id=>!known.has(id)))throw Error('所选食材已无库存，请刷新后重选')
 const explicit:string[]=[];for(const food of selected){for(const id of pinned[food]||[]){if(!lots.some(l=>l.id===id&&l.ingredient_id===food&&available(l)))throw Error('指定批次已变化，请重新选择');explicit.push(id)}}
 return {selected_ingredient_ids:selected.filter(id=>!(pinned[id]||[]).length),selected_lot_ids:explicit}
}
