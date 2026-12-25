# GrowthOS — SEO Rules Catalog（草稿，待 Director Review）

**Date:** 2026-12-14 · **Status:** DRAFT（Task 004 Group C）
**Inputs:** DECISIONS.md
**Scope:** MVP 规则引擎目录。规则全自研（Task 002 结论：无现成 Python 库可依赖）；参考 SEOnaut taxonomy、SEOmator 清单、claude-seo 审计清单时只借鉴分类，不复制代码/文案。

## 0. 铁律（所有规则适用）

1. **没有规则输出搜索量、排名、流量或收入预估。** 规则只报告爬取实测事实。关键词/机会判断在 AI 分析层定性给出并标证据等级（measured / relative / estimate / inference），无数据就写 "no evidence"。
2. **Severity ≠ 业务优先级。** Severity 只描述问题本身的严重程度；最终排序由 prioritization 层组合 severity + 业务画像（这站靠什么赚钱、转化动作是什么）+ 实施难度 + 受影响页面在转化路径中的位置。报告不得把 severity 顺序冒充行动顺序。
3. **每条 finding 必须带证据**，无证据不输出。证据 schema（与 ARCHITECTURE 对齐）：
   `rule_id, category, url, selector（DOM/HTTP 定位）, observed（实测值）, expected（期望值/条件）, severity, evidence_level, fetched_at, status_code, content_hash`
4. **阈值是启发式，不是排名承诺。** 长度/字数/体积类阈值标为 configurable heuristic；文案禁止"改了就能排名/涨流量"式表述。
5. **GEO readiness ≠ citation。** GEO 规则只查确定性就绪条件，不输出 AI 可见度分数，不承诺被引用（Task 002 §6：无官方可见度 API，0–100 分均为自创权重）。
6. **误报守卫优先于覆盖率。** 拿不准时降 severity 或标 `needs_review`，宁可少报不可错报——证据错误率是 Phase 1 生死线（Task 003 验证计划）。

**Severity 量表：** `critical`（页面/站点不可达或不可索引）· `high`（核心页面索引/转化路径受损）· `medium`（可发现性/体验明显受损）· `low`（优化机会）· `info`（事实陈述，无行动要求）。

**Phase 标记：** `MVP` = Phase 1 必做；`Later` = MVP 后（1.5+），目录中预留 ID 防冲突。

---

## 1. Technical

