import { request } from './request'

export interface HouseholdSummary {
  id: string
  name: string
  created_at: string
}

/** 获取单人开发模式的默认家庭，并刷新本地缓存。
 *
 * 每次从服务端确认家庭仍然存在，避免本地数据库重置后缓存旧 ID。
 * 正式多用户版本应由登录态返回用户可访问的家庭，不再使用此开发接口。
 */
export async function getDefaultHousehold(): Promise<HouseholdSummary> {
  const household = await request<HouseholdSummary>({ url: '/households/default' })
  uni.setStorageSync('ai-fridge-household-id', household.id)
  uni.setStorageSync('ai-fridge-household-name', household.name)
  return household
}
