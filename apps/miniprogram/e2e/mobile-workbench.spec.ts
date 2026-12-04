import { expect, test, type Locator, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import type { Food, Lot, Place } from '../src/core/workbench'

const ingredientPath = new URL('../../../data/ingredients/common_ingredients.json', import.meta.url)
const ingredients: Pick<Food, 'canonical_name' | 'countable' | 'default_unit'>[] = JSON.parse(readFileSync(ingredientPath, 'utf8'))

const mobileWidths = [360, 375, 390, 414, 430]
const inset = 34
const kitchen = 'demo-kitchen-v3'
const deepZoneName = '靠窗客用冰箱底部专门存放周末备餐食材的抽屉'
const longFoodName = '周末备餐用带叶胡萝卜与家用储藏标签（长名称展示示例）'

test.skip(!!process.env.FRONTEND_INLINE_PREVIEW, '手机视口矩阵使用本地 HTTP 服务与隔离浏览器存储。')

function fixture() {
  const locations: Place[] = [
    { id: 'fridge', name: '厨房冰箱', parent_id: null, storage_type: 'fridge' },
    { id: 'chill', name: '冷藏室', parent_id: 'fridge', storage_type: 'fridge' },
    { id: 'shelf', name: '第一层', parent_id: 'chill', storage_type: 'fridge' },
    { id: 'drawer', name: deepZoneName, parent_id: 'shelf', storage_type: 'fridge' },
    { id: 'pantry', name: '常温储物柜', parent_id: null, storage_type: 'pantry' },
    ...Array.from({ length: 16 }, (_, index) => ({
      id: `spare-${index}`,
      name: `备用分区 ${index + 1}`,
      parent_id: index < 12 ? 'chill' : 'pantry',
      storage_type: index < 12 ? 'fridge' : 'pantry',
    })),
  ].map(place => ({ ...place, household_id: kitchen }))

  const lots = ingredients.slice(0, 40).map<Lot>((food, index) => {
    const place = index === 2 ? 'drawer' : index === 1 ? null : index < 26 ? 'shelf' : 'pantry'
    const path = place === 'drawer' ? `厨房冰箱 / 冷藏室 / 第一层 / ${deepZoneName}`
      : place === 'shelf' ? '厨房冰箱 / 冷藏室 / 第一层'
        : place === 'pantry' ? '常温储物柜' : '暂未分配'
    return {
      id: `mobile-lot-${index}`,
      batch_id: `mobile-batch-${index}`,
      household_id: kitchen,
      ingredient_id: `demo-food-${index}`,
      ingredient_name: index === 2 ? longFoodName : food.canonical_name,
      version: 1,
      freshness: { state: index === 0 ? 'use_soon' : 'unknown', version: 0 },
      current_count: food.countable ? 8 : null,
      current_weight_g: index === 24 ? null : 750,
      quantity_unit: food.default_unit,
      purchased_at: '2026-12-01T10:00:00+08:00',
      storage_location_id: place,
      storage_path: path,
    }
  })
  lots.push({ ...lots[0], id: 'mobile-lot-extra', batch_id: 'mobile-batch-extra', storage_location_id: 'chill', storage_path: '厨房冰箱 / 冷藏室' })
  return { schema: 3, locations, lots, cooking: [], events: [], receipts: {} }
}

async function openMobile(page: Page, width: number, useFixture = false) {
  await page.setViewportSize({ width, height: 812 })
  if (useFixture) {
    await page.addInitScript(state => {
      localStorage.setItem('ai-fridge-demo-v3', JSON.stringify({ type: 'object', data: state }))
    }, fixture())
  }
  await page.goto('/#/pages/home/index')
  await expect(page.locator('.attention-section')).toBeVisible()
  expect(await page.evaluate(() => innerWidth)).toBe(width)
}

function nav(page: Page, name: string) {
  return page.locator('.mobile-nav').getByRole('button', { name, exact: true })
}

function pick(page: Page, name: string) {
  return page.locator('.food-main').filter({ has: page.getByText(name, { exact: true }) })
}

function inputWithHint(page: Page, hint: string) {
  return page.locator('uni-input').filter({
    has: page.locator('.uni-input-placeholder').filter({ hasText: hint }),
  }).locator('input')
}

async function bounds(locator: Locator) {
  await expect(locator).toBeVisible()
  return (await locator.boundingBox())!
}

async function expectNoHorizontalOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width + 1)
}

