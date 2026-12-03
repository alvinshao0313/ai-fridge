import {it,expect} from 'vitest'
import {DemoKitchen} from '../src/core/demo'
import type {IngredientBatch,InventoryEvent} from '../src/types/inventory'
const ingredients=[{id:'tomato',canonical_name:'西红柿',aliases:['番茄'],category:'vegetable',countable:true,default_unit:'个'}]
function batch(d:DemoKitchen,key:string,count=5,weight=750){return d.write('/inventory/batches',{household_id:'demo-home',ingredient_id:'tomato',purchased_at:'2026-12-01T10:00:00+08:00',initial_count:count,initial_weight_g:weight,quantity_unit:'个',source_type:'manual'},key) as IngredientBatch}
it('按别名查标准名称',()=>expect((new DemoKitchen(ingredients).read('/ingredients',{q:'番茄'}) as unknown[]).length).toBe(1))
it('完整流程：独立入库、消耗、重复请求、冲正、流水',()=>{
 const d=new DemoKitchen(ingredients),a=batch(d,'a'),b=batch(d,'b',3,450)
 expect(a.id).not.toBe(b.id)
 const path=`/inventory/lots/${a.lots[0].id}/events`,body={event_type:'consume',count_delta:-2,weight_delta_g:-300}
 const e=d.write(path,body,'use') as InventoryEvent
 expect((d.write(path,body,'use') as InventoryEvent).id).toBe(e.id)
 expect(d.state.batches[0].lots[0]).toMatchObject({current_count:3,current_weight_g:450,version:2})
 const r=d.write(`/inventory/events/${e.id}/reverse`,{},'undo') as InventoryEvent
 expect((d.write(`/inventory/events/${e.id}/reverse`,{},'undo') as InventoryEvent).id).toBe(r.id)
 expect(d.state.batches[0].lots[0]).toMatchObject({current_count:5,current_weight_g:750,version:3})
 expect(d.state.batches[1].lots[0]).toMatchObject({current_count:3,current_weight_g:450,version:1})
 expect(d.state.events).toHaveLength(4)
 expect(d.state.events.find(x=>x.id===e.id)).toBeTruthy()
})
it('超量失败不产生部分写入',()=>{const d=new DemoKitchen(ingredients),b=batch(d,'a');expect(()=>d.write(`/inventory/lots/${b.lots[0].id}/events`,{event_type:'consume',weight_delta_g:-900},'bad')).toThrow();expect(d.state.events).toHaveLength(1);expect(d.state.batches[0].lots[0].version).toBe(1)})
it('重复 key 不同正文拒绝',()=>{const d=new DemoKitchen(ingredients);batch(d,'a');expect(()=>batch(d,'a',8)).toThrow()})
it('刷新后同一 key 仍不重复',()=>{const d=new DemoKitchen(ingredients),b=batch(d,'a');const restored=new DemoKitchen(ingredients,JSON.parse(JSON.stringify(d.state)));expect(batch(restored,'a').id).toBe(b.id);expect(restored.state.batches).toHaveLength(1)})
