/**
 * 请求层：统一响应解包 + 错误码映射 + 未登录跳转 + 智能体降级识别。
 *
 * ⚠️ 契约尚未定稿（见《接口契约冲突与裁决》）：
 * 需求文档写的是 `{code:0, message, data}`，后端最新的《核心接口设计说明书》
 * 写的是 `{code:200, msg, data, bizCode}`。本文件对两种外壳都兼容，
 * 等团队裁决后把 COMPAT 注释块删掉、只留一种即可。
 */
import axios, { type AxiosRequestConfig, type AxiosError } from 'axios'
import { ApiCode, type ApiResp, type Paged } from '@/types/api'
import { ApiError } from './error'
import { getToken } from '@/utils/token'

/** 兼容旧引用路径：页面从 '@/api/request' 导入 ApiError 仍然可用 */
export { ApiError } from './error'

/** 未登录处理器，由 main.ts 注入，避免 request 层直接依赖 router */
let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

/** 成功码兼容：0（需求文档口径）/ 200（接口文档口径） */
const OK_CODES = new Set([0, 200])

/** 上游不可用（大模型超时/异常）：走降级而不是报错 */
const UPSTREAM_CODES = new Set([502, 503, 504])

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE ?? '/api',
  timeout: 8000,
  // Cookie 与 Bearer 同时兼容：后端若用 httpOnly Cookie，这行负责带上；
  // 若用 Bearer JWT，下面的请求拦截器补 Authorization 头。
  // 定稿后删掉没用的那半边（见 utils/token.ts 的说明）。
  withCredentials: true,
})

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (res) => {
    const body = res.data as Partial<ApiResp<unknown>> & { msg?: string }

    // 非标准外壳（例如直接返回数组）时原样返回
    if (!body || typeof body.code !== 'number') return res.data as never

    const text = body.msg ?? body.message ?? '请求失败'

    if (OK_CODES.has(body.code)) {
      return body.data as never
    }

    if (body.code === ApiCode.UNAUTHORIZED) onUnauthorized?.()

    throw new ApiError(body.code, text, body.bizCode, body.traceId)
  },
  (err: AxiosError<Partial<ApiResp<unknown>> & { msg?: string }>) => {
    // 网络错误 / 超时：折算成 504（上游超时），交给页面走降级分支
    if (!err.response) {
      const timedOut = err.code === 'ECONNABORTED'
      throw new ApiError(
        timedOut ? 504 : ApiCode.UNAVAILABLE,
        timedOut ? '请求超时，请稍后重试' : '网络连接失败，请检查网络后重试',
      )
    }

    const { status, data } = err.response
    if (status === 401) onUnauthorized?.()

    const code = typeof data?.code === 'number' ? data.code : status
    const text = data?.msg ?? data?.message ?? `请求失败（${status}）`
    throw new ApiError(code, text, data?.bizCode, data?.traceId)
  },
)

/** 统一入口：响应拦截器已把外壳剥掉，故此处断言为 T */
export function request<T>(config: AxiosRequestConfig): Promise<T> {
  return http.request(config) as unknown as Promise<T>
}

/**
 * 分页兼容：`{items,size}`（旧口径）与 `{list,pageSize}`（接口文档口径）都接受，
 * 统一成内部使用的 `Paged<T>`。定稿后删掉另一个分支。
 */
export function toPaged<T>(raw: unknown): Paged<T> {
  const d = (raw ?? {}) as {
    items?: T[]
    list?: T[]
    total?: number
    page?: number
    size?: number
    pageSize?: number
  }
  const items = d.items ?? d.list ?? []
  return {
    items,
    total: d.total ?? items.length,
    page: d.page ?? 1,
    pageSize: d.size ?? d.pageSize ?? items.length,
  }
}

export { UPSTREAM_CODES }
export default http
