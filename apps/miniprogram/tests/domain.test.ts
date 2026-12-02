import { describe,it,expect } from 'vitest'
import { amount,requirePositive,subtract,formatAmount,sumTracked,canonical,normalizeEndpoint,purchaseTimestamp } from '../src/core/domain'
import { WriteJournal, type PendingWrite } from '../src/core/journal'
describe('独立计量与输入校验',()=>{
 it.each(['-1','NaN','Infinity','1e3','0.0001','abc','1,000'])('拒绝 %s',v=>expect(()=>amount(v)).toThrow())
 it('空白不是零',()=>{expect(amount(' ')).toBeUndefined();expect(amount('0')).toBe(0);expect(formatAmount(null,'克')).toBe('未记录');expect(formatAmount(0,'克')).toBe('0 克')})
 it('支持三位小数',()=>expect(amount('12.345')).toBe(12.345))
 it('至少一个正值',()=>{expect(()=>requirePositive(0,undefined)).toThrow();expect(()=>requirePositive(undefined,0)).toThrow();expect(()=>requirePositive(undefined,1)).not.toThrow()})
 it('数量不随重量变化',()=>{expect(subtract(5,undefined)).toBe(5);expect(subtract(750,300)).toBe(450)})
 it('精度与超量',()=>{expect(subtract(0.3,0.1)).toBe(0.2);expect(()=>subtract(1,2)).toThrow();expect(()=>subtract(null,1)).toThrow()})
 it('部分未知不伪装成汇总零',()=>{expect(sumTracked([1,null])).toBeNull();expect(sumTracked([0,0])).toBe(0)})
 it('拒绝未来或非法日期',()=>{expect(()=>purchaseTimestamp('2099-01-01')).toThrow();expect(()=>purchaseTimestamp('2026-02-31')).toThrow()})
})
describe('连接边界',()=>{
 it('只接受明确的 CloudBase HTTPS 函数入口',()=>expect(normalizeEndpoint('https://test.app.tcloudbase.com/fridge/')).toBe('https://test.app.tcloudbase.com/fridge'))
 it.each(['http://test.app.tcloudbase.com','https://evil.test','https://test.app.tcloudbase.com@evil.test','https://test.app.tcloudbase.com?key=a','https://test.api.tcloudbasegateway.com','https://test.app.tcloudbase.com/api/v1','https://test.app.tcloudbase.com/../a'])('拒绝 %s',v=>expect(()=>normalizeEndpoint(v)).toThrow())
})
describe('持久化请求意图',()=>{
 function setup(){let stored:PendingWrite|null=null;return new WriteJournal({get:()=>stored,put:v=>{stored=JSON.parse(JSON.stringify(v))},clear:()=>{stored=null}})}
 it('重试复用 key、正文与目标',()=>{const j=setup(),data={count_delta:-2};const p=j.begin('demo','/events',data,'使用');data.count_delta=-9;expect(j.retry('demo').key).toBe(p.key);expect(j.retry('demo').data.count_delta).toBe(-2)})
 it('待确认时阻止第二笔写入和跨环境重试',()=>{const j=setup();j.begin('cloud:a','/events',{},'使用');expect(()=>j.begin('cloud:a','/events',{},'再次使用')).toThrow();expect(()=>j.retry('cloud:b')).toThrow()})
 it('只清除同一笔已确认请求',()=>{const j=setup();const p=j.begin('demo','/events',{},'使用');expect(()=>j.finish('wrong')).toThrow();j.finish(p.key);expect(j.current()).toBeNull()})
 it('规范正文不依赖键顺序',()=>expect(canonical({b:1,a:2})).toBe(canonical({a:2,b:1})))
})
