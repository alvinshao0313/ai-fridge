// 依赖风险报告只用于开发者审查；不自动运行 audit fix --force 改坏编译器约束。
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
const result = spawnSync('npm', ['audit', '--json'], { encoding: 'utf8' })
fs.mkdirSync('../../frontend-artifacts', { recursive: true })
fs.writeFileSync('../../frontend-artifacts/dependency-audit.json', result.stdout || '{}')
if (result.stdout) {
  try { const data=JSON.parse(result.stdout); console.log('依赖审查摘要：', JSON.stringify(data.metadata?.vulnerabilities || data.error || {})) } catch { console.log('依赖审查未返回有效 JSON，请查看报告') }
}
