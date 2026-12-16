/**
 * beta 两个新接口的 Mock：定价建议、文案生成。
 *
 * 单独成文件的原因：`api/index.ts` 已经背着整个 alpha 的 mock，再往里塞两段
 * 价格聚合与文本解析会没法读。这两个只服务发布页，删起来也干净。
 *
 * Mock 的定位是**模拟后端行为**，不是造一个好看的结果：
 * - 定价按契约 2.4 的四级降级链算，样本不足就老实返回 null；
 * - 文案按契约 3.4 的规则拼装，没有模型，所以 `degraded` 恒为 true。
 */
import { ApiError } from '@/api/error'
import { ApiCode, CONDITION_LEVELS } from '@/types/api'
import type {
  AttributeValue,
  ConditionLevel,
  CopyAsk,
  CopyDraft,
  PricingComparable,
  PricingSuggest,
} from '@/types/api'
import { mockCampuses } from './data'

/** 父类目 id：定价接口必须传二级，传一级后端返回 400，不自动下钻 */
const TOP_CATEGORY_IDS = [1, 2, 3, 4, 5]

/**
 * 每个二级类目的基准价（按「九成新」定），其余档位按成色系数折算。
 * 这个池子只为演示能出结果——集市里只有 8 条商品，按真实数据算永远是样本不足。
 */
const BASE_PRICE: Record<number, number> = {
  6: 220, // 电脑外设
  7: 900, // 手机平板
  8: 30, // 专业课教材
  9: 25, // 公共课教材
  3: 35, // 生活
  4: 300, // 运动
  5: 50, // 其他
}

/** 各档样本条数：全新只有 1 条，用来演示「成色样本不足 → 退回全部成色」 */
const SAMPLE_COUNT: Record<ConditionLevel, number> = {
  全新: 1,
  几乎全新: 2,
  九成新: 4,
  八成新: 3,
  七成新: 3,
  有使用痕迹: 2,
}

const CONDITION_FACTOR: Record<ConditionLevel, number> = {
  全新: 1,
  几乎全新: 0.88,
  九成新: 0.76,
  八成新: 0.64,
  七成新: 0.52,
  有使用痕迹: 0.4,
}

interface SampleRow {
  price: number
  condition: ConditionLevel
}

/** 固定样本池：同一条样本每次价格一致，否则刷新页面价格就变，演示时会显得不可信 */
const samplePool = (categoryId: number): SampleRow[] => {
  const base = BASE_PRICE[categoryId] ?? 100
  return CONDITION_LEVELS.flatMap((condition) =>
    Array.from({ length: SAMPLE_COUNT[condition] }, (_, i) => ({
      // ±4% 的固定扰动，避免所有价格都是整齐的倍数
      price: Math.max(1, Math.round(base * CONDITION_FACTOR[condition] * (0.96 + i * 0.04))),
      condition,
    })),
  )
}

/** 分位数：P25 / P50 / P75 用小样本线性插值，和契约口径一致 */
function quantile(sorted: number[], p: number): number | null {
  if (!sorted.length) return null
  const idx = (sorted.length - 1) * p
  const lo = Math.floor(idx)
  const hi = Math.ceil(idx)
  return Math.round(sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo))
}

export function mockPricingSuggest(params: {
  categoryId: number
  campusId: number
  condition?: ConditionLevel | null
}): PricingSuggest {
  const { categoryId, condition } = params

  if (TOP_CATEGORY_IDS.includes(categoryId)) {
    throw new ApiError(ApiCode.BAD_REQUEST, '请选择细分分类后再估价', 'INVALID_PARAM')
  }

  const pool = samplePool(categoryId)

  // 降级链按契约 2.4：成色维度门槛 3 条，校区维度门槛 5 条，两级阈值不一样
  let rows: SampleRow[]
  let conditionFallback = false
  const scope: PricingSuggest['scope'] = 'campus'

  if (condition) {
    const byCondition = pool.filter((r) => r.condition === condition)
    if (byCondition.length >= 3) {
      // 第 1 级命中：类目 + 校区 + 成色
      rows = byCondition
    } else {
      // 第 2 级：成色样本不够，退回全部成色，但要够 5 条
      rows = pool
      conditionFallback = true
      if (rows.length < 5) {
        return {
          suggested: null,
          low: null,
          high: null,
          sampleSize: rows.length,
          scope,
          condition,
          conditionFallback,
          comparable: [],
          reason: 'SAMPLE_TOO_SMALL',
        }
      }
    }
  } else {
    rows = pool
    if (rows.length < 5) {
      return {
        suggested: null,
        low: null,
        high: null,
        sampleSize: rows.length,
        scope,
        condition: null,
        conditionFallback: false,
        comparable: [],
        reason: 'SAMPLE_TOO_SMALL',
      }
    }
  }

  const prices = rows.map((r) => r.price).sort((a, b) => a - b)
  const suggested = quantile(prices, 0.5)
  const low = quantile(prices, 0.25)
  const high = quantile(prices, 0.75)

  // 参照物取价格最接近建议价的 3 条
  const comparable: PricingComparable[] = [...rows]
    .sort((a, b) => Math.abs(a.price - (suggested ?? 0)) - Math.abs(b.price - (suggested ?? 0)))
    .slice(0, 3)
    .map((r, i) => ({
      productId: categoryId * 100 + i,
      title: `${condition ?? r.condition}同类样本 ${i + 1}`,
      price: r.price,
      status: i % 2 === 0 ? 'sold' : 'on_sale',
    }))

  return {
    suggested,
    low,
    high,
    sampleSize: rows.length,
    scope,
    condition: condition ?? null,
    conditionFallback,
    comparable,
  }
}

