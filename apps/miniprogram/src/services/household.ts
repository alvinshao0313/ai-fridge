import { read } from './kitchen'
import type { Household } from '@/types/inventory'
/** 仅受控单人测试入口；不把家庭 ID 缓存成跨环境通用身份。 */
export function getDefaultHousehold(): Promise<Household> { return read<Household>('/households/default') }
