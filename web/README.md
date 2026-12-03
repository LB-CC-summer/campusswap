# 校易集 CampusSwap · 前端工程（web/）

Alpha 冲刺（12/01 – 12/06）的前端代码。范围与验收口径见 `docs/alpha/` 与《第三次作业 · Alpha 冲刺任务清单》。

## 一、技术栈（已定，不再讨论）

| 项 | 选定 | 说明 |
|---|---|---|
| 框架 | **Vue 3.5**（`<script setup>` + Composition API） | 全站一个框架，不引 React |
| 语言 | **TypeScript**（`strict`） | 类型即接口契约，字段改动先改 `types/api.ts` |
| 构建 | **Vite 5** | 开发服务器带 `/api` 代理，省掉跨域配置 |
| UI 库 | **Element Plus 2.9**（唯一 UI 库） | 只用 `ElMessage` 等轻量能力，样式按需引入；页面级布局用自写 CSS，避免把整库打进首屏 |
| 路由 | **vue-router 4**（history 模式） | 部署时 Nginx 需 `try_files ... /index.html` |
| 状态 | **Pinia** | 只放跨页共享：登录态、校区、类目 |
| 请求 | **axios** | 统一响应解包 + 错误码映射，集中在 `api/request.ts` |
| 样式 | **tokens.css 变量** | 颜色/字号/间距/圆角一律引用变量，页面里不写死色值 |

**规则：新增依赖先在群里说一句。** 不引第二个组件库、不引 CSS 框架（Tailwind / UnoCSS 等）、不引 UI 模板。理由：4 个页面的体量，引第二套样式体系只会让 `tokens.css` 失效。

## 二、目录结构

```
web/
├─ src/
│  ├─ api/
│  │  ├─ request.ts        axios 实例：解包 {code,msg,data,bizCode}、错误码→文案、401 跳登录
│  │  ├─ error.ts          ApiError（带 bizCode，用于区分 409 的两种业务原因）
│  │  └─ index.ts          业务接口集合；VITE_USE_MOCK=1 时走本地 Mock
│  ├─ components/
│  │  ├─ ProductCard.vue   商品卡（集市/找物共用）
│  │  ├─ StateBlock.vue    四态占位：加载中 / 空结果 / 失败 / 能力降级
│  │  └─ ConditionTagList.vue  找物的条件标签（可删除）
│  ├─ layouts/
│  │  └─ DefaultLayout.vue 窄屏单列外壳：顶栏 + 底部三 tab（集市/找物/发布）
│  ├─ mock/data.ts         Mock 数据；图片用内联 SVG data URI，断网也能演示
│  ├─ router/index.ts      5 条路由 + 登录守卫 + 旧路径重定向
│  ├─ stores/              user（登录态）/ campus（校区）/ agent（找物会话）
│  ├─ styles/
│  │  ├─ tokens.css        设计令牌 —— 归设计（胡俐伶），前端只引用不改值
│  │  └─ base.css          reset + 通用类（.btn/.card/.tag/.page）+ 工程常量
│  ├─ types/api.ts         接口契约类型（与 docs/03 对齐）
│  ├─ utils/status.ts      状态枚举 → 中文/样式类 的唯一映射
│  ├─ utils/token.ts       登录令牌存取（sessionStorage）+ 会话标记
│  └─ views/               页面（见下表）
├─ .env.development        开发：VITE_USE_MOCK=1
├─ .env.production         生产：VITE_USE_MOCK=0
└─ vite.config.ts          端口 5173，/api 代理到 127.0.0.1:8080
```

## 三、页面与本期范围

| 路由 | 文件 | 页面 | 本期 |
|---|---|---|---|
| `/login` | `views/Login.vue` | F01 登录 / 注册 / 选校区 | **P0** |
| `/` | `views/Market.vue` | F02 集市列表 + 三项筛选 | **P0** |
| `/product/:id` | `views/ProductDetail.vue` | F05 商品详情 | **P0** |
| `/publish` | `views/Publish.vue` | F06 发布闲置（含图片上传，至少 1 张） | **P1** |
| `/agent` | `views/Agent.vue` | 智能找物（先 SQL 版，再接模型） | **P1** |

