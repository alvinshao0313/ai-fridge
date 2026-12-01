import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// uni-app 插件负责将共享 Vue 页面编译到微信、支付宝等小程序平台。
export default defineConfig({
  plugins: [uni()],
})
