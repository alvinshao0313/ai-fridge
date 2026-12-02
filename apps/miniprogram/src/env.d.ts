/// <reference types="vite/client" />
/// <reference types="@dcloudio/types" />
interface ImportMetaEnv { readonly VITE_PRIVATE_TEST_MODE?: string; readonly VITE_BUILD_COMMIT?: string }
declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>
  export default component
}
