import type { ProductStatus, TradeStatus, ContactExchangeStatus } from '@/types/api'

/**
 * 状态文案的单一来源。
 * 枚举值以《数据库设计说明》3.2.4「状态枚举映射」为准，
 * 修改枚举只需改这里，避免各页面各写一套中文。
 */
export const productStatusText: Record<ProductStatus, string> = {
  draft: '草稿',
  on_sale: '在售',
  reserved: '已预订',
  sold: '已售出',
  removed: '已下架',
}

export const tradeStatusText: Record<TradeStatus, string> = {
  pending: '待确认',
  confirmed: '已确认',
  completed: '已完成',
  cancelled: '已取消',
  rejected: '已拒绝',
  aborted: '已中止',
}

export const contactStatusText: Record<ContactExchangeStatus, string> = {
  none: '未申请',
  pending: '待对方同意',
  accepted: '已同意',
  closed: '已关闭',
}

/** 商品是否还能发起交易 */
export function canTrade(status: ProductStatus) {
  return status === 'on_sale'
}

/** 商品是否已结束（列表里降透明度用） */
export function isFinished(status: ProductStatus) {
  return status === 'sold' || status === 'removed'
}