**找物页的三种「没有结果」要分清**，界面上长得不一样，别当成同一个 bug：

| 情形 | 界面 | 出口 |
|---|---|---|
| 条件太紧，确实没有 | 空结果块 | 放宽校区 / 放宽预算 / 去集市筛 |
| 服务端连不上（含后端 5xx、代理 500） | 降级块，标题「智能助手暂时联系不上」 | 重试 / 用普通筛选 |
| 听懂了但只按关键词搜（`degraded=true`） | **不挡内容**，顶部一条提示 | 卡片照常展示，可继续补一句把条件说细 |

从集市空结果跳到找物时会带上关键词（`/agent?q=台灯`），进入即自动检索，不用重说一遍。

**商品详情的四种状态**（走查口径：在售 / 已预订 / 已售出 / 已下架各一版）。集市列表只返在售 + 已预订，所以后两态直接开链接看：

| 状态 | 演示地址 | 要点 |
|---|---|---|
| 在售 | `/product/1024` | 可申请交易；游客点申请会跳登录并记住原地址 |
| 已预订 | `/product/1027` | 琥珀色说明条 + 主按钮「已被他人预订」置灰，仍可咨询 |
| 已售出 | `/product/1030` | 灰色说明条，咨询与申请同时置灰，并给出不可咨询原因 |
| 已下架 | `/product/1031` | 无图占位「卖家未上传图片」+ 删除线标签 |
| 自己的商品 | `/product/1032`（需登录） | 无举报、无收藏、无咨询，主按钮「这是我发布的商品」 |

**本期不做**（写进冲刺总结的「不足」）：站内聊天、交易闭环、商品对比、我的发布/收藏/求购、后台五个页面。旧路径已在路由里重定向到集市，避免演示时白屏。详情页的「加入对比」只保留轻入口，点了暂无去处。

**收藏与举报**：都不在 P0/P1 清单里，后端也未实现，真实模式下**不发请求**，点了只提示「beta 阶段开放」（Mock 下可走完整交互，方便演示）。
收藏路径已按 `POST /api/favorites`（body `{productId}`）+ `DELETE /api/favorites/{productId}` 收在 `api/index.ts`；
举报的现有口径（`/reports`、`detail`、`banned_item / price_fraud`）与文档 03（`POST /api/report/create`、`evidence / conversationId`、库表六档原因）不一致，接入前要先统一，`api/index.ts` 的注释里记了对照表。

主题外的 `views/`（`Chat / Trades / Compare / Messages / Me / Placeholder`）是第二轮作业的产物，未接入路由，beta 阶段再启用。

## 四、命名与写法约定

| 项 | 约定 | 例 |
|---|---|---|
| 组件文件 | PascalCase，一个文件一个组件 | `ProductCard.vue` |
| 页面文件 | PascalCase，与路由对应 | `Market.vue` ↔ `name: 'market'` |
| 组合式函数 | `useXxx`，放 `stores/` 或同文件顶部 | `useCampusStore()` |
| 接口函数 | 动词开头，与后端端点一一对应 | `getProducts` / `createProduct` |
| 类型 | PascalCase，与 `docs/03` 字段同名 | `ProductListItem` |
| CSS 类 | BEM 变体短横线 | `.pcard__meta` / `.btn--primary` |
| 样式取值 | **只引用变量** | `color: var(--color-text-2)` ❌ `color: #60736E` |
| 状态枚举 | 只用字面量联合类型，不写魔法字符串 | `status === 'on_sale'` |
| 金额 | `Money = string \| number`，展示前 `Number()` | — |

**三条硬约束**（来自冲刺清单「前端保命四条」）：

1. **只有前端负责人提交 `web/src/**`**（`styles/tokens.css` 除外，归设计），避免合并冲突。
2. **视觉靠令牌，不靠沟通**：颜色、字号、间距一律取 `tokens.css`。
3. **不抽公共组件库**：4 个页面各自写，只在 `tokens.css` 一处共享。

