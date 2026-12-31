# 云端研究更新接口与配置

研究接口、worker、历史归档和网页状态已部署。2026-11-11 补核任务的真实回执确认三家公司 v2 → v3，均已保存和导出。既有云端任务为 `Automation_532af7615fa0819195d8f04b69954f17`，计划为周一至周五北京时间 05:00、Asia/Shanghai。2026-12-01 本地修订加入部分覆盖保存、逐公司回查和分阶段诊断，服务端发布、云端保存正文及真实更新回执分别验收，以 [PROGRESS.md](PROGRESS.md) 的实际记录为准。执行计划见 [RESEARCH_CLOUD_PLAN.md](RESEARCH_CLOUD_PLAN.md)，任务正文见 [RESEARCH_DAILY_PROMPT.md](RESEARCH_DAILY_PROMPT.md)，既有任务更新消息见 [CREATE_RESEARCH_CLOUD_TASK.md](CREATE_RESEARCH_CLOUD_TASK.md)。

## 运行与迁移

运行时Python3.12；新增数据库schema6，包括 `research_update_runs`、`research_update_items`、`research_update_checks`。正常 `init-db` 从schema5迁移，保留研究历史、成员配置、seen和通知证据。部署沿用已有备份/迁移/镜像流程，不在请求中自动初始化数据库。

`app` 只接收HTTP。唯一 `worker` 每轮处理一个研究任务项，调用SQLite一致性备份、版本比较和追加、原子导出；不调用模型、新闻源或企业微信。研究处理不依赖 `MONITOR_ENABLED`，但必须显式开启研究接口。

研究默认关闭：

```dotenv
RESEARCH_API_ENABLED=false
RESEARCH_APPLY_ENABLED=false
RESEARCH_ALLOWED_COMPANIES=gigadevice,alibaba,smic
RESEARCH_API_PRINCIPAL=cloud-research
RESEARCH_API_TOKEN=
RESEARCH_MAX_REQUEST_BYTES=4194304
```

`RESEARCH_REPORT_DIR` 默认 `DATA_DIR/research/reports`，必须处于持久 `DATA_DIR` 内。研究更新与镜像发布共用数据库目录下 `backups/` 的跨进程锁和最新一份备份策略：先建立SQLite一致快照并核对完整性，再gzip压缩、解压比对SHA256，压缩文件和私有 `latest.json` 权威指针原子发布并落盘后，才移除上一份受管备份。指针记录文件名、生成时间、schema、构建SHA、压缩与SQLite内容SHA256及大小，不按mtime猜测最新。正常完成后总计一份受管 `.sqlite.gz`；发布前失败保留旧恢复点，删除失败或硬中断留下的受管孤儿会在下次取得同锁、建立有效新副本后回收。原 `research/backups` 参数的兼容入口也重定向至同一策略，不再另存副本。旧策略的raw/gzip与任意手工备份路径不盲目扫描删除，首次切换须按核实清单归并。恢复时先根据 `latest.json` 核对压缩SHA，解压到独立文件、核对SQLite SHA与完整性，再按既有恢复流程操作；不能把gzip直接作为SQLite打开。备份含原数据库数据，压缩件、指针和锁仅留服务器受保护持久目录，不返回云端。报告目录和信任文件禁止链接路径。

HTTP直接调用需要独立、至少32字符ASCII且无空白的随机Bearer凭证；保存在未跟踪环境文件，不能使用网页密码、企业微信、模型或部署密钥。`RESEARCH_API_PRINCIPAL` 是稳定ASCII服务身份；轮换token时保持它，以便仍可查询原回执。固定白名单仅允许三家公司，可缩小不能扩大。

验收时先开启API但保持APPLY=false；提交时固化 `dry_run=true`，处理结果为 `validated`，不增基线/水位/导出。之后开启正式保存也不会执行旧试运行任务；需要重新提交新run_id。正式保存要求提交时和worker处理时均开启APPLY。

## REST调用合同

