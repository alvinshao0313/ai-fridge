import { createSSRApp } from 'vue'
import App from './App.vue'
import './styles/theme.scss'

// 创建 uni-app Vue 应用实例；微信和支付宝共用同一套业务页面。
export function createApp() {
  const app = createSSRApp(App)
  return { app }
}
