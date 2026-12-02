import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'
import { fileURLToPath, URL } from 'node:url'
// 编译同一套页面到微信、支付宝与 H5。服务器仅用于本机预览。
export default defineConfig({ plugins:[uni()], resolve:{alias:{'@':fileURLToPath(new URL('./src',import.meta.url))}}, server:{host:'127.0.0.1',port:5173,strictPort:true} })