所有请求使用HTTPS及 `Authorization: Bearer <专用凭证>`；响应禁缓存。未授权请求不读取正文/数据库。不支持SQL、Shell、Python或由服务器代抓任意URL。

| 方法与路径 | 输入与输出 |
| --- | --- |
| `GET /api/research/v1/snapshot` | 默认摘要。`company_ids=gigadevice,alibaba` 限定公司，`full=true` 返回完整研究。公司项含版本与指纹、材料截止、最近检查和发布、日常 `covered_through/window_from/lookback_start`、历史 `verified_through/verified_from`、缺口、最近尝试及报告路径。 |
| `POST /api/research/v1/updates` | 严格JSON，受理返回202与执行回执。拒绝重复键、NaN、越界公司、超深/超大输入。HTTP202不表示研究已更新。 |
| `GET /api/research/v1/runs/{run_id}` | 仅返回本调用身份的任务，其他编号返回 404。包含任务和公司各自的 `status/success`、公司 `outcome`、旧新版本与指纹、`committed/exported`、安全诊断、`coverage_complete/coverage_anchor/covered_through/verified_through/gaps` 和报告路径。 |

提交文档字段：

| 层级 | 字段 |
| --- | --- |
| 顶层 | `contract_version=1`、`run_id`、`as_of`、`items`。 |
| 每家公司 | `company_id`、`expected_base_hash`、`result`、`coverage`、`summary`。UPDATE 必须在 `document` 和 `delta` 中选择一个，其他结果省略两者。 |
| coverage | `from`、`through`、`complete`（布尔）、`sources`（`url` 及 `status=ok/failed`）、`gaps`（文本数组）。可选 `resolved_gaps` 逐字指定以成功证据补齐的旧项。 |

`run_id` 为1—100字符ASCII标识（首字母/数字，其后可用字母数字及`_.:-`），同一次请求重试沿用；同身份/编号但内容不同返回409。`expected_base_hash` 使用快照的 `hash`，不是semantic_hash；只有基线不存在时允许null。任务按公司独立提交，支持部分成功。

`as_of`、coverage时间等使用带时区ISO8601。满足 `from <= through <= as_of <= 服务器当前时间`；UPDATE研究文档 `as_of` 必须等于顶层截止。document沿用现有schema1完整十部分格式、精确财务值/证据引用/时间顺序和能力限制。文档校验失败仅该公司失败，整体JSON/合同畸形则拒绝整个请求。

UPDATE保存前在短事务再次检查旧hash。旧指纹不匹配返回conflict，须读取新快照重新研究，不可强制覆盖。既有 `fundamental=true` 的基线仍有就绪防退化校验，部分覆盖更新也要满足该条件。结构和就绪校验通过后，云端仍须按 [研究标准](RESEARCH_BASELINE.md) 对事实与研究结论负责。

### 日常单家公司提交

已有基线的公司在快照中返回 `daily_key`，包含公司、不可变版本及北京时间日期。使用原有写权限和提交工具，直接传下面三种 `payload` 之一。以下使用示例网址和示意文字。实际提交必须先核实对应材料。

```json
{"daily":"gigadevice.8.20261230","url":"https://example.org/announcement","title":"文件名称","locator":"第 2 页表 1","section":"governance","fact":"带日期、单位和口径的事实","analysis":"对原假设的影响及如何验证"}
```

```json
{"daily":"smic.7.20261230","url":"https://example.org/list","checked":"境内外公告属于同一事件，期末股数一致"}
```

```json
{"daily":"alibaba.9.20261230","url":"https://example.org/filing","missing":"缺失链接，交易所与公司官网均未取得原件，表下注释待核"}
```

第一种的 `section` 必须取自 `research_standard.sections`。同一事实若有多份互相印证的原文，可在 `also` 中附加最多七组 `url/title/locator`。每份来源可选填已核实且含时区的 `published_at`，否则置空。以首次收件时刻作为本次截止和保守可得时间。服务端不访问所填网址。云端负责核实原件和事实，服务端将材料转换成受限增量，并走原有的版本比较、文档校验、备份、保存和导出流程。

