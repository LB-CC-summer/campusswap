/**
 * 商品属性键名 → 中文标签。
 *
 * 为什么需要这张表：
 *   后端 attributes 是 JSON 字段，键名由卖家端自由决定。数据库里同时存在
 *   两套写法——种子数据用英文（edition / book_name / has_notes），
 *   Mock 数据用中文（成色 / 屏幕）。详情页原先直接把键名当标签渲染，
 *   于是真实数据显示成 "edition"、"has_notes"，还会把 true 渲染成 "true"。
 *
 *   契约（docs/03）只约定 attributes 是「类目差异属性」，没有强约束键名，
 *   所以映射放在前端做最稳：后端不用改，新增键名只改这一个文件。
 *
 * 维护约定：新增属性键时，在这里加一行中文名；查不到的键按原样显示。
 */
const LABELS: Record<string, string> = {
  // 通用
  condition: '成色',
  condition_description: '成色',
  brand: '品牌',
  color: '颜色',
  material: '材质',
  size: '尺寸',
  weight: '重量',

  // 教材 / 图书
  book_name: '书名',
  edition: '版次',
  has_notes: '含笔记',
  author: '作者',
  publisher: '出版社',
  isbn: 'ISBN',

  // 数码 / 电脑外设
  interface: '接口',
  size_inch: '屏幕尺寸',
  resolution: '分辨率',
  storage: '存储',
  memory: '内存',
  cpu: '处理器',
  bt: '蓝牙版本',
  wireless: '无线',
  keys: '键位数',
  switch: '轴体',
  power: '供电方式',
  capacity_ml: '容量',
  layers: '层数',
  thickness_mm: '厚度',
  type: '类型',

  // 生活 / 运动
  fit: '尺码',
  age: '适用年龄',
  expires_at: '有效期至',
}

/** 布尔值也要说人话：true → 有，false → 无 */
const BOOL_TEXT: Record<string, [string, string]> = {
  has_notes: ['有笔记', '无笔记'],
}

/**
 * 把一条属性渲染成「中文标签 + 可读值」。
 * @param key   后端返回的原始键名
 * @param value 后端返回的原始值（可能是 string / number / boolean）
 */
export function attributeLabel(key: string): string {
  return LABELS[key] ?? key
}

export function attributeValue(key: string, value: unknown): string {
  if (typeof value === 'boolean') {
    const pair = BOOL_TEXT[key]
    return pair ? (value ? pair[0] : pair[1]) : value ? '是' : '否'
  }
  if (value === null || value === undefined || value === '') return '未填写'
  // 数组值（如多选属性）用顿号连接，避免渲染成 "a,b,c"
  if (Array.isArray(value)) return value.map((v) => String(v)).join('、')
  return String(value)
}