| rule_id | Phase | 检查什么 | 证据（observed vs expected） | Severity 逻辑 | 误报守卫 | 建议行动模板 | 验证方法 |
|---|---|---|---|---|---|---|---|
| TECH-001 https-enforced | MVP | 站点是否全站 HTTPS、HTTP 是否 301 到 HTTPS | url、scheme、重定向链、最终 status | 首页非 HTTPS=critical；内页混用=high | 本地/内网地址跳过；证书错误单独报 TECH-002 | "将 {url} 强制跳转到 HTTPS 并更新站内链接" | 重跑审计，确认 301 链与最终 scheme |
| TECH-002 tls-valid | MVP | 证书有效期/主机名匹配（爬虫 TLS 握手结果） | 证书到期日、握手错误原文 | 过期/不匹配=critical；30 天内到期=medium | 爬虫环境 CA 问题时标 needs_review 不下结论 | "续期/修复 {host} 证书（到期 {date}）" | 重新握手成功且到期日更新 |
| TECH-003 status-errors | MVP | 爬取范围内 4xx/5xx 页面 | url、status_code、referrer（站内来源页） | 首页/转化页 5xx=critical；内链指向 404=high；孤立 404=low | 爬虫被限流（429）不计为站点错误；软 404 仅标 inference | "修复或下线 {url}（{status}），并更新 {referrer} 的链接" | 重爬该 URL 返回 200 或链接已移除 |
| TECH-004 redirect-chains | MVP | 重定向链长度与循环、临时 vs 永久 | 完整链（每跳 status+Location） | 循环=critical；≥3 跳=medium；302 长期用=low | 登录/语言跳转等功能性重定向白名单 | "将 {url} 直达 {final}，消除中间跳" | 重爬链长 ≤1 |
| TECH-005 robots-txt | MVP | /robots.txt 存在、可解析、是否误挡全站/关键路径、sitemap 声明 | robots 原文片段、被挡路径、解析警告 | `Disallow: /` 挡全站=critical；挡转化/核心目录=high；缺失=low；语法错误=medium | staging 域名特征时提示"确认是否为生产站"；只解析不执行第三方规则集 | "修正 robots.txt：{具体行} 正在阻挡 {路径}" | 重取 robots 并模拟目标路径可达 |
| TECH-006 sitemap | MVP | sitemap 存在（robots 声明或 /sitemap.xml）、XML 有效、URL 可达、与爬取发现集差异 | sitemap URL、条目数、失效条目样本、差异计数 | 缺失=medium；XML 无效=high；大量失效条目=medium | sitemap index 需递归展开；条目上限截断时注明采样 | "生成/修复 sitemap 并在 robots.txt 声明" | 重取并校验 XML 与样本 URL status |
| TECH-007 canonical | MVP | canonical 存在、指向自身/正确目标、目标可达可索引、跨页冲突 | canonical href、目标 status、目标 noindex 状态 | 指向 404/noindex=high；全站指向首页=high；缺失=low | 分页/参数页 canonical 到主版是正确行为，不报 | "将 {url} 的 canonical 改为 {正确目标}" | 重爬确认 canonical 目标 200 且可索引 |
| TECH-008 indexability | MVP | meta robots / X-Robots-Tag noindex、nofollow 误用 | selector、指令原文、header 原文 | 首页/核心页 noindex=critical；普通页=medium（需业务确认） | 登录/结账/搜索结果页 noindex 视为预期，降 info | "确认 {url} 是否应被索引；如否移除 noindex" | 重爬指令消失；GSC 接入后（1.5）以覆盖报告复核 |
| TECH-009 mobile-viewport | MVP | viewport meta 存在且合理（width=device-width） | meta 原文或缺失 | 缺失=high；固定宽度=medium | 纯 API/文档子域降 info | "为 {url} 添加响应式 viewport meta" | 重爬 meta 存在；可选 Lighthouse mobile 截图复核 |
| TECH-010 page-weight | MVP | HTML 体积、资源总重、请求数（爬取实测，lab 条件） | 字节数、请求数、最大资源列表 | 超阈值分级 medium/low（启发式，可配置） | 明确标注 lab 实测≠用户 field 数据；大图站（摄影/电商）阈值放宽提示 | "压缩/延迟加载 {最大资源}（{size}）" | 重爬体积下降；可选 Lighthouse performance 复核 |
| TECH-011 broken-internal-links | MVP | 站内链接指向 4xx/5xx/重定向链 | 来源页、目标 URL、目标 status | 转化路径断链=high；普通=medium | 外链不查存活（MVP 不做，避免误报与礼貌问题），仅计数 info | "修复 {来源页} 中指向 {目标} 的链接" | 重爬目标 200 或链接已更新 |
| TECH-012 orphan-pages | MVP | sitemap 有但无任何站内入链的页面 | 页面 URL、入链数=0、sitemap 来源 | 核心/转化页孤立=high；普通=low | 落地页/活动页可能故意孤立，标 needs_review | "从 {相关页} 为 {url} 添加站内链接，或确认其为故意孤立" | 重爬入链数 ≥1 |
| TECH-013 internal-link-depth | MVP | 核心页面距首页点击深度 | url、深度、路径样本 | 转化页深度 ≥4=medium | 大站（>1000 页）阈值放宽并注明采样范围 | "在导航/相关内容中提升 {url} 的入口层级" | 重爬深度下降 |
| TECH-014 structured-data | MVP | JSON-LD/microdata 存在、JSON 可解析、类型与业务匹配（Organization/Product/Article/LocalBusiness 等） | script selector、@type、解析错误原文 | JSON 解析错误=medium；电商/本地业务缺失对应类型=medium；普通缺失=low | 不校验 Google 富结果资格全集（Later）；只报存在性与可解析性 | "为 {url} 添加/修复 {type} 结构化数据" | 重爬解析成功；建议用户用官方测试工具复核（外部） |
| TECH-015 hreflang | Later | hreflang 标注完整性、回链、x-default | 标注集、缺失回链对 | 不一致=medium | 单语言站不启用 | — | — |
| TECH-016 js-render-diff | Later | 原始 HTML vs 渲染后内容差异（JS 依赖程度） | 文本量差异、关键元素缺失 | 核心内容仅 JS 可见=high | 需 Playwright 渲染层，MVP 不承诺 | — | — |
| TECH-017 cwv-field | Later | Core Web Vitals field 数据 | 需 CrUX/GSC 一方数据 | 按官方阈值 | lab 数据不得冒充 field | — | — |

## 2. Content

