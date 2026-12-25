# GrowthOS — Decision Log

| ID | Date | Decision | By | Rationale / Notes |
|---|---|---|---|---|
| D-001 | 2026-12-14 | Start GrowthOS | Founder | Name, license and stack provisional. |
| D-002 | 2026-12-14 | Research before development | Director | Establish scope. |
| D-003 | 2026-12-14 | 研究先由 Director 子代理执行，任务指令可转交 ChatGPT 交叉验证 | Director | 无 ChatGPT/Codex 直接 API；不假装已执行 |
| D-004 | 2026-12-14 | Use an owner-operated store for validation | Founder | Private baseline withheld. |
| D-005 | 2026-12-14 | External validation restricted to public pages | Founder | No backend access or site changes. |
| D-006 | 2026-12-14 | MVP 差异化押注"证据化优先行动计划"，不比检查项数量/数据深度 | Director（Task 001 证据） | 免费审计已无护城河；排序质量即产品 |
| D-007 | 2026-12-14 | MVP 报告必须有非技术用户可读的 HTML/Markdown 版，不只 CLI/JSON | Director（Task 001 证据） | 中小企业采用摩擦是最大风险 |
| D-008 | 2026-12-14 | 永不做 snippet 层改站、自动发文、链接交换 | Director（Task 001 证据） | 锁死模式被用户唾弃；Google spam 政策正对 autopilot 机制 |
| D-009 | 2026-12-14 | 批准定位与 MVP 范围（Task 003），启动 Task 004 文档包 | Founder | 定位：开源/本地/证据驱动增长审计引擎；MVP 一条链 + HTML 报告 + MCP 同步；GSC/GA4 连接器 Phase 1.5 |
| D-010 | 2026-12-14 | AI provider 自研薄层，不用 LiteLLM；GEO 仅就绪度子集 | Director | 减少依赖；GEO 无官方可见度 API |
| D-011 | 2026-12-14 | MVP 设计裁定：无 0–100 综合分；AI 结论必须引用 evidence ID 否则丢弃；robots 5xx 视为全禁；localhost/私网目标 MVP 拦截；Playwright/FastAPI/Next.js 推迟；默认爬取预算 50 页/深度 3；Python ≥3.11；spike 只用本地/免费资源，付费需 Founder 批准 | Director | Task 004 B 组开放问题裁定；Engine First 与安全红线优先 |
| D-012 | 2026-12-14 | CTA 模式库 MVP 覆盖 EN/ZH/MS；规则阈值先用可配置启发式，Phase 1 用双测试站校准 | Director | 新加坡多语言现实；阈值无证据不写死 |
| D-013 | 2026-12-14 | 保留私网目标禁令；真实网络传输启用前先用本地 TLS 服务器验证 pinned HTTPX | Director 采纳（Task 006 A） | Mock 传输验证了地址/Host/SNI；真实 pinning 未验证 |
| D-014 | 2026-12-14 | 规则保持纯 record 谓词 + catalog ID | Director 采纳（Task 006 B） | 10 条精确 fixture + 干净对照通过 |
| D-015 | 2026-12-14 | 报告契约加 page evidence 与 profile IDs，引用在 schema 检查后验证 | Director 采纳（Task 006 E） | 健康页面零 finding 也能支撑结论引用 |
| D-016 | 2026-12-14 | 优先评估 Pydantic AI slim，一次重试后 rules fallback；正式采用待框架与模型评审 | Director 采纳（Task 006 C） | Mock 结果等价、依赖更轻 |
| D-017 | 2026-12-14 | AI 保持 opt-in，不选默认模型 | Director 采纳（Task 006 D） | 本地模型零成功生成，质量 UNVERIFIED |
| D-018 | 2026-12-14 | MCP 同步 stdio 用于有界运行，未知字段显式拒绝 | Director 采纳（Task 006 F） | SDK 默认静默忽略多余参数 |
| D-019 | 2026-12-14 | PR #1 保留不合并作验证记录；直接派 Codex 做 MVP（Task 007） | Founder | Spike 代码实验性，不污染 main；复用已验证代码 |
| D-020 | 2026-12-14 | PR #2（Task 007 MVP）先合并，四项问题记入 backlog | Founder | Director 审核：19 测试本机复跑通过、双站证据抽查零误报 |
| D-021 | 2026-12-15 | 许可证白名单定版（PR #3 草案随合并接受）：精确表达式+限定例外，无 GPL/AGPL/LGPL 例外，Windows 分发仍阻挡 | Founder（合并批准）/ Director | certifi MPL-2.0、cffi MIT-0、regex Apache+CNRI 为未修改依赖例外 |
| D-022 | 2026-12-23 | Prepare provisional Apache-2.0 materials for review | Founder (Task 014) | Redact identities and private validation data. Visibility, final licensing and publication remain separate decisions. |