返回 `invalid_daily_fields` 时检查是否混用三种格式或缺少必填文本。网址、时间、章节和附加来源的错误分别返回 `invalid_daily_url`、`invalid_daily_published_at`、`invalid_daily_section`、`invalid_daily_also`。分析重复事实时返回 `daily_analysis_repeats_fact`，去除空白后的同文事实返回 `daily_fact_already_saved`。镜像或改写的同一事件仍须人工对比确认，已记录的材料可用 `checked` 记下核查结果。

同一身份重送相同请求会得到原 `run_id` 及当前状态，即使已跨日或生成新版本。新请求若收到 `stale_daily_key`，须重新读取并比较当前基线。未提交前遇到零点跨日也应刷新键值。排队后版本变化仍会触发 `base_hash_conflict`。按编号查询终态，不能把排队视为保存。

简式均为局部核查。`daily_kind` 区分 `update`、`checked`、`missing`。无新增和缺失链接登记成功后均为 `status=completed`、`success=true`、`check_recorded=true`，且 `committed=false`、`exported=false`。每日续查起点随实际处理推进，历史待补事项独立保留。财务期间更新、纠错和完整核验使用常规合同。

`checked` 或更新简式可带 `resolved_gaps` 字符串数组，常规合同时放在 `coverage` 中。只列本次成功来源足以彻底解决的快照原文，摘要说明依据。服务端在提交事务中按原文精确移除，保留同期新增的其余事项。找不到对应项返回 `gap_conflict`，重新读取快照再决定是否提交。缺失、失败来源和空说明不能销项。

### 按已核实证据追加

合同版本保持 1。默认快照的 `server_time` 可用于固定本轮截止。每家公司已有基线时返回 `brief`，包含当前财务复核、证据数、最后追加的六项来源和四个章节的近期事实摘录。摘录有长度限制，不能替代原文。需要更正或判断是否重复时单独取该公司 `full=true`。原有完整文档更新方式仍可用。

仅追加时用快照 `hash` 和下列结构的 `delta`。示例中的来源、日期和事实仅作格式说明，实际必须逐项核验。

```json
{
  "sources": [{
    "id": "return_01", "url": "https://example.org/return.pdf",
    "title": "股份变动表", "published_at": null,
    "available_at": "2026-12-01T23:59:59+08:00",
    "ingested_at": "2026-12-02T04:58:00+08:00", "locator": "第 2 页，公告仅注明日期"
  }],
  "sections": {
    "governance": {
      "statements": [{"kind": "fact", "text": "期末库存股为零。", "evidence_ids": ["return_01"]}]
    }
  }
}
```

每个新增 URL 都要原样列入 `coverage.sources` 并标 `ok`。来源 ID 必须唯一，网址去掉片段后不能与旧来源或同包重复。每个新来源至少被一条新增事实引用，每条新增事实及指标都要引用新增来源。滚动页面优先找当期独立原件，需复用旧地址时核对完整文档。跨站同本由研究任务按发行人、公告号和期间识别，避免重复计算。

只允许向已有章节追加 `statements` 和 `metrics`，新财报可同时提交 `financial_review`。缺少对应事实或同期间指标时禁止切换。worker 在匹配的旧版本上生成完整候选，更新截止，保留公司身份、历史资料、假设及监控映射。合并后再次执行结构、4 MiB 大小、全文、就绪和版本检查，沿用备份与原子导出流程。该路径不创建新定时任务或修改数据库结构。

### 文档与财务复核关联

UPDATE以当前完整基线为基础保留仍有效内容，追加有证据的实质新增或更正。十部分均须保留有效陈述，商业模式、盈利驱动、财务质量、风险四部分各须有证据支持的事实；至少保留一条有证据的核心假设和一条有证据的监控映射。