/* ------------------------------- 文案 ------------------------------- */

/**
 * 成色别名：服务端由 `condition.py` 归一，Mock 在这里放一份等价表，
 * 免得用户写「95新」「九五新」就抽不到、反被追问一次。
 * 「几乎全新」必须排在「全新」前面——它包含「全新」二字，顺序反了会被判成全新。
 */
const CONDITION_ALIAS: [RegExp, ConditionLevel][] = [
  [/几乎全新|九五新|95\s*新|9\.5\s*成新|只用过?几次/, '几乎全新'],
  [/全新未拆|未拆封|10\s*成新|全新未使用|全新/, '全新'],
  [/9\s*成新|90\s*新|九成新/, '九成新'],
  [/8\s*成新|80\s*新|八成新/, '八成新'],
  [/7\s*成新|70\s*新|七成新/, '七成新'],
  [/6\s*成新|六成新|有划痕|磨损/, '有使用痕迹'],
]

function pickCondition(text: string): ConditionLevel | null {
  for (const [re, level] of CONDITION_ALIAS) {
    if (re.test(text)) return level
  }
  return null
}

function pickPrice(text: string): number | null {
  const m = text.match(/[¥￥]?\s*(\d+(?:\.\d+)?)\s*(?:元|块|rmb|RMB)/i) ?? text.match(/[¥￥]\s*(\d+(?:\.\d+)?)/)
  if (!m) return null
  const n = Number(m[1])
  return Number.isFinite(n) && n > 0 ? Math.round(n) : null
}

function pickCampus(text: string): string | null {
  return (
    mockCampuses.find((c) => text.includes(c.name) || (c.shortName && text.includes(c.shortName)))
      ?.name ?? null
  )
}

/** 去掉价格、校区、成色、履约词后剩下的「物品名」 */
function pickItem(text: string, campusName: string | null): string {
  let s = text
  if (campusName) s = s.replace(campusName, '')
  s = s.replace(/[¥￥]?\s*\d+(?:\.\d+)?\s*(?:元|块|rmb|RMB)/gi, '')
  s = s.replace(/全新未拆|未拆封|10\s*成新|全新未使用|几乎全新|九五新|95\s*新|9\.5\s*成新|只用过?几次|9\s*成新|8\s*成新|7\s*成新|6\s*成新|[全九八七六]成新|有划痕|磨损|全新|挺好用|好用/g, '')
  s = s.replace(/仅面交|只面交|面交|可邮寄|包邮|自提|快递/g, '')
  /*
   * 使用情况归描述，不进标题（走查 P1-2）：标题公式是
   * 品名/型号 + 成色 + 一个卖点 + 履约，把「用了一年」塞进品名会让整条公式失效。
   */
  s = s.replace(/用[了过]?[一二三四五六七八九十两几\d]+(?:个)?(?:年|月|天|周)/g, '')
  s = s.replace(/用[了过](?:很久|一阵|一段时间|挺久|好久)/g, '')
  s = s.replace(/买[了来]?[一二三四五六七八九十两几\d]+(?:个)?(?:年|月|天)/g, '')
  // 配件短语归「含配件」这个卖点，不进品名（否则标题会变成「罗技鼠标带电源线」）
  s = s.replace(/带(?:电源线|电源|数据线|充电器|包装盒|包装|盒|说明书|配件|原装线)/g, '')
  // 出售动词：从开头剥掉「毕业出」「出一个」这类前缀，否则标题会变成「毕业出台灯」
  s = s.replace(/^(毕业|闲置)?(出|售|卖|转让|转|甩卖|清仓|清)/, '')
  s = s.replace(/^(?:[一1]\s*[本个件台部只把]|个(?!护))/, '')
  s = s.replace(/[，,。.！!？?、；;：:\s]/g, '')
  // 成色词整段剥掉后可能只剩一个「的」（「全新未拆的台灯」→「的台灯」、「台灯挺好用的」→「台灯的」）
  s = s.replace(/^的+|的+$/g, '')
  return s.slice(0, 14)
}