| rule_id | Phase | 检查什么 | 证据 | Severity 逻辑 | 误报守卫 | 建议行动模板 | 验证方法 |
|---|---|---|---|---|---|---|---|
| CONT-001 title-presence | MVP | title 存在、非空 | selector、title 原文或缺失 | 首页/核心页缺失=high；普通=medium | 纯跳转页/框架页跳过 | "为 {url} 写一个描述页面主题的 title" | 重爬 title 非空 |
| CONT-002 title-length-duplication | MVP | title 过长/过短（启发式）、全站重复 | title 原文、字符数、重复组页面列表 | 重复（核心页）=medium；长度异常=low | 品牌后缀统一不算重复问题；长度阈值按语言配置（CJK 更短） | "区分 {页面组} 的 title，突出各自主题" | 重爬重复组消除 |
| CONT-003 meta-description | MVP | meta description 存在、长度、重复 | meta 原文、字符数、重复组 | 核心页缺失=medium；重复=low；长度异常=low | 搜索引擎可能改写摘要——文案须明示"不保证展示" | "为 {url} 写一句含核心卖点与行动引导的描述" | 重爬存在且唯一 |
| CONT-004 heading-structure | MVP | H1 存在且唯一、层级跳跃（H1→H3） | H1 原文列表、层级序列 | 缺失/多个 H1=medium；层级跳跃=low | Logo 用 H1 的常见模式降 low 并说明 | "为 {url} 设置唯一 H1：{建议主题}" | 重爬 H1 计数=1 |
| CONT-005 image-alt | MVP | img alt 缺失/为空/文件名式 alt | img selector、src、alt 原文 | 核心页内容图缺失=medium；装饰图=info | alt="" 的装饰图是正确做法，不报；只报无 alt 属性 | "为 {src} 添加描述性 alt 文本" | 重爬 alt 存在 |
| CONT-006 thin-content | MVP | 正文词数/字符数过低（trafilatura 提取） | 提取文本长度、语言、阈值 | 核心/服务页过薄=medium；普通=low | 工具页/联系页/产品列表页天然短，标 needs_review；CJK 按字符计；JS 渲染内容 MVP 可能低估，须注明 | "扩充 {url}：回答客户最常问的 {问题方向}（AI 推断，标 inference）" | 重爬文本量达阈值且人工确认非灌水 |
| CONT-007 duplicate-content-signals | MVP | title/meta/正文高度相似页面组（哈希+相似度信号） | 相似页面组、相似度、content_hash | 核心页互抢=medium；普通=low | 打印版/参数版/分页需先看 canonical 再下结论；只报信号不判"惩罚" | "合并或差异化 {页面组}，或用 canonical 指明主版" | 重爬相似度下降或 canonical 已设 |
| CONT-008 content-freshness-signals | Later | 可见发布/更新日期缺失或过旧 | 日期元素原文 | 时效型内容过旧=low | 常青内容不报 | — | — |
| CONT-009 keyword-cannibalization | Later | 多页争同一查询（需 GSC 一方数据） | GSC query-page 映射 | 核心词互抢=medium | 无 GSC 数据时不启用，禁止用猜测代替 | — | — |

## 3. Conversion（与 SEO 同权，Task 003）

| rule_id | Phase | 检查什么 | 证据 | Severity 逻辑 | 误报守卫 | 建议行动模板 | 验证方法 |
|---|---|---|---|---|---|---|---|
| CONV-001 cta-presence | MVP | 核心页是否有明确行动入口（按钮/链接文本匹配购买/询价/预约/联系/WhatsApp 等模式） | 匹配元素 selector+文本，或"未发现" | 首页/服务页无 CTA=high | 模式库多语言（EN/ZH/MS 起步）；纯内容站按业务画像降级；JS 渲染 CTA 可能漏检，注明 | "在 {url} 首屏添加明确 CTA（如 {业务适配建议}）" | 重爬检出 CTA；人工确认位置 |
| CONV-002 cta-clarity | MVP | CTA 文案是否具体（"Submit/Click here"式模糊文案） | CTA 文案原文 | 模糊=low | 品牌语境下合理的短文案降 info；AI 判断标 inference | "将 CTA 文案改为说明结果的说法，如 {建议}" | 重爬文案更新 |
| CONV-003 contact-signals | MVP | 联系方式可达性：电话/邮箱/地址/WhatsApp 链接存在且格式可点击（tel:/mailto:） | 检出元素或缺失、href 原文 | 本地/服务业务全缺失=high；不可点击=medium | 纯线上电商按业务画像调整期望；图片形式联系方式注明漏检可能 | "在页脚与 {核心页} 添加可点击的 {联系方式}" | 重爬检出 tel:/mailto:/wa.me 链接 |
| CONV-004 trust-signals | MVP | 信任信号存在性：评价/案例/资质/退换货与隐私政策链接 | 检出链接/区块或缺失 | 电商缺政策页=high；服务业缺案例/评价=medium | 只查存在性不判真伪；新站无评价属正常，文案须体谅 | "添加 {政策页/案例/评价} 并在 {位置} 链接" | 重爬检出对应页面/链接 |
| CONV-005 landing-intent-match | MVP | 落地页 title/H1/首屏文案与页面宣称主题一致性（AI 辅助，inference） | title、H1、首段摘录、AI 判断与理由 | 明显错位=medium | 必须标 inference + 证据摘录；AI 不得编造搜索意图数据；低置信度只出 info | "让 {url} 的标题与首屏直接回答访客为何而来：{错位点}" | 人工复核 + 重跑一致性判断 |
| CONV-006 form-friction-signals | Later | 表单字段数、必填项、无标签字段 | 表单结构统计 | 字段过多=medium | 需业务语境（报价表单天然长） | — | — |