`financial_review` 切换新财报时，下列关联须一起完成。

| 检查项 | 要求 |
| --- | --- |
| 来源 | `financial_review.source_id` 存在于 `document.sources`，其公开和可得时间满足材料截止要求。 |
| 事实 | `sections.financial_quality.statements` 至少一条 `kind=fact` 的 `evidence_ids` 包含该来源 ID，正文说明对应报告期间及会计口径。 |
| 指标 | `sections.financial_quality.metrics` 至少一项 `period` 与 `financial_review.period` 字符串完全相同，且 `evidence_ids` 包含该来源 ID。 |
| 核验标记 | `financial_review.latest_available_checked=true` 有实际财报和目录核验支持。 |

仅添加新指标、只改 `source_id` 或期间，会使上述关联不完整。服务器通过 `financial_review_links` 和 `readiness_reasons` 返回安全诊断。关联检查包括六个布尔字段 `review_present`、`latest_available_checked`、`source_exists`、`fact_references_source`、`metric_references_source`、`metric_matches_period`，最后一项同时检查该指标的期间及来源。云端补齐实际关联后重新提交。未取得新报告时保留已核历史财务及未知项，按真实核验结果填写标记。不得通过假事实、改期、编造引用或更改请求的就绪标记绕过校验。

每条文档来源都有 `id/url/title/published_at/available_at/ingested_at/locator`，ID唯一、URL为真实公开HTTP(S)地址。公开日无法可靠确定时 `published_at` 可为null，其余时间和定位须真实。公开时间不晚于可得时间，可得时间同时不晚于材料截止和实际取得时间，实际取得时间不晚于当前时间。仅日期精度须在定位中注明并使用保守可得时点。

陈述使用 `kind/text/evidence_ids`，其中 `kind` 为 `fact/inference/assumption/unknown`。事实须有真实来源引用，未知项可使用空引用。指标使用 `name/value/period/unit/currency/basis/evidence_ids`，数值为整数或精确十进制字符串，必须有证据。所有引用均须指向文档中存在的来源。阿里财年、重列分部和GAAP/non-GAAP，中芯IFRS美元/CAS人民币，兆易产品、渠道和并表口径分别注明。

### 内容保存与覆盖水位

| 本轮结果 | 执行回执 | 发布和进度 |
| --- | --- | --- |
| 实质变化的 `UPDATE` | 导出成功后 `completed`，`outcome=updated`。 | 新版和原始证据一并保存。局部核查也可推进日常水位。 |
| `NO_CHANGE` 或内容不变的更新，已有实际核查 | `completed`，`outcome=checked`。 | 不增版、不导出，不改变原材料截止与最近实质更新时间。 |
| `MISSING` 或实际来源失败，记录了缺口 | `completed`，`outcome=missing`。 | 不增版。来源尝试计入日常进度，保留原文和待核字段。 |
| 旧格式 `INCOMPLETE` 附明确缺口或来源失败 | 兼容为缺失登记成功。 | 只有缺口说明、没有来源时不推进日期。 |
| 无核查且无具体缺口、缺少既有基线的检查 | `incomplete`，`success=false`。 | 不推进。 |
| 校验失败、备份失败、冲突或仅试运行 | 对应错误或 `validated`，`success=false`。 | 不推进。 |

**日常覆盖**使用 `covered_through`。从上一次 `window_from` 续查并回看至 `lookback_start`，避免漏掉跨周末和迟发公告。成功登记至少一个实际读取或尝试的来源且范围连续，才推进到 `coverage.through`。仅刷新材料日期、空窗口跳跃、较早的补查或重放不会推高或倒退该日期。没有任何进度时从原基线日期开始。

**完整核验**使用 `verified_through`。从快照的 `verified_from` 或更早开始，按 `UPDATE` 或 `NO_CHANGE` 明确声明 `complete=true`，有实际来源且全部成功，`gaps=[]`，才前移连续核验截止。回执 `coverage_anchor` 记录本次核验起点。可分段补查，较早一段通过时仍保留后续缺口。核至日常水位后才返回 `coverage_complete=true` 并清空遗留项。期间不完整时，除明确销项外合并保留新旧缺口。

