import { createSSRApp } from 'vue'
import App from './App.vue'
// App.vue 统一加载视觉样式，避免每个页面重复注入全局 CSS。
export function createApp() { const app = createSSRApp(App); return { app } }