## 4. GEO Readiness（就绪度子集，明示 readiness ≠ citation）

| rule_id | Phase | 检查什么 | 证据 | Severity 逻辑 | 误报守卫 | 建议行动模板 | 验证方法 |
|---|---|---|---|---|---|---|---|
| GEO-001 ai-crawler-access | MVP | robots.txt 对主要 AI crawler（GPTBot/ClaudeBot/PerplexityBot/Google-Extended 等）的放行/阻挡状态 | robots 相关行原文、逐 crawler 判定 | 全部阻挡=info→medium（取决于业务意愿，必须先问意图） | 阻挡可能是有意为之（版权/策略）——只陈述事实+后果，不默认判错；crawler 名单需版本化维护，名单时效标 UNVERIFIED | "确认是否希望 AI 助手能引用本站；如是，放行 {crawler}" | 重取 robots 判定更新 |
| GEO-002 llms-txt | MVP | /llms.txt 存在性与格式（AnswerDotAI 规范） | status、内容摘录 | 缺失=info（非标准、无引用保证） | 文案禁止宣称 llms.txt 带来引用/流量 | "可选：按规范生成 llms.txt 作为内容索引（无效果承诺）" | 重取 200 且格式合规 |
| GEO-003 citable-structure | MVP | 内容可引用结构：清晰标题层级、列表/表格、事实陈述密度、来源标注存在性 | 结构统计、样本摘录 | 核心页结构混乱=low | 定性信号，AI 判断标 inference；不输出"可引用性分数" | "将 {url} 关键信息改为标题+列表结构并标注来源" | 重爬结构统计改善 + 人工复核 |
| GEO-004 entity-clarity | MVP | 品牌/业务实体信息一致性：Organization schema、关于页、名称/地址/电话跨页一致 | schema 字段、跨页摘录对比 | 明显不一致=medium | 分店多地址场景标 needs_review | "统一各页的业务名称/联系方式，并补 Organization schema" | 重爬跨页一致 |
| GEO-005 ai-visibility-tracking | Later（默认不做） | 品牌在 AI 回答中的提及采样 | — | — | 无官方 API；采样路线有 ToS/成本问题（Task 002 §6）。如未来做，必须标采样方法与不确定性，禁止 0–100 综合分冒充事实 | — | — |

---

## 5. 规则治理

- **新增规则**需附：检查定义、证据字段、severity 逻辑、误报守卫、至少一个正/负例 fixture（HTML 快照）与单元测试。无 fixture 不合并。
- **阈值变更**记录在 DECISIONS.md，注明依据（官方文档/实测/启发式调整）；启发式阈值在报告中可追溯到配置值。
- **对标义务**：与 SEOmator 等对标物做 rule-by-rule 量化对比时（Task 002 建议），比的是证据粒度与误报率，不是规则数量。禁止以"规则数更多"作卖点。
- **文案红线**：规则文案不得出现搜索量/排名/流量数字，不得承诺效果；涉及 Google 政策只引用官方 spam policies 原文口径。
- **UNVERIFIED 待核**：AI crawler 名单与各厂商 robots 语义的最新状态、title/meta 长度阈值在 CJK 页面的适用性、thin-content 阈值对电商类目页的误报率——均需在 Phase 1 双站实测后校准。

## 6. Task 008 action ordering · DRAFT v0.1 · 2026-12-14

One audit defines the scope. Group each rule once, retain every evidence ID and unique affected URL in discovery order, and report the highest observed severity. A skipped heading level with one H1 is low severity. Missing or multiple H1s remain medium.

Start action priority at that severity. Give sitemap, canonical and meta-description work at least medium priority because they affect discovery, preferred URLs or search previews. Heading structure gets low action priority even for a mixed group. A markup sequence alone provides limited evidence of business impact. Break ties by higher confidence, lower effort, then discovery order. These are editorial judgments pending live review. No weighted score or traffic prediction is implied.