沿用数据库第 7 版。旧表 `research_update_checks.covered_through` 继续存放完整核验日期，日常进度随回执在同一事务持久化。读接口和网页按公司读取两者。旧简式只有正式落库且 `check_recorded=true` 的记录可按服务器受理时间恢复进度，旧回执不改写。统计新任务成功请使用 `success`，不要直读旧表推断最新检查时间。

来源主站失败时查其他交易所、监管机构、公司IR或可信发行人同本，核对发行人、标题、编号、期间和正文表格。经同本完成核实后，在覆盖来源列实际成功读取链接，摘要说明读取过程。关键原件仍未取得时，正文用 `unknown` 写明“缺失链接”、文件、待核字段、实际尝试来源和下次条件，覆盖记录相应缺口。确有已知URL且实际访问失败才登记 `failed`，链接尚未定位时只记录真实目录或搜索入口；不得猜URL、编来源或引用搜索摘要生成财务事实。

状态包括 queued、running、validated、no_change、incomplete、conflict、failed、committed_export_pending、completed；混合终态可为partial_success。保存与待导出回执同事务提交，导出失败固定60秒退避重试，不重复增版。网页直接读DB，因此可能出现数据库已更新但导出待重试。

任务和各公司均有 `success`。全部公司成功时任务才成功。`completed` 包含无新增与资料缺失的成功核查。只有 `committed=true` 和 `exported=true` 同时满足并复核版本与指纹后才报告已发布。`committed_export_pending` 保留已提交的进度并继续重试导出，恢复前不报告发布成功。每家公司独立提交，回查终态和快照。旧回执中的 `no_change` 与 `incomplete` 保留原状。

### 分阶段诊断

| 错误码 | 定位与后续动作 |
| --- | --- |
| `invalid_payload` | 入队合同字段、JSON类型、编号或时间有误，核对参数后用新编号提交更正内容。 |
| `document_validation_failed` | 文档结构、来源时间、指标或引用校验失败，依据安全 `validation_code` 修正文档。 |
| `document_identity_mismatch` | 文档公司与当前项公司不一致，核对公司及证券身份。 |
| `document_cutoff_mismatch` | 文档 `as_of` 与顶层材料截止不一致，按真实材料截止统一。 |
| `research_readiness_regression` | 新版使既有基本面就绪退化，核对 `readiness_reasons` 和 `financial_review_links`，补齐真实事实、财务关联及核心研究。 |
| `baseline_read_failed` | 旧基线读取失败，核对服务端持久数据及兼容情况。 |
| `backup_failed` | 保存前备份失败，核对持久目录和备份错误。 |
| `base_hash_conflict` | 当前版本已变化，读取新快照并重新整理更新。 |
| `stale_document` | 文档材料截止早于当前基线，核对截止及最新版本。 |
| `invalid_document` | 追加保存阶段校验失败，按安全诊断核对文档。 |
| `export_failed` | 数据库已保存，按原编号等待导出重试并核查持久目录。 |

`last_attempt` 提供结果、状态、错误码、材料截止、尝试时间、保存及导出标记和安全诊断。仅当已认证调用身份与该条尝试一致时，快照额外返回其 `run_id`，可据此通过 `research_get_run_status` 恢复查询。其他身份无法取得编号和回执。快照不含调用身份或请求正文。诊断只返回受约束的校验码、就绪原因和关联检查结果。旧回执的 `validation_or_backup_failed` 可能缺少阶段明细，需要结合当时提交文档和只读诊断复核。

待处理项及历史回执可能缺少新诊断或覆盖字段，无历史尝试时 `last_attempt` 可为空。调用方按实际状态和已有字段处理，保存或覆盖结论由处理后的回执及最新快照确认。

## 可选MCP与OAuth

