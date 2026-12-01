import { request } from './request'

export interface HouseholdSummary {
  id: string
  name: string
  created_at: string
}

/** 获取本地单人开发模式的默认家庭，并缓存家庭 ID。
 *
 * 正式多用户版本应由登录态返回用户可访问的家庭，不再使用此开发接口。
 */
export async function getDefaultHousehold(): Promise<HouseholdSummary> {
  const cachedId = uni.getStorageSync('ai-fridge-household-id')
  const cachedName = uni.getStorageSync('ai-fridge-household-name')
  if (cachedId) {
    return { id: String(cachedId), name: String(cachedName || '我的厨房'), created_at: '' }
  }
  const household = await request<HouseholdSummary>({ url: '/households/default' })
  uni.setStorageSync('ai-fridge-household-id', household.id)
  uni.setStorageSync('ai-fridge-household-name', household.name)
  return household
}
