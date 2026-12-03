import { canonical, operationKey } from './domain'
export interface PendingWrite { key: string; target: string; path: string; data: Record<string, unknown>; label: string; createdAt: string }
export interface JournalStorage { get(): PendingWrite | null; put(value: PendingWrite): void; clear(): void }
/** 只存请求意图，不存令牌。失败后保留原 key、目标和正文，禁止静默生成另一笔写入。 */
export class WriteJournal {
  constructor(private storage: JournalStorage) {}
  current(): PendingWrite | null { return this.storage.get() }
  begin(target: string, path: string, data: Record<string, unknown>, label: string): PendingWrite {
    const old = this.current()
    if (old) throw new Error('有一笔结果未确认的操作，请先在“记录”页面处理')
    const item = { key: operationKey(), target, path, data: JSON.parse(canonical(data)), label, createdAt: new Date().toISOString() }
    this.storage.put(item)
    return item
  }
  retry(target: string): PendingWrite {
    const item = this.current()
    if (!item) throw new Error('没有待确认操作')
    if (item.target !== target) throw new Error('待确认操作属于另一环境，请先切回原环境')
    return item
  }
  finish(key: string): void {
    if (this.current()?.key !== key) throw new Error('请求标识不一致，保留记录以便核对')
    this.storage.clear()
  }
}