async function expectTextWithinItsRow(text: Locator) {
  expect(await text.evaluate(el => {
    const range = document.createRange()
    range.selectNodeContents(el)
    const row = el.getBoundingClientRect()
    return Array.from(range.getClientRects()).every(rect => rect.left >= row.left - 1 && rect.right <= row.right + 1)
  })).toBe(true)
}

async function emulateSafeArea(page: Page) {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets: { bottom: inset, bottomMax: inset } })
  await expect.poll(() => page.evaluate(() => {
    const probe = document.createElement('div')
    probe.style.paddingBottom = 'env(safe-area-inset-bottom)'
    document.body.append(probe)
    const value = parseFloat(getComputedStyle(probe).paddingBottom)
    probe.remove()
    return value
  })).toBe(inset)
}

for (const width of mobileWidths) {
  test(`手机 ${width}px：首屏可选、长列表末项可点，操作区留出底部安全区`, async ({ page }) => {
    await openMobile(page, width, true)
    await emulateSafeArea(page)
    const attention = page.locator('.attention-section')
    const firstRecommendation = page.locator('.recipe-card').first()
    expect((await bounds(attention)).y).toBeLessThan((await bounds(firstRecommendation)).y)
    await expect(page.locator('.food-picker')).toHaveCount(0)
    await expectNoHorizontalOverflow(page)
    if (width === 360) await page.screenshot({ path: 'test-results/mobile/360-home.png', scale: 'css' })

    await nav(page, '吃什么').tap()
    await page.getByRole('button', { name: '自己选食材', exact: true }).tap()
    const search = page.locator('.recipe-toolbar input')
    const firstFood = page.locator('.food-main').first()
    const categoryButtons = page.locator('.recipe-category-scroll .chip-track').getByRole('button')
    const summary = page.locator('.selection-bar')
    const recommend = page.getByRole('button', { name: '查看推荐', exact: true })
    const navButton = nav(page, '吃什么')
    await expect(page.locator('.food-main')).toHaveCount(40)
    await expect(search).toBeInViewport()
    await expect(firstFood).toBeInViewport({ ratio: 1 })
    await expect(recommend).toBeDisabled()
    for (const control of [search, firstFood, recommend, navButton]) {
      expect((await bounds(control)).height).toBeGreaterThanOrEqual(44)
    }
    expect((await bounds(categoryButtons.first())).y).toBe((await bounds(categoryButtons.last())).y)
    expect((await bounds(categoryButtons.last())).x).toBeGreaterThan(width)
    expect(Number.parseFloat(await firstFood.locator('.food-name').evaluate(el => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(14)
    expect(Number.parseFloat(await firstFood.locator('.tiny').evaluate(el => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(12)
    await expectNoHorizontalOverflow(page)

    await pick(page, '西红柿').tap()
    await expect(summary).toContainText('已选 1 种')
    const barBefore = await bounds(recommend)
    const navBefore = await bounds(navButton)
    expect(barBefore.y + barBefore.height).toBeLessThanOrEqual(navBefore.y + 1)
    expect(navBefore.y + navBefore.height).toBeLessThanOrEqual(812 - inset + 1)
    if (width === 375) await page.screenshot({ path: 'test-results/mobile/375-ingredients.png', scale: 'css' })

    // 滚到页面底部，检验最后一项在底栏上方并可通过触控操作。
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
    const lastFood = page.locator('.food-main').last()
    await expect(lastFood).toBeInViewport({ ratio: 1 })
    const lastBounds = await bounds(lastFood)
    expect(lastBounds.y + lastBounds.height).toBeLessThanOrEqual(barBefore.y + 1)
    expect(Math.abs((await bounds(recommend)).y - barBefore.y)).toBeLessThanOrEqual(1)
    await lastFood.tap()
    await expect(summary).toContainText('已选 2 种')
    if (width === 430) await page.screenshot({ path: 'test-results/mobile/430-list-end.png', scale: 'css' })

    await nav(page, '冰箱分区').tap()
    const storage = page.locator('.storage-controls')
    await storage.getByRole('button', { name: '厨房冰箱', exact: true }).tap()
    await storage.getByRole('button', { name: '冷藏室', exact: true }).tap()
    await expect(page.locator('.lot-card')).toHaveCount(26)
    const longLot = page.locator('.lot-card').filter({ hasText: longFoodName })
    await expectTextWithinItsRow(longLot.locator('.lot-name'))
    await expectNoHorizontalOverflow(page)
  })
}

test('选料筛选可恢复、批次保持，浏览推荐返回原滚动位置', async ({ page }) => {
  await openMobile(page, 390, true)
  await nav(page, '吃什么').tap()
  await page.getByRole('button', { name: '自己选食材', exact: true }).tap()
  const foodChoice = page.locator('.food-choice').filter({ has: pick(page, '西红柿') })
  await foodChoice.getByRole('button', { name: '指定采购批次', exact: true }).tap()
  const batch = foodChoice.locator('.batch-choices').getByRole('button').last()
  await batch.tap()
  await expect(batch).toHaveClass(/chosen/)
  await page.screenshot({ path: 'test-results/mobile/390-batch.png', scale: 'css' })

  const search = page.locator('.recipe-toolbar input')
  await search.fill('鸡蛋')
  await pick(page, '鸡蛋').tap()
  await search.fill('用于验证空状态的搜索词')
  await expect(page.locator('.food-main')).toHaveCount(0)
  await expect(page.getByText(/当前筛选下没有在库食材/)).toBeVisible()
  await expect(page.locator('.selection-bar')).toContainText('已选 2 种')
  await search.fill('')

  const categories = page.locator('.recipe-category-scroll .chip-track')
  await categories.getByRole('button', { name: '油与调味', exact: true }).scrollIntoViewIfNeeded()
  await categories.getByRole('button', { name: '油与调味', exact: true }).tap()
  await expect(page.locator('.food-main')).toHaveCount(0)
  await categories.getByRole('button', { name: '蔬菜', exact: true }).scrollIntoViewIfNeeded()
  await categories.getByRole('button', { name: '蔬菜', exact: true }).tap()
  await page.getByRole('button', { name: /^筛选/ }).tap()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('推荐筛选')
  await dialog.getByRole('button', { name: '叶菜', exact: true }).tap()
  await dialog.getByRole('button', { name: '应用筛选', exact: true }).tap()
  await expect(page.locator('.food-main')).toHaveCount(3)
  await categories.getByRole('button', { name: '全部', exact: true }).tap()
  await expect(batch).toHaveClass(/chosen/)
  await expect(page.locator('.selection-bar')).toContainText('已选 2 种')

  await page.evaluate(() => window.scrollTo(0, 950))
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(800)
  const originalScroll = await page.evaluate(() => window.scrollY)
  await page.getByRole('button', { name: '查看推荐', exact: true }).tap()
  await expect(page.locator('.recipe-grid')).toContainText('番茄炒蛋')
  await page.getByRole('button', { name: '返回选料', exact: true }).tap()
  await expect.poll(async () => Math.abs((await page.evaluate(() => window.scrollY)) - originalScroll)).toBeLessThanOrEqual(2)
  await expect(batch).toHaveClass(/chosen/)
  await expect(page.locator('.selection-bar')).toContainText('已选 2 种')
  await nav(page, '食材库存').tap()
  const tomatoes = page.locator('.lot-card').filter({ hasText: '西红柿' })
  await expect(tomatoes).toHaveCount(2)
  await expect(tomatoes.filter({ hasText: '750 克' })).toHaveCount(2)
  await nav(page, '吃什么').tap()
  await expect.poll(async () => Math.abs((await page.evaluate(() => window.scrollY)) - originalScroll)).toBeLessThanOrEqual(2)
  await page.locator('.selection-bar').getByRole('button', { name: '已选 2 种', exact: true }).tap()
  await expect(page.getByRole('dialog')).toContainText('鸡蛋')
  await expect(page.getByRole('dialog')).toContainText('西红柿')
})

test('冰箱先看分区库存，切换树覆盖深层、空分区和未分配', async ({ page }) => {
  await openMobile(page, 414, true)
  await emulateSafeArea(page)
  await nav(page, '冰箱分区').tap()
  const storage = page.locator('.storage-controls')
  const treeToggle = storage.getByRole('button', { name: '切换分区', exact: true })
  await expect(page.locator('.place-tree')).toHaveCount(0)
  await storage.getByRole('button', { name: '厨房冰箱', exact: true }).tap()
  await storage.getByRole('button', { name: '冷藏室', exact: true }).tap()
  await expect(page.locator('.lot-card')).toHaveCount(26)
  await expect(page.locator('.lot-card').filter({ hasText: longFoodName })).toHaveCount(1)
  await treeToggle.tap()
  const tree = page.locator('.sheet .place-tree')
  await expect(tree.locator('.place-button').filter({ hasText: '备用分区' })).toHaveCount(16)
  await tree.getByRole('button', { name: new RegExp(deepZoneName) }).tap()
  const lot = page.locator('.lot-card')
  await expect(lot).toHaveCount(1)
  await expect(lot).toContainText(longFoodName)
  await expect(lot).toContainText(deepZoneName)
  await expect(lot).toContainText('750')
  await expectTextWithinItsRow(lot.locator('.lot-name'))
  await expectNoHorizontalOverflow(page)
  await page.screenshot({ path: 'test-results/mobile/414-storage.png', scale: 'css' })
  await lot.tap()
  await expect(page.getByRole('dialog')).toContainText(longFoodName)
  await page.getByRole('button', { name: '关闭窗口', exact: true }).tap()

  await treeToggle.tap()
  await tree.getByRole('button', { name: /^备用分区 16\b/ }).tap()
  await expect(page.getByText(/还没有库存/)).toBeVisible()
  await expect(page.locator('.lot-card')).toHaveCount(0)
  await storage.getByRole('button', { name: '暂未分配', exact: true }).tap()
  await expect(lot).toContainText('黄瓜')
  await expect(lot).toHaveCount(1)
})

test('矮视口仍可聚焦录入与实际用量输入，并触达提交按钮', async ({ page }) => {
  await openMobile(page, 360)
  await emulateSafeArea(page)
  // 缩短 CSS 视口检查滚动与按钮互相避让，真机软键盘需要单独验证。
  await page.setViewportSize({ width: 360, height: 500 })
  await page.getByRole('button', { name: '记录新食材', exact: true }).tap()
  await inputWithHint(page, '搜索食材名称或别名').fill('番茄')
  await page.locator('.add-food-grid').getByRole('button', { name: '西红柿', exact: true }).tap()
  const addCount = inputWithHint(page, '未记录').first()
  await addCount.tap()
  await addCount.fill('2')
  await expect(addCount).toBeFocused()
  const addButton = page.locator('.sheet-footer').getByRole('button', { name: '确认入库 · 新建独立批次' })
  await expect(addButton).toBeInViewport({ ratio: 1 })
  await expect(addCount).toBeInViewport({ ratio: 1 })
  expect((await bounds(addButton)).height).toBeGreaterThanOrEqual(44)
  await page.getByRole('button', { name: '关闭窗口', exact: true }).tap()

  await nav(page, '食材库存').tap()
  await page.locator('.lot-card').filter({ hasText: '鸡蛋' }).tap()
  await page.getByRole('button', { name: '记录这次使用量', exact: true }).tap()
  const actual = inputWithHint(page, '不填写则不改数量')
  await expect(actual).toHaveValue('')
  await actual.tap()
  await actual.fill('99')
  await expect(actual).toBeFocused()
  const confirm = page.locator('.sheet-footer').getByRole('button', { name: '一次确认本次用量', exact: true })
  await expect(confirm).toBeInViewport({ ratio: 1 })
  await expect(actual).toBeInViewport({ ratio: 1 })
  await confirm.tap()
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('使用量不能超过当前库存')
  await expect(actual).toHaveValue('99')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.setViewportSize({ width: 430, height: 812 })
  await page.screenshot({ path: 'test-results/mobile/430-actual-amount-error.png', scale: 'css' })
})
