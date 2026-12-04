/** 使用测试替身核对真实适配器发出的URL与鉴权；不连接用户CloudBase。 */
import {test,expect} from '@playwright/test'
const root='https://mock.app.tcloudbase.com/fridge',key='private-contract-test-token-00000000'
const h='11111111-1111-4111-8111-111111111111'
const food={id:'22222222-2222-4222-8222-222222222222',canonical_name:'西红柿',aliases:['番茄'],category:'vegetable',default_unit:'个',countable:true}
const lot={id:'33333333-3333-4333-8333-333333333333',batch_id:'44444444-4444-4444-8444-444444444444',household_id:h,ingredient_id:food.id,ingredient_name:'西红柿',version:5,freshness:{state:'use_soon',version:1,source:'user'},current_count:5,current_weight_g:750,quantity_unit:'个',purchased_at:'2026-12-01T10:00:00+08:00',storage_path:'暂未分配',storage_location_id:null}
function field(page:any,label:string){return page.locator('uni-input').filter({has:page.locator('.uni-input-placeholder').filter({hasText:label})}).locator('input')}
test('云端适配器读取v2快照并用只读POST推荐，无演示混入',async({page})=>{
 test.skip(!!process.env.FRONTEND_INLINE_PREVIEW,'容器不允许网络导航；HTTP替身端到端测试在CI实际浏览器执行')
 const seen:{path:string;method:string;data:any;headers:any}[]=[]
 await page.route(root+'/**',async route=>{
  const r=route.request()
  if(r.method()==='OPTIONS'){
   await route.fulfill({status:204,headers:{'access-control-allow-origin':'*','access-control-allow-methods':'GET,POST,PUT,OPTIONS','access-control-allow-headers':'content-type,x-ai-fridge-test-token,idempotency-key'}})
   return
  }
  const path=new URL(r.url()).pathname.replace('/fridge','')
  seen.push({path,method:r.method(),data:r.postDataJSON(),headers:r.headers()})
  let data:any
  if(path==='/health/build')data={commit:'d1810d9-test-fixture',database_backend:'cloudbase_http'}
  else if(path==='/api/v1/households')data=[{id:h}]
  else if(path==='/api/v1/inventory/snapshot')data={schema_version:'recipes_cooking_v2',household_id:h,as_of:new Date().toISOString(),lots:[lot],ingredients:[food]}
  else if(path==='/api/v1/storage/locations')data=[]
  else if(path==='/api/v1/recipes/recommendations')data={items:[],catalogue_size:24,catalogue_version:'2026-12-03.1',read_only:true,freshness_source:'server_snapshot',warnings:[]}
  else {await route.fulfill({status:404,json:{}});return}
  await route.fulfill({status:200,json:data,headers:{'access-control-allow-origin':'*'}})
 })
 await page.goto('/#/pages/home/index')
 await page.getByRole('button',{name:'连接设置',exact:true}).filter({visible:true}).click()
 await field(page,'https://…app.tcloudbase.com/函数路由').fill(root)
 await field(page,'仅当前会话，不保存到本机').fill(key)
 await page.getByRole('button',{name:'验证后端并读取真实库存',exact:true}).click()
 await expect(page.getByText('已连接 · 后端 d1810d9 · 1 种食材')).toBeVisible()
 await page.getByRole('button',{name:'关闭窗口',exact:true}).click()
 await page.locator('.mobile-nav').getByRole('button',{name:'食材库存',exact:true}).click()
 await expect(page.locator('.lot-card')).toHaveCount(1)
 await expect(page.locator('.lot-card')).toContainText('750')
 const rec=seen.find(x=>x.path.endsWith('/recipes/recommendations'))!
 expect(rec.method).toBe('POST')
 expect(rec.data.household_id).toBe(h)
 expect(rec.headers['x-ai-fridge-test-token']).toBe(key)
 expect(rec.headers['idempotency-key']).toBeUndefined()
 expect(await page.evaluate(()=>JSON.stringify(localStorage))).not.toContain(key)
 await page.screenshot({path:'test-results/cloud-adapter-mock.png',fullPage:true})
})
test('云端连接失败明确报错，不显示演示厨房假装成功',async({page})=>{
 test.skip(!!process.env.FRONTEND_INLINE_PREVIEW,'容器无网络导航；由CI运行')
 await page.route(root+'/**',route=>route.fulfill({status:503,json:{error:{code:'CLOUDBASE_HTTP_TIMEOUT'}},headers:{'access-control-allow-origin':'*'}}))
 await page.goto('/#/pages/home/index')
 await page.getByRole('button',{name:'连接设置',exact:true}).filter({visible:true}).click()
 await field(page,'https://…app.tcloudbase.com/函数路由').fill(root)
 await field(page,'仅当前会话，不保存到本机').fill(key)
 await page.getByRole('button',{name:'验证后端并读取真实库存',exact:true}).click()
 await expect(page.locator('.sheet [role=alert]')).toBeVisible()
 await page.getByRole('button',{name:'关闭窗口',exact:true}).click()
 await expect(page.getByText('还没有读到当前厨房')).toBeVisible()
 await expect(page.locator('.recipe-card')).toHaveCount(0)
})
