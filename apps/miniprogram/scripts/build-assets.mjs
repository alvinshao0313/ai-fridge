// 生成可导入包的元信息；不包含环境变量内容或任何测试口令。
import fs from 'node:fs'
import './dependency-audit.mjs'
for (const platform of ['mp-weixin','mp-alipay','h5']) {
 const dir=`dist/build/${platform}`
 if(!fs.existsSync(dir)) throw new Error(`缺少构建输出：${platform}`)
 fs.writeFileSync(`${dir}/AI_FRIDGE_BUILD.json`,JSON.stringify({commit:process.env.VITE_BUILD_COMMIT||'development',platform,private_test:process.env.VITE_PRIVATE_TEST_MODE==='true',live_cloud_verified:false},null,2))
}
