import { beforeEach,it,expect,vi } from 'vitest'
let callbacks:any
beforeEach(()=>{vi.resetModules();vi.stubEnv('VITE_PRIVATE_TEST_MODE','true');vi.stubGlobal('uni',{request:(o:any)=>{callbacks=o},getStorageSync:()=>null,setStorageSync:()=>{},removeStorageSync:()=>{}})})
it('切换环境后拒绝迟到的旧响应',async()=>{
 const s=await import('../src/services/session');s.connectSettings('https://test.app.tcloudbase.com/fridge','private-session-test-token-00000000000')
 const {request}=await import('../src/services/request');const response=request({url:'/ingredients'})
 s.useDemo();callbacks.success({statusCode:200,data:[{id:'cloud-only'}]})
 await expect(response).rejects.toMatchObject({code:'ENVIRONMENT_CHANGED'})
})
it('幂等冲突保留原请求，不让用户换 key 意外重复写入',async()=>{
 const s=await import('../src/services/session');s.connectSettings('https://test.app.tcloudbase.com/fridge','private-session-test-token-00000000000')
 const {request}=await import('../src/services/request');const response=request({url:'/inventory/batches',method:'POST',data:{},key:'existing-key'})
 callbacks.success({statusCode:409,data:{error:{code:'IDEMPOTENCY_CONFLICT'}}})
 await expect(response).rejects.toMatchObject({uncertain:true,code:'IDEMPOTENCY_CONFLICT'})
})
