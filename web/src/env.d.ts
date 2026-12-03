/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>
  export default component
}

interface ImportMetaEnv {
  /** 接口基地址，默认为 /api（走 vite 代理） */
  readonly VITE_API_BASE?: string
  /** 置为 '1' 时全程使用本地 Mock 数据，用于前后端并行开发 */
  readonly VITE_USE_MOCK?: string
  /** WebSocket 基地址 */
  readonly VITE_WS_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
