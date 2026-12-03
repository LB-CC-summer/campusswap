/**
 * 业务异常：页面按 code / bizCode 决定界面表现。
 * 单独成文件是为了避免 request ↔ types 循环依赖。
 */
export class ApiError extends Error {
  /** HTTP 同义业务码：200 成功 / 400 / 401 / 403 / 404 / 409 / 429 / 500 / 502 / 504 */
  code: number
  /** 细分业务原因，如 PRODUCT_LOCKED、ORDER_DUPLICATED */
  bizCode?: string
  traceId?: string

  constructor(code: number, message: string, bizCode?: string, traceId?: string) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.bizCode = bizCode
    this.traceId = traceId
  }

  /** 商品已被预订 / 重复提交：刷新数据后提示，不弹通用错误（AC-10） */
  get isConflict() {
    return this.code === 409
  }

  /** 抢单失败的具体原因，用于区分两种 409 */
  get isProductLocked() {
    return this.bizCode === 'PRODUCT_LOCKED'
  }

  get isOrderDuplicated() {
    return this.bizCode === 'ORDER_DUPLICATED'
  }

  /** 频率超限（AC-16） */
  get isRateLimited() {
    return this.code === 429
  }

  /** 智能体或上游不可用：页面走降级横幅，而不是报错（AC-13） */
  get isAgentUnavailable() {
    return this.code === 502 || this.code === 503 || this.code === 504
  }
}