export function mockCopyDraft(payload: {
  text: string
  categoryId: number
  campusId?: number | null
  attributes?: Record<string, AttributeValue>
}): CopyDraft {
  const raw = payload.text.trim()

  // 契约 3.4：连物品名都抽不出就直接拦，降级不等于放行
  const item = pickItem(raw, pickCampus(raw))
  if (item.length < 2) {
    throw new ApiError(
      ApiCode.BAD_REQUEST,
      '别只写类目，说说具体是什么',
      'INPUT_TOO_VAGUE',
    )
  }

  const campusName = pickCampus(raw)
  const price = pickPrice(raw)
  const fromForm = (payload.attributes?.condition as ConditionLevel | undefined) ?? null
  const condition = fromForm ?? pickCondition(raw)
  const supportMail = /邮寄|包邮|快递/.test(raw)

  // 追问回来的答案要真的影响输出，否则用户答完看到一模一样的标题，会以为没生效
  const extras = payload.attributes ?? {}
  const model = typeof extras.model === 'string' ? extras.model.trim() : ''
  const accessoryFromAnswer = typeof extras.accessory === 'string' ? extras.accessory.trim() : ''
  /** 原文自己写了「带电源线 / 带包装」，也算卖点，不必再追问配件 */
  const hasAccessory = Boolean(accessoryFromAnswer) || /带(?:电源线|电源|数据线|充电器|包装盒|包装|盒|说明书|配件|原装线)/.test(raw)

  // 追问的答案也拼进了原文（让 asks 判据和描述能看到），型号又按 ask 键进了
  // attributes；两处都出现会让标题变成「罗技鼠标M185 M185 仅面交」，品名里去掉它（走查 R-2）
  const itemName = model && item.includes(model) ? item.replace(model, '').trim() : item

  // 标题公式：物品名 + 型号 + 成色 + 卖点 + 履约（模板文第五节），限 4–28 字
  const titleParts = [
    itemName,
    model,
    condition,
    hasAccessory ? '含配件' : '',
    supportMail ? '可邮寄' : '仅面交',
  ].filter(Boolean)
  const title = titleParts.join(' ').slice(0, 28)

  const asks: CopyAsk[] = []
  // 成色三档规则（契约 3.2.1）：表单已选 → 只按表单写标题，不回传 prefill；
  // 表单没选但原文认得出 → 回传 prefill.condition（六档字面量），且不再进 asks；
  // 两边都没有 → 才追问成色。
  if (!condition) asks.push('condition')
  // 数码类没有型号线索时追问型号；教材追问版本走同一项
  if ([6, 7].includes(payload.categoryId) && !model && !/\d|型号|版/.test(raw)) asks.push('model')
  if (!/用了|使用|买来|入手|成色|新/.test(raw)) asks.push('usage')
  if (!hasAccessory && !/配件|电源|线|盒|说明书/.test(raw)) asks.push('accessory')

  return {
    title,
    // 描述就是用户原句，不润色——Mock 没有生成能力，硬编一段反而误导；
    // 追问补的配件作为已知信息追加在句末
    description: accessoryFromAnswer ? `${raw}，配件：${accessoryFromAnswer}` : raw,
    prefill: {
      ...(price !== null ? { price } : {}),
      ...(campusName ? { campus: campusName } : {}),
      ...(supportMail ? { supportMail: true } : {}),
      // 只回传「原文识别出来」的成色；表单已选（fromForm 有值）时不回传，
      // 否则前端拿它去填下拉就成了覆盖用户的选择
      ...(!fromForm && condition ? { condition } : {}),
    },
    asks: asks.slice(0, 3),
    // Mock 是规则拼装，不是模型输出，所以始终标记降级——界面会提示「已生成简版」
    degraded: true,
  }
}