## 五、命令

```bash
cd web
npm install          # 首次
npm run dev          # http://localhost:5173
npm run typecheck    # 只做类型检查（提交前必跑）
npm run build        # 类型检查 + 生产构建，产物在 dist/
```

后端联调：默认 `VITE_USE_MOCK=1` 走本地 Mock，后端没起来也能演示。接真实后端时新建 `.env.local`：

```
VITE_USE_MOCK=0
VITE_API_BASE=/api
```

后端端口以《核心接口设计说明书》为准：`uvicorn --port 8080`，`vite.config.ts` 已把 `/api` 代理过去。

**联调前对照这张表**（`VITE_USE_MOCK=0` 时真正会打到的接口）：

| 接口 | 状态 | 前端表现 |
|---|---|---|
| `/auth/login`、`/auth/register`、`/users/me`、`/campuses`、`/categories` | 后端已实现 | 正常 |
| `/products`（列表）、`/products/{id}`（详情） | 后端已实现 | 正常。列表默认返 `on_sale + reserved`（后端 `LISTABLE`），已预订卡有角标 |
| `/products`（POST 发布）、`/upload` | 后端已实现 | 正常。**上架必须 ≥1 张图**，前端已设为必填，单张 ≤5MB、jpg/png/webp |
| `/ai/search`（找物） | 后端未实现 | 404 按「能力暂不可用」走降级块，不报错、不白屏 |
| `/favorites`、`/reports` | 后端未实现 | 不发请求，点击提示「beta 阶段开放」 |
| `/trade/*`、`/conversation*`、`/message*` | 后端未实现、本期不做 | 详情页「立即购买 / 咨询卖家」只弹提示，不跳转 |

图片上传是 multipart（字段名 `file`），返回值取 `data.url` 直接塞进发布的 `images` 数组；Mock 下用 `FileReader` 转 data URI，断网也能演示。

**Mock 演示账号**（`VITE_USE_MOCK=1` 时有效）：
`3224004307@mail2.gdut.edu.cn` / `gdut2026`（正常）；`3224004300@mail2.gdut.edu.cn` / `gdut2026`（已禁用，演示 403）。
Mock 里的注册只写内存，刷新页面即失效——注册成功不返 token，页面会切回登录态让你再登一次。

**鉴权只有 Bearer 一种**：登录拿 `data.token` → 存 `sessionStorage` → 请求层统一加 `Authorization: Bearer <token>`。
令牌不放 localStorage（XSS 可长期窃取，且关标签页即销毁）；`GET /users/me` 返 401 时清 token 并跳登录页。

## 六、环境变量

| 变量 | 开发 | 生产 | 作用 |
|---|---|---|---|
| `VITE_USE_MOCK` | `1` | `0` | 是否走本地 Mock |
| `VITE_API_BASE` | `/api` | `/api` | 接口前缀，由 Nginx/代理转发 |
| `VITE_WS_BASE` | `/ws` | `/ws` | 预留，本期不用（聊天不做） |

## 七、部署要点（交运维）

1. `npm run build` 产物是纯静态 `dist/`，丢给 Nginx 即可。
2. 必须配 **`try_files $uri $uri/ /index.html;`**，否则刷新 `/product/1` 会 404（history 路由）。
3. `/api` 反代到后端 `127.0.0.1:8080`，注意保留前缀。
4. 静态资源可加长缓存，`index.html` 不要缓存。

## 八、提交约定

- 分支：**直接推 `develop`**（冲刺期间不走 PR 到 develop，只有合 `main` 走 PR）。
- 每天 **22:00 前**必须推一次，哪怕半成品——单人前端是唯一单点故障，代码必须在远程。
- commit 信息：`feat(web): 集市列表接真实接口` / `fix(web): 详情页价格格式化`。
- 提交前自检：`npm run typecheck` 必须 0 错误。