本地/镜像支持官方Python MCP SDK 2.3.0及PyJWT 2.15.1。开发依赖包含二者；单独安装工具端使用项目 `research-mcp` extra。REST使用者无需启动MCP。

MCP是独立纯HTTP入口 `python -m stock_watch.research_mcp`，监听8001；Compose中为显式 `research-mcp` profile，默认不启动，不带任何调度。Docker镜像包含依赖，新增Nginx模板分别路由REST、`/mcp/research`与 `/.well-known/oauth-protected-resource/mcp/research`；研究路径正文限制4MiB。

MCP要求外部OAuth身份提供方，服务不自行实现登录、令牌签发或刷新。配置：

```dotenv
RESEARCH_MCP_ENABLED=false
RESEARCH_MCP_ISSUER=https://你的身份提供方
RESEARCH_MCP_RESOURCE=https://stock.janettepa.uk/mcp/research
RESEARCH_MCP_JWKS_FILE=/data/research/oauth/jwks.json
RESEARCH_MCP_POLICY_FILE=/data/research/oauth/policy.json
```

启用前由管理员把提供方的公开JWKS保存到上述持久文件，策略文件保存为：

```json
{"subjects":["提供方的研究账号subject"],"revoked_jtis":[]}
```

信任材料逐请求重新读取，允许替换JWKS轮换公钥、移除subject撤权或添加jti即时拒绝令牌；不会跟随令牌中的URL下载密钥。仅接受RSA至少2048位/RS256，验证签名、issuer、audience、sub、iat、exp，令牌有效期最多1小时。只读需要 `research:read`，提交还需 `research:write`。Bearer REST密钥不能认证MCP；OAuth主体以issuer+subject的不可逆指纹隔离任务，不向工具或页面返回原subject。

提供方需为上述resource颁发access token并提供标准OAuth发现、授权码/PKCE、客户注册及刷新/撤销能力。ChatGPT连接使用其管理页给出的实际redirect URI，不能猜回调地址或把网页会话当OAuth。工具声明分别为只读/写入，写工具权限按真实平台能力授权，不以只读标注或匿名写绕过。

本地离线SDK测试覆盖真实HTTP传输、资源发现、签名令牌、三工具往返、scope/主体/受众/期限校验、撤权/公钥更新与畸形JSON。Auth0实际账户登录、旋转刷新、生产MCP发现和真实JWT往返已验证，11月11日三家v3真实保存及导出已核验。12月1日修订的保存规则和云端流程须以对应版本离线测试、发布结果、平台正文回读和后续真实回执验收。

网关当前作为受保护独立Compose项目stock-watch-research部署，文件在服务器shared/research-mcp/compose.yaml，与业务镜像同digest；仅回环8001、UID10001、只读根、192MiB限制。它仅装载研究配置，不携带企业微信/模型/门户/REST凭证。既有受限发布流程只管理app/worker，后续业务发布须经可信管理连接同步网关镜像并核验schema/合同兼容，不能假定CI会自动更新这一独立服务。固定部署脚本未因此扩大权限。

## 检查与排障

先查询run回执，再查询snapshot和网页。网络超时先查原编号，同请求重试保持编号和内容一致。冲突后重读基线；`incomplete` 按具体缺口补查；内容已保存但 `coverage_complete=false` 时继续补查原窗口；`committed_export_pending` 核对持久目录、导出锁和权限并等待原任务重试。每家公司分别确认内容、覆盖和导出结果。

导出包含跨进程非阻塞目录锁与一致读快照，逐文件原子替换，索引最后写；保留调用方事务。备份与远程研究均不占数据库写事务。

工程测试全离线。生产版本、网关兼容、平台实际保存正文和真实研究执行分别登记。验收需看到该公司真实 `run_id` 的终态、提交和导出标记、新旧版本及哈希，并重读快照确认内容和覆盖水位。源码、测试或提示词修订通过后，继续按这些回执验证实际结果。
