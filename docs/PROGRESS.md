# 项目进度

更新时间：2026-10-22（Asia/Shanghai）

## 已确认基线

- 当前目录起初没有 Git 仓库，只有 `CODEX_PROJECT_PROMPT.md`、`stockNews.zip` 和 `selfhost-wechat-push.zip`。
- 已先创建安全 `.gitignore`，再初始化本地 `main` 分支；没有需要保留的历史、remote 或未提交工作树。
- 已保留原始 ZIP，并解包到 `legacy/`：旧云函数是 Python 2.7 + COS seen；新闻源已是东方财富 JSONP；分析提示词仍写死三家公司；推送仍是 ServerChan。
- 自建推送服务已具备 `/push`、Bearer 鉴权、企业微信 token 缓存/刷新、UTF-8 分段、失败检查和 `/health`；缺少回调、SQLite 配置、worker 和调度。
- 旧推送测试全部是模拟响应，不能作为真实微信投递证据。

## 阶段 0～2：代码完成、离线模拟验证通过

- Python3.12工程已建立，保留旧接口；本地Git已有输入基线提交，服务器Git自动部署留在阶段4。
- SQLite schema v2、幂等迁移、默认三公司及原搜索别名、稳定目标ID、生效时间、全局推送等级、乐观版本、审计与确认机制已实现。空名单初始化不会恢复默认股票，v1暂停状态迁移保留。
- 东方财富JSONP、动态股票/行业查询、动态关注点提示词、重大/重要/普通分析、24小时/10条/15天规则、首次基线、旧24位ID兼容及seen导入已实现。
- 全局监控租约、计划槽唯一键、北京时间09:00至15:00边界、失败保留重试状态、事务outbox和可恢复分段投递已实现。显式单目标补查1～24小时，最多10条，真实写入需确认通知上限。
- 企业微信加密回调、企业/应用校验、管理员白名单、持久MsgId/事件去重、明确指令、成员上下文、异步自然语言结构校验、版本冲突及原子多操作已实现。配置/审计/inbox/回执同事务，管理回执只给发起人。
- 自然语言批量删除先确认范围与版本；模型失败不修改。领取任务与投递使用独立租约标识，重启恢复不会再次应用已完成修改。
- CLI已实现初始化、配置/指令、一次监控、dry-run、显式补查、worker、状态、测试消息、旧seen导入、online备份、dead消息重试及临时库演示。所有模拟monitor/worker自动隔离正式数据库，fake worker不调用真实模型。
- Compose固定stock-watch项目、app/worker同镜像同持久目录、Caddy证书固定卷、非root UID10001、只读根文件系统、日志轮转、health/ready/版本接口已配置。

## 实际执行的验证（2026-10-21）

| 检查 | 实际结果 |
| --- | --- |
| `.venv\\Scripts\\python.exe -m pytest -q` | **151 passed**，完全离线，包含加密新增方向→保存配置→下一轮实际检索/分析→模拟定向回执及预警闭环 |
| 原服务 `python -m unittest discover -s legacy\\selfhost-wechat-push -p test_relay.py -v` | **17 tests OK**，原始模拟推送基线 |
| `python -m compileall -q stock_watch` | 语法检查通过 |
| `python -m stock_watch init-db` | schema2、SQLite3.50.4、journal=delete、monitor_enabled=false |
| `python -m stock_watch demo` | 独立临时库：动态方向实际进入查询，后续轮次产生并模拟投递分析结果 |
| `python -m stock_watch monitor --dry-run --fake` / `backfill --target 603986.SH --hours 24` | 模拟预览通过，不改变正式seen/任务，不投递真实消息 |
| Compose CLI解析生产/开发配置 | 固定项目名stock-watch；生产app/worker无发布端口；开发override仅127.0.0.1:8000，Caddy80/443 |
| Git check-ignore | 真实.env、私钥、虚拟环境、数据库、备份、日志均被排除 |

环境：uv创建的CPython3.12.12，cryptography50.0.2、tzdata2026.5、pytest9.1.1；没有调用真实微信、DeepSeek或东方财富接口。当前SQLite3.50.4未含WAL-reset修复，已采用DELETE journal；容器SQLite具体版本仍待实际构建检查。

## 本地启动验收

- 业务代码提交：`3169b1bb4f2b9c75d56df1593b166d7856f6d041`；初始输入基线：`10ba929`。无remote，未推送。
- 已启动本地API：`http://127.0.0.1:8000`，实际监听PID12236（2026-10-21启动记录），仅绑定127.0.0.1。`GET /health` 返回code0/status=ok/version0.1.0，`GET /ready` 返回code0/status=ready；两者build_sha均为上述业务提交。
- 日志在已忽略的 `data/app.stdout.log` 与 `data/app.stderr.log`。本地SQLite schema2、monitor_enabled=false，正式outbox/管理任务/监控轮次均为空。
- `python -m stock_watch worker --once --fake` 实际执行成功；其心跳和队列处理只发生于临时快照，正式库无任务/投递副作用。未启动常驻真实worker；正式worker心跳因此不应被标为已验通。
- 自动审批拒绝了常驻普通worker启动：即使MONITOR_ENABLED=false，普通worker仍可能消费正式队列并调用DeepSeek/投递企业微信，与本轮不调用真实外部接口的边界不符。已采用只启动API、隔离模拟worker的安全替代，无需为本轮继续开发操作平台后台。
- 本次启动是本地开发服务，不是生产WSGI/容器/HTTPS部署；文档后续提交不改变当前运行的业务代码SHA。

## 阶段 0～2 当时的执行边界（历史记录）

- 不部署生产服务器，不启用真实定时监控，不停用旧云函数，不发送真实微信消息，不消耗 DeepSeek 额度。
- 阶段 3/4 的真实服务器安装、迁移切换和 Git 自动部署留待后续阶段。

## 阶段 0～2 结束时的待验证项（历史记录）

- 企业微信 CorpID/AgentID/Secret、回调 Token/AES Key、管理员与测试收件人。
- HTTPS 域名、企业微信后台回调保存、客户端双向消息、DeepSeek 与东方财富真实网络表现。
- 服务器资源、Docker Compose、重启持久化和真实迁移切换。
- 本机Docker CLI可用，但Docker daemon未运行；本轮未构建/运行容器。现有Compose只完成静态解析，不能据此声称容器验收通过。
- 阶段3首次部署入口/发行包与完整服务器实操手册、阶段4bare Git/部署队列/状态/回滚脚本未进入本轮实施；`docs/DEPLOY_FIRST_TIME.md`明确为后续边界说明。

后续账号后台页面、字段及预期结果见 `docs/WECOM_SETUP.md`；当前无需为离线开发操作平台后台。官方资料核对见 `docs/REFERENCES.md`。

## 阶段 3：首次服务器部署（2026-10-21）

操作者在本聊天推进首次部署，并明确提出由助手通过本机现有服务器连接接手。普通 Windows 沙箱进程启动持续失败；经沙箱外只读检查恢复命令通道，使用已有 `stock-server` SSH 配置与严格主机密钥校验连接，实际主机名为 `vultr`。未读取或输出私钥、真实账号密钥或完整消息。

### 本轮新增与执行范围

- 新增 `compose.host-nginx.yaml`、`deploy/nginx/stock-watch.conf`、`scripts/deploy-host-nginx.sh`、`scripts/package-release.py`，更新首次部署说明。原 Compose 的 Caddy 模式保留；本次服务器使用已有宿主机 Nginx，app仅绑定127.0.0.1:8000。
- 服务器确认 Ubuntu20.04.6/x86_64、Docker28.1.1、Compose2.35.1；已有 Nginx/MySQL/trojan-go。仅修改 stock-watch 专用站点并留备份，原域名配置及这些服务保留，未重启整机。
- 操作者已执行 HTTP 校验和 acme.sh 签发。本轮直接接手启用 HTTPS/HTTP跳转及应用反向代理，证书副本路径 `/srv/platform/certs/stock.janettepa.uk/`；检测到 root acme.sh `--cron` 任务且 cron active。已验证签发/安装/reload，未强制续期演练。
- 服务器发布目录 `/srv/stock-watch/releases/aa24ee28ab3b69fd133c3b0cca3f3176012ad6f2`，`current`指向该目录；配置 `/srv/stock-watch/shared/.env` 为0600，数据 `/srv/stock-watch/shared/data/` 为UID/GID10001持久目录。
- 服务器创建空外部凭证模板，仅生成本服务随机 PUSH_TOKEN 并写入私有文件，不输出其值；企业微信和DeepSeek凭证尚未填写。MONITOR_ENABLED=false，正式outbox/管理任务/监控轮次为空，未访问真实新闻/模型或发送真实微信。
- 镜像 `stock-watch:aa24ee28ab3b69fd133c3b0cca3f3176012ad6f2`，实际镜像ID `sha256:e0a01819f8f99750b72441a780ce12021c0330f8a67e9686ea8ac12011d4d4ef`。Python3.12镜像内SQLite3.46.1，schema2，journal=delete。
- 白名单发行包 SHA256 `0a009a3e07ff98b478e3604bf8ea249bb9463fd9690dd81a07262bf8e3f45a9e`；归档manifest记录代码SHA和部署文件SHA，部署文件尚未提交，因此代码SHA不代表部署配置也已提交。首次SHA256侧文件因Windows换行校验失败，在解包/执行前停止；已修正为LF并重新打包，实际校验OK后执行。

### 实际命令及验收

| 实际执行 | 结果 |
| --- | --- |
| `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes stock-server hostname` | 返回vultr，现有SSH密钥登录成功 |
| `.venv\Scripts\python.exe -m pytest -q` | 部署前及交付前均151 passed，完全离线 |
| `.venv\Scripts\python.exe scripts/package-release.py`；`scp`上传归档和`.sha256`；服务器`sha256sum -c` | 白名单归档校验OK，无.env/数据库/私钥/日志/legacy |
| 发布目录下 `bash -n scripts/deploy-host-nginx.sh` 和 `bash scripts/deploy-host-nginx.sh aa24ee28ab3b69fd133c3b0cca3f3176012ad6f2` | shell与Compose解析、镜像构建、初始化、空队列检查、app/worker就绪、Nginx配置及HTTPS验证通过 |
| 本机 `Invoke-RestMethod https://stock.janettepa.uk/health`、`.../ready`；`curl.exe -sSI http://stock.janettepa.uk/deployment-check` | 公网HTTPS证书校验成功，health/ready均code0，SHA一致；HTTP301指向对应HTTPS路径 |
| 服务器 `bash /srv/stock-watch/incoming/host-acceptance.sh` | SQLite在线备份、临时目录恢复、integrity_check和schema/config_version比对通过；随后两个容器force-recreate并重新healthy，持久元数据一致 |
| `docker exec stock-watch-worker-1 python -m stock_watch worker-health`、`status` | worker ready；schema2/config_version1；monitor=false；outbox/tasks/runs为空 |
| 指定字段`docker inspect`与文件权限检查 | app/worker均10001:10001、readonly=true、内存上限192MiB、restart=unless-stopped；环境文件0600 |
| `systemctl is-active nginx mysql trojan-go cron` | 四者均active |
| `docker stats --no-stream`、`free -h`、`df -h /` | 一次采样app45.08MiB/worker20.16MiB，主机available481MiB、磁盘剩余6.2GB；不是负载峰值测量 |

实际备份 `/srv/stock-watch/shared/data/backups/acceptance-20261021T143505Z.db`，文件名使用UTC。容器重建前后schema2、config_version1、outbox/tasks/seen均0；恢复测试使用独立临时数据库，没有覆盖正式库。

Docker提示宿主机缺少swap限制能力；已核对内存上限生效，但未把swap限制或负载压力验收标为完成。原宿主机swap和其他服务不变。

### 剩余项与并行修改

- 真实企业微信应用/管理员/指定成员/回调后台保存、DeepSeek及新闻网络联调，尚未执行。需要密钥只写共享.env并重建容器，不能粘贴进聊天或提交。
- 自动监控保持关闭；旧系统是否仍在运行、最终seen迁移及启用切换仍需操作者确认。没有停用旧云函数。
- 容器重建、首次备份与隔离恢复已通过；整机重启、长期负载峰值、异地备份、自动续期和数据库回滚演练尚未验证。
- 本轮未实施或验证Git自动部署。执行期间本地出现非本轮创建的`.github/`和`compose.registry.yaml`，保持原样，未加入本次发行包，也未提交任何文件。

## 阶段 4：GitHub 构建与镜像部署（2026-10-21，进行中）

- 操作者要求由助手直接完成可执行的项目工作，仅在缺少账号权限、凭证或业务决定时询问。目标仓库为 `https://github.com/qinyinxiaoyun/stockWatcher`；SSH 只读查询远端成功，初次查询为空仓库，已设置 `origin`。
- 新增 `.github/workflows/build-deploy.yml`、`compose.registry.yaml`、`scripts/deploy-image.sh`、`tests/test_image_deploy.py` 和 `docs/GITHUB_DEPLOY.md`。路线改为 GitHub Actions + GHCR，替代原阶段4服务器 bare Git 构建计划。
- PR仅离线测试；main推送先测试、构建amd64/arm64镜像、用无网络容器初始化验收，随后才按开关部署。官方构建Actions已通过GitHub SSH只读查询固定到具体提交。部署使用镜像digest、生产串行锁，并拒绝被main新提交替代的过期构建覆盖生产。
- 复用首次部署的project、共享.env、data、UID/GID和Nginx。部署校验镜像revision、先备份再迁移，待消费队列默认阻断worker启动；app SHA和worker本轮新心跳分别检查。schema变化时不自动恢复旧数据库或旧应用。
- 新增19个离线部署场景，验证输入拒绝、真实队列阻断、可读备份、幂等重跑、镜像/就绪SHA错误、旧心跳拒绝及schema变化禁回退。测试通过本机Git Bash和Docker替身执行，不访问服务器或外部业务接口。

### 本轮实际验证与命令

| 实际执行 | 结果 |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -q` | **170 passed in 42.18s**，包含151项原有测试与19项部署测试，完全离线 |
| Git Bash `bash -n scripts/deploy-image.sh` | 通过 |
| `tmp/actionlint/actionlint.exe -shellcheck= .github/workflows/build-deploy.yml` | 官方actionlint v1.7.12校验通过；临时工具位于已忽略tmp并核对发行校验和 |
| `docker compose --env-file tmp/compose-validation.env -f compose.registry.yaml config --format json`（通过子进程提供无凭证插值变量） | 实际解析通过；app/worker同镜像、无build、app仅127.0.0.1；不依赖本机Docker daemon |
| `git diff --check`；已跟踪源码及原始ZIP常见私钥/API-key标记和敏感归档路径扫描 | 通过；未输出敏感内容；原ZIP保留 |
| 公网 `GET https://stock.janettepa.uk/ready` | code0/status=ready，仍为首次部署SHA aa24ee28ab3b69fd133c3b0cca3f3176012ad6f2；本聊天未重写首次部署 |

### 尚待真实验证

- GitHub实际构建、容器SQLite版本、镜像首次切换与故障回退演练，以实际工作流与服务器结果为准，不能以离线测试替代。
- SSH推送权限已可用；管理仓库Secrets/Variables需要GitHub API授权。首次官方CLI设备登录因网络超时未保存，正在使用官方设备授权协议重试；凭证仅保存本地已忽略.env，不进入代码、日志或聊天。
- `DEPLOY_ENABLED` 尚未开启；首次监控保持false，真实微信/模型/新闻联调与旧系统迁移切换沿阶段3单独验收。

## 阶段 4 续作：受限自动部署（2026-10-22）

- 已提交并推送 `bcfb607547d6a5d214379bf95f1a0eeae9b9097e` 到操作者指定的公开仓库。首次真实工作流 <https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39620179381> 的test与image任务均成功；deploy因尚未配置开关而跳过。
- GitHub真实构建已发布amd64/arm64镜像并通过无网络容器初始化；日志确认容器SQLite3.46.1。不能再把镜像构建标为未验证。服务器此时仍运行阶段3首次部署版本。
- 操作者已完成设备授权；本地凭证只存已忽略的 `.env.github`，API核对账号为qinyinxiaoyun且对该仓库具有admin权限；不在聊天或日志输出Token。
- 原先不限制命令的root专用密钥方案被自动审批拒绝，未执行。已改为 `restrict,command="/usr/bin/python3 -I /srv/stock-watch/deploy-tools/github-gate.py"`：仅接收固定deploy命令、16KiB内的严格JSON、本仓库digest和完整SHA；不接受脚本、路径、额外字段或队列审批豁免。
- 新增root控制的 `deploy/github-gate.py`（宿主机工具兼容Python3.8，业务仍Python3.12）及86项纯离线测试；固定读取root不可组写的Compose/脚本，净化执行环境，Docker临时登录目录结束清理。安装时按公钥本身移除该密钥的重复记录，保留其他管理密钥。
- `.github/workflows/build-deploy.yml` 已改为只向固定deploy命令发送结构化请求，不再SCP上传脚本或执行通用远程shell。部署工具更新通过原有可信管理连接独立审核安装。

### 本轮实际验证

| 实际执行 | 结果 |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest tests/test_github_gate.py -q` | 86 passed，包含命令/JSON/注入/路径权限/软链接/登录失败/凭证清理 |
| `.venv\Scripts\python.exe -m pytest -q` | **256 passed in 44.01s**，完全离线 |
| `tmp/actionlint/actionlint.exe -shellcheck= .github/workflows/build-deploy.yml`；`git diff --check` | 通过 |
| 既有严格SSH连接检查目录权限及 `docker ps` | /srv和项目根目录root755，shared为root700；原app/worker持续healthy |

### 受限入口与仓库配置实际结果

- 经既有可信管理SSH安装root控制的gate、固定Compose和部署脚本，文件统一LF。GitHub专用公钥使用restrict和Python隔离模式forced command；没有授予通用root shell。
- 已设置仓库Secrets `DEPLOY_SSH_KEY`、`DEPLOY_KNOWN_HOSTS` 及Variables `DEPLOY_HOST`、`DEPLOY_PORT`、`DEPLOY_USER`；设置过程使用标准输入传递凭证且不显示内容。配置核对时 `DEPLOY_ENABLED=false`。
- 使用该新密钥、关闭SSH代理/其他身份后实际测试：请求 `id` 返回1并明确拒绝非deploy命令；请求 `deploy` 加空对象返回1并明确拒绝无效请求。这两项证明实际SSH限制生效，不只是配置文本检查。
- Windows首次验证因本地私钥继承了额外ACL被SSH拒绝；已只收紧本项目两个忽略凭证文件的ACL到当前用户，再次验证通过。没有为此放宽SSH权限。

接下来开启仓库部署开关并推送本提交，实际镜像切换及验收结果继续记录；自动监控开关仍保持false。

### 自动部署实际验收完成（2026-10-22）

- 已开启仓库 `DEPLOY_ENABLED=true` 并推送 `9c49a76f5462ec5d433e0f310ef3b113b8e35298`。工作流 <https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39703307482> 的测试、镜像和部署最终全部成功。
- 首次deploy在SSH认证时报告 `error in libcrypto`：Windows文本模式向CLI传递Secret时引入CRLF。该次未进入gate，原服务未被停止。已用原始LF字节重设同一受限密钥与主机公钥，仅重试失败部署；本次工作流修订另增加CR清理以避免再发。
- 首次成功镜像切换为 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:995d1c4662dfe9186874b38e37636b8143b290839d8b9d21d612da33d8640dae`；app和worker使用同digest、均healthy、UID/GID10001、readonly=true。`current-image`实际指向该完整提交的image-releases目录；源码首部署current和现有Nginx保留。
- 公网 `/ready` 返回code0/status=ready/build_sha=9c49a76…；容器只读SQL核对worker心跳SHA一致，MONITOR_ENABLED=false、schema2、config_version1、outbox0、async_tasks0，数据库integrity_check=ok。
- 自动生成备份 `pre-image-20261022T010744322836Z.db`；只读核对integrity_check=ok、schema2/config_version1，与正式库相同。文件名用UTC；没有覆盖恢复正式库。
- 项目AGENTS新增执行偏好：在已授权范围由助手直接配置、测试、推送、部署并核实，仅在确需操作者时询问；监控/真实投递/权限扩张仍保留原约束。
- 后续仅凭证换行兼容与文档修订会再经同一流程发布；生产故障回退、整机重启、长期资源峰值、异地备份、真实微信/模型/新闻、旧系统切换仍不标为完成。

### 最终普通推送验证（2026-10-22）

- 普通推送 `1561161b3153d3c720c1947781fe66b12290968a` 后，无需手工服务器命令触发发布；工作流 <https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39704277693> 的test、image、deploy全部success。Windows凭证换行兼容修复已进入正式工作流。
- 公网 `/ready`、app版本、worker本轮心跳均为1561161…；两个容器healthy、10001:10001、readonly=true，同镜像digest为 `sha256:fff4a68c5484da99e50c599dfc10cea0814584d76334d11c52f7d7b019f1aca8`。
- 实际执行只读验收 `tmp/verify-live-deployment.py`：MONITOR_ENABLED=false、schema2/config_version1、outbox0/tasks0；正式数据库integrity_check=ok。最新自动备份 `pre-image-20261022T011438255779Z.db` 的完整性、schema和配置版本均一致；未恢复覆盖正式库。
- 阶段4的推送→离线测试→GitHub镜像构建→受限自动部署主流程已真实验通。末次记录只更新本进度文档，以 `[skip ci]` 提交避免验收记录自身反复触发发布；运行版本仍以上述1561161业务发布为准，后续普通代码推送继续自动部署。

## 企业微信资料准备（2026-10-22）

- 操作者确认DeepSeek API Key已有、旧云函数仍在运行。保留旧流程进行并行联调；停旧/导seen仅适用于后续明确选择新系统接管的切换方案，不是创建应用或联调前置条件。
- 已核对保留旧代码使用COS seen与ServerChan，新服务使用独立SQLite与企业微信；同时启用相同目标可能产生重复分析/通知，但不会互相覆盖去重状态。新监控继续关闭，未修改旧函数。
- 已创建本机 `.env.production.local`：只允许当前用户读取、git check-ignore确认排除；回调Token/AES Key自动生成且未显示内容。企业微信应用资料、成员UserID和已有模型密钥由操作者填入空项，尚未上传服务器或调用真实接口。
- 已更新 `docs/WECOM_SETUP.md` 的创建应用、字段来源和并行/接管边界；本轮仅文档和忽略配置模板变化，无业务代码修改，不重复运行离线测试。

## 企业微信资料同步与无投递预检（2026-10-22）

- 操作者确认私密资料已填写。`tmp/wecom-config.py` 使用项目Settings/WeComCrypto实际校验必填项、正数AgentId、43字符AESKey、UserID及监控关闭；结果通过，管理员1名、收件人1名，未显示任何值。
- `tmp/apply-wecom-config.py` 通过既有严格SSH在共享deploy.lock下执行：确认无待消费任务→停止app/worker→备份SQLite及0600私密环境文件→仅白名单合并凭证→原子替换0600环境文件→重建同版本app/worker→用容器内摘要逐项核对实际配置值。保留原PUSH_TOKEN、数据库路径、镜像版本及其他环境配置。
- 已生成数据库备份 `pre-wecom-20261022T024416649543Z.db`，完整性检查通过；环境备份保留在服务器root私密共享目录，不展示内容。正式库仍schema2/config_version1，待消费outbox/tasks均0；未恢复覆盖数据库。
- 已实际执行 `tmp/probe-wecom-config.py`：公网加密回调GET精确回显随机挑战，错误签名返回403，不创建管理任务；这只是服务端协议验证，不等同于企业微信后台已保存回调。
- 企业微信gettoken鉴权成功，应用信息只读接口返回60020。`tmp/wecom-trust-ip.py` 从错误信息仅提取并确认来源IP `66.135.8.221`，需要管理员后台加入“企业可信IP”。不打印原始上游响应、access_token或带凭证URL。
- DeepSeek仅调用官方 `GET /models`：鉴权成功，配置模型deepseek-flash在可用列表中；没有发起模型推理或消耗推理额度。未发送微信消息，未发起实际新闻分析。
- `tmp/verify-live-deployment.py 1561161b3153d3c720c1947781fe66b12290968a` 只读验收通过：公网服务ready、worker心跳版本一致、MONITOR_ENABLED=false、schema2/config_version1、outbox0/tasks0、数据库完整性ok。文档提交未触发部署，故按实际发布SHA校验。
- 当前需操作者在企业微信管理员后台放行上述IP并保存 `https://stock.janettepa.uk/wecom/callback`，Token/EncodingAESKey使用私密文件既有值。若后台要求域名校验，交由助手处理服务器验证文件。真实指定成员投递、双向指令、付费模型推理和新闻联调仍未验收；旧云函数保持运行，新监控保持关闭。
- 本轮未修改业务代码或测试，仅修改私密运行配置及文档；未重复运行已通过256项的离线测试。

## 企业微信后台字符限制兼容修正（2026-10-22）

- 操作者后台提示：配置可信IP前须先设置可信域名或接收消息服务器URL；EncodingAESKey只允许字母数字。仅格式检查确认原AESKey长度43，但非纯字母数字，原因是助手此前一次性生成标准Base64时可能包含+/，与后台UI不兼容。
- 已采用随机32字节→完整标准Base64去padding→仅接受ASCII字母数字43位候选的拒绝采样，并验证严格解码32字节及重新编码一致。仅轮换AES字段，保留Token、企业/应用/成员资料、DeepSeek、PUSH_TOKEN等其他值；不修改底层协议解密逻辑或官方向量兼容性。
- 实际执行 `tmp/rotate-wecom-aes.py`，更新既有本机私密文件以保留ACL，再复用空队列/私密备份/SQLite备份/原子环境更新/容器重建流程同步服务器，摘要核对本地与app/worker实际配置一致。未显示新旧密钥。新备份为 `pre-wecom-20261022T030254596469Z.db`。
- `tmp/wecom-config.py` 校验通过，并新增后台字符范围检查；`tmp/probe-wecom-config.py --callback-only` 的公网新Key加密GET回显和错误签名403均通过；只读运行验收仍schema2/config_version1、数据库完整性ok、outbox0/tasks0、worker心跳正常、监控false。
- 实际执行完整离线回归 `.venv\Scripts\python.exe -m pytest -q`：**256 passed in 43.24s**。未发送微信消息、未调用模型推理，旧云函数未修改。
- 当前需管理员重新读取本机私密文件的新AES值，先保存API接收回调（URL、Token不变），成功后再添加可信IP66.135.8.221。服务端合成验证已通过，企业微信后台保存与真实收发仍待用户反馈验收。

## 企业微信真实双向收发验收（2026-10-22）

- 操作者确认API接收回调及可信IP已保存。实际执行 `tmp/probe-wecom-config.py`：加密回调精确回显、错误签名403；企业微信token鉴权及应用信息接口通过（code0），应用匹配且指定收件人在可见范围内。DeepSeek仍只请求模型列表，鉴权通过且deepseek-flash可用。
- 操作者在“股票新闻助手”企业微信应用会话发送“帮助”，并确认客户端收到回复。实际执行 `tmp/verify-wecom-roundtrip.py`，只查询状态、计数及内部收件人一致性，不读取/输出完整消息、成员ID或凭证。
- 正式库inbox done1、回复outbox sent1，完成的接收/投递配对1条且收件人仅为消息发起人；pending outbox0、模型意图任务0、monitor_runs0。schema2、config_version1、integrity_check=ok，worker心跳与实际发布1561161…一致，MONITOR_ENABLED=false。
- 本轮完整离线验证 `.venv\Scripts\python.exe -m pytest -q`：**256 passed in 42.08s**。
- 已实际执行 `tmp/prepare-single-news.py`：从生产worker按现有首个启用目标兆易创新、单条查询、page_size1、max_attempts1抓取并保留1篇公开新闻，未调用模型/投递/写正式库。输入为证券时报网《两融余额九连降 累计缩水950.28亿元》，发布时间2026-10-22 10:14（Asia/Shanghai），URL为 <http://finance.eastmoney.com/a/202610223903781079.html>；上游返回的是新闻摘要，尚未读取全文。
- 操作者明确批准以该篇进行最多1次DeepSeek分析及向既有唯一测试成员发送1条“联调测试”结果；自动监控保持关闭，旧云函数继续运行。实际执行结果在后续条目记录，不能仅凭授权将真实模型/业务投递标为通过。

## 授权单篇真实业务接口验收（2026-10-22）

- 实际执行 `.venv\Scripts\python.exe tmp/run-single-news-acceptance.py`。直接复用已部署版本的Eastmoney样本、DeepSeekAnalyzer与WeComClient.send_chunk，不运行MonitorService/CLI monitor，不触发调度或初始化正式数据库。
- 固定同一已审阅新闻和目标；DeepSeek模型deepseek-flash、max_tokens1200、max_attempts1，传输计数硬限1次。输入为上游新闻摘要，未假称读取全文；输出通过项目结构及目标约束校验，分类“普通／不确定”。本条测试消息用于展示接口结果，不代表这类普通新闻符合正式预警阈值。
- 唯一收件人与此前“帮助”成功回执的发起人内部一致；发送请求硬限1次，遇token失效、超时或结果不确定也不补发。企业微信返回code0/accepted_chunks1，消息911 UTF-8字节，含“联调测试”和监控关闭提示；未记录或输出成员ID、完整消息、msgid、Token或上游原始响应。客户端是否收到这条测试消息尚未另行确认，之前“帮助”回执已由用户确认收到。
- 实际结果model_requests1、send_requests1、messages_accepted1，run phase=completed。持久化防重账本位于 `/srv/stock-watch/shared/data/acceptance/news-cf0d3073f4911460a078dda4.json`，目录0700、文件0600；该样本同一run_id再次执行会拒绝调用，不允许删除账本后重试。本次单次推理/投递授权已使用，后续真实任务按新授权范围执行。
- 本脚本SQLite连接全部mode=ro；执行前后关键表计数与版本一致：seen_articles0、outbox1（此前帮助回执）、monitor_runs0、async_tasks0、config_version1，PRAGMA及app_meta schema均2，integrity_check=ok。该比较是计数及版本检查，不是逐行内容一致性证明；worker常规心跳继续写入monitor_state。
- MONITOR_ENABLED=false，实际发布仍1561161…，旧云函数未修改。已完成真实接口小范围联调；自动调度、首次基线/正式筛选与持久投递、真实配置修改及自然语言管理、生产故障回退/整机重启/长期负载/异地备份、旧系统切换仍未验收或启用。

## 发布恢复修复与上线决定（2026-10-22，已验证并发布）

- 操作者授权处理发布恢复问题；关注名单及现有配置保持到上线，不导入旧系统seen，计划非交易时段切换，系统升级暂缓。自动监控保持关闭，旧系统本轮不改动。
- 修复目标：队列非空在停服务前拒绝发布；停前验证旧app/worker身份、健康、版本及数据库；停后队列竞态或候选失败时，在结构兼容前提下恢复原先运行的旧worker。GitHub入口仍不能提交队列审批豁免。
- 补充恢复边界：数据库不仅比较user_version，还比较稳定DDL指纹；备份失败也有停前结构证据；发布记录写入失败恢复旧state/marker；原本停止、不健康或无法确认身份的服务不自动接管。
- 当前正在补充离线回归和无业务网络、独立Compose/临时数据库的Docker隔离演练；验证和真实发布结果将在完成后记录，未提前标为完成。

### 修复验证完成，准备发布

- `scripts/deploy-image.sh` 已实现上述保护，并确保EXIT trap临时文件清理失败不会中断旧服务恢复；发布成功前不会记录成功，失败不覆盖正式数据库。
- 实际执行 `.venv\Scripts\python.exe -m pytest tests/test_image_deploy.py -q` 首轮35 passed；随后补齐候选app启动时入队、旧app版本/worker心跳不符、清理失败与原软链接恢复边界。最终完整 `.venv\Scripts\python.exe -m pytest -q`：**277 passed, 1 skipped in 133.04s**。跳过仅为Windows不能可靠创建真实Linux软链接的用例，交由Linux CI验证；其余测试全离线。
- 实际执行Git Bash `bash -n scripts/deploy-image.sh`、Python `-m py_compile scripts/verify-deploy-recovery.py`、`git diff --check` 均通过；并行只读复审确认没有扩大GitHub gate权限、队列审批豁免或正式数据恢复权限。
- 在服务器实际执行 `tmp/release-recovery-ops.py upload-probe` / `run-probe /srv/stock-watch/recovery-checks/tool-pf0jj6md`（经原有严格管理SSH）。工具使用真实旧镜像9c49a76…和新镜像1561161…，`network_mode:none`、不开端口、独立环境和临时库，覆盖五项真实Docker案例：停前pending拒绝且原容器ID不变；候选ready版本错误后旧app/worker恢复；SIGTERM期间入队后旧worker恢复且pending保留；原worker停止时拒绝且不启动它；空队列成功更新并保留配置/seen/已投递outbox。**五项全部通过**。
- 本次隔离项目为 `stock-watch-recovery-jenv2_sd`；已清理自身容器和临时业务文件（均为可丢弃fixture），保留摘要 `/srv/stock-watch/recovery-checks/run-jenv2_sd/summary.json`。待测部署脚本SHA256为 `5b5249a6abb1ec490c3935053eb6de6be2f65b94c8a8d6c4f56fcb2b8a1596a4`。未向生产注入故障、没有运行真实监控/模型/投递；给定镜像的Docker/GHCR拉取属于部署控制面，不将其宣称为完全离线。
- 演练前只读生产核对：app/worker仍为1561161…且healthy、MONITOR_ENABLED=false、config_version1、三只股票不变、themes0、seen0、baseline0、monitor_runs0、async_tasks0、outbox sent1且待消费0、integrity_check=ok；业务表指纹为 `e15149082b0f3b1e6187ace2ab73549033bf4360213dac091729039a1a6eeb29`。接下来通过可信管理连接在deploy.lock下备份并原子更新固定部署脚本，再提交普通代码发布；实际结果另记，不将“已验证”混同“已部署”。
- 演练后再次只读核对生产容器ID、版本、数据计数及业务表指纹完全未变。已实际执行 `tmp/release-recovery-ops.py install-tools`：在deploy.lock下校验原脚本SHA256为 `b672ea31e9323ea8f022d5b4d806fc950a1fe4f8a63758f7023df2951c7318b9`，原件备份到 `/srv/stock-watch/deploy-tools/deploy-image.pre-recovery-20261022T060828486042Z.sh`，经语法检查后原子替换为上述已演练的5b5249a6…版本（root0640）。没有改动gate、密钥、权限范围或生产环境文件；此时业务容器仍是原版本，等待普通推送触发部署。

### 普通推送、自动部署及最终验收完成

- 已提交并普通推送 `f104a7b7ddcd8025adb8c00020f76fbd1d729f7a`。工作流 <https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39732211177> 的test、image、deploy均success；没有手工执行生产容器切换命令。GitHub Linux CI实际 **278 passed in 45.08s**，包含Windows跳过的真实软链接恢复用例；双架构镜像构建、实际镜像禁网初始化检查均通过，容器SQLite3.46.1。
- 正式镜像为 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:23b40bfc8ab96933426ab0f5c8e5d0d8cfb44f3b3e0393f57aec8d500dd53a74`。实际执行 `tmp/release-recovery-ops.py verify-release f104a7b7ddcd8025adb8c00020f76fbd1d729f7a`：两个容器同digest、healthy、10001:10001、readonly=true，镜像revision、公网 `/health` / `/ready`、本轮worker心跳均为f104a7b…；`image-release.env`、`current-image`和运行版本一致，发布目录脚本与受控脚本逐字节一致且为已演练SHA256。
- 正式库及本次备份 `pre-image-20261022T061243285627Z.db` 的integrity_check均ok、schema2/config_version1。配置、股票/别名/关注主题、审计、seen、outbox逐行选取后计算的业务表指纹均保持上述e1514908…不变；seen0、baseline0、monitor_runs0、async_tasks0、outbox仍仅此前帮助回执sent1，待消费0。worker心跳验收时18.34秒新鲜；没有恢复覆盖数据库。
- **本轮发布恢复修复已完成并上线到服务代码；正式监控切换未进行。** MONITOR_ENABLED仍false，三只股票和关注配置未变；不导入旧seen，不修改旧云函数，非交易时段切换由操作者安排，系统升级暂不纳入。没有新增真实模型、新闻或消息投递调用。
- 五项故障注入发生在独立Docker项目，不宣称对生产实例做过故障注入、整机重启或长期压力验收。正式调度/首轮基线/筛选投递、真实配置变更与自然语言管理、异地备份和整机重启仍沿原计划分别验收；它们未被本轮发布恢复修复悄然启用。
- 本节最终只更新交付记录，以 `[skip ci]` 提交避免记录自身再次部署；实际运行SHA仍为上述f104a7b业务发布，后续普通代码推送继续走同一受限自动发布流程。

## 未来功能可行性与路线规划（2026-10-22）

- 操作者提出组织内多微信成员独立订阅、个人微信接收和更多信息源，要求先分析并加入未来计划。本轮只修改文档，不实现业务功能，不访问生产、不推送/部署、不修改成员/名单/凭证、不启用监控或真实接口投递；当前服务状态仍以上次验收为准，未冒充本轮重新在线核查。
- 已读取现有配置/数据库、回调权限、抓取、模型分析、seen/outbox及worker源码，并行只读复审。确认当前是全局名单+全局seen+文章级outbox+多收件人同内容，尚无个人订阅隔离，抓取和分析也尚未并行。
- 新增 `docs/FUTURE_ROADMAP.md` 并纳入PLAN阶段5～7：个人微信渠道最小验证→成员订阅/共享抓取和关注组分析→逐源审核启用。AI首版按真实分析需求分组复用，不按成员机械重复调用；分别记录成员投递、基线、撤权和崩溃恢复要求。
- 已查腾讯官方API/订阅消息资料、Tencent/openclaw-weixin官方README与协议、公告/正式数据服务及HKEX条款/IIS。微信插件账号能力和真实收发仍待确认；ClawBot有官方实现，但客户端字段可选不等于主动推送服务端保证；未采用第三方固定额度作承诺。部分企业微信帮助/开发页面本次读取受限，明确留待实际账号核验。
- 信息源按用途许可和技术接口双重门槛规划：优先合规A股公告/IR/可选SEC，HKEX等先取得适用授权；不把公开网页或robots许可等同于可抓取、AI处理和多人分发权。未申请服务、调用付费接口或承诺供应商费用。
- 实际执行 `.venv\Scripts\python.exe -m pytest -q`：**277 passed, 1 skipped in 114.49s**（Windows真实Linux软链接用例跳过，非新增失败）；`git diff --check`通过。仅docs变更，未提交/推送或触发CI/部署。未来需求状态均为规划，不能替代现有正式切换或称为已实现。

## 新监控正式启用与自然首轮验收（2026-10-22）

- 操作者明确要求“现在打开新的监控”，并在确认问题中回答“已停用，且没有运行中的任务”，确认旧服务全部定时触发器已停用、无运行任务。该授权允许既定监控流程的真实抓取、模型调用及原配置成员投递，不包括随意测试广播或未来多成员/信息源功能。旧平台停用依据操作者确认，助手未登录腾讯云后台独立核查，未删除旧函数或COS。
- 保留前一任务尚未提交的未来计划文档。本轮未改业务代码、未推送/部署镜像、未升级系统、未导入旧seen、未增加来源/成员/股票/关注点；只把生产共享环境MONITOR_ENABLED=false改为true。
- 启用前实际执行 `tmp/release-recovery-ops.py snapshot` 和 `tmp/activate-monitor.py status`：app/worker均f104a7b…/healthy/monitor=false，schema2/config_version1、3只股票、themes0、seen0/baseline0、monitor_runs0、async_tasks0，outbox仅之前帮助回执sent1且待消费0。原始目标effective_at为初始epoch，满足静默基线语义；既有凭证和唯一收件人只做存在/格式检查，没有打印内容或发送测试消息。
- 已实际执行 `.venv\Scripts\python.exe tmp/activate-monitor.py enable`：通过原有严格管理SSH，在共享deploy.lock下核对可信发布与旧健康/新鲜心跳→复查空队列→停止旧app/worker→备份环境及SQLite→原子改一行开关→同镜像重建app及唯一worker→核对两服务全部实际环境除MONITOR_ENABLED外逐项相同。没有改GitHub受限入口、密钥、反向代理或数据库内容来强行过检。
- 运行切换时间为UTC `2026-10-22T06:39:04.414491+00:00`（北京时间14:39:04），属于既定工作日监控窗口。此前“非交易时段切换”的计划由本轮明确的立即启用指令取代；未伪称这次发生于非交易时段。数据库备份 `pre-monitor-20261022T063857380383Z.db` 完整性ok、配置指纹一致，环境原件备份root0600；正式库未从备份覆盖。
- app/worker仍使用相同不可变镜像 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:23b40bfc8ab96933426ab0f5c8e5d0d8cfb44f3b3e0393f57aec8d500dd53a74`，BUILD_SHA仍f104a7b…，MONITOR_ENABLED在二者内均true、healthy、UID10001、只读根文件系统，新心跳已核对。公网 `/health` 和 `/ready` 均code0/SHA匹配。
- **自然首轮14:35时槽**按5分钟宽限机制在14:39:05认领，14:39:20成功完成：fetched239、eligible63、baseline_seen63、analyzed0、queued0、error_count0、耗时15.584秒。3个股票的基线键逐个存在。基线覆盖首次实际返回窗口新闻，不宣称覆盖全网历史；未执行强制monitor、dry-run real、补查或额外定时器。
- **下一自然14:40时槽**14:40:00开始、14:40:14成功：fetched239、eligible63、baseline_seen0、analyzed0、queued0、error_count0、耗时13.764秒。两个自然轮次均无模型分析或新预警；这验证了基线和定时去重，但不能称为已真实命中并投递新的重大/重要新闻。
- 最终只读状态：schema2/config_version1、configuration_fingerprint始终 `d492eb01aaa3f17359f037f590aa926242b51792a8b01e192b4cf945aa97828b`，名单和关注点/等级未变，seen63、baseline3、outbox仍sent1、pending/tasks0，两个monitor_runs均succeeded，integrity_check=ok。日志只提取轮次、计数和耗时，不打印文章正文、收件人或凭证。
- 调度继续按Asia/Shanghai周一至周五09:00～15:00每5分钟，15:05后不执行，当前不自动排除法定休市日；首次启用后不补跑服务离线期间所有历史时槽。下一时槽按实际时钟计算，不为验收伪造时间。
- 本轮完整离线 `.venv\Scripts\python.exe -m pytest -q`：**277 passed, 1 skipped in 113.07s**；既有Windows软链接用例跳过，无新增失败。运行配置和当前状态已同步PLAN/WECOM_SETUP/GITHUB_DEPLOY，未来需求仍为规划，不随监控启用变成已实现。

## TrendRadar 源码调研与本项目对照（2026-10-22）

- 本轮为分析任务，核对公开仓库 `sansan0/TrendRadar` 的 master；GitHub API 返回提交 `68c8916c450f8c8dd36cb88a189f7c2e46681ab5`，提交时间为2026-10-20T11:21:52Z。以源码为主要依据，并检查现有news/analyzer/monitor/db/config/delivery/scheduler及ARCHITECTURE/FUTURE_ROADMAP；不把规划当作已实现。
- 抓取结论：热榜通过NewsNow统一API按平台ID请求，不是TrendRadar自身逐站维护爬虫；支持自定义API与预期域名校验。RSS直接请求feed URL，解析RSS/Atom/JSON Feed并保存feed自带摘要；主采集流程没有逐文章正文抓取。热榜与RSS采用SQLite持久化，保存首次/末次发现与排名等历史。源码：https://github.com/sansan0/TrendRadar/blob/68c8916c450f8c8dd36cb88a189f7c2e46681ab5/trendradar/crawler/fetcher.py 、同版本 `crawler/rss/fetcher.py`、`parser.py`、`storage/sqlite_mixin.py`。
- 个性化结论：关键词匹配和AI兴趣分类是可选筛选路径，AI按兴趣文件提取标签、分批分类、存储已分析状态并处理兴趣变更；分析简报是另一步，主要输入标题/来源/排名/时间，RSS简报输入也没有使用已保存的summary。多兴趣文件和多账号推送不等于成员独立订阅；dispatcher接收同一份报告分发给配置渠道/账号，未见该主链路具有每成员订阅、权限与定向筛选。源码：同版本 `ai/filter.py`、`ai/filter_pipeline.py`、`ai/analyzer.py`、`notification/dispatcher.py`。
- 推送结论：incremental/current/daily分别对应新增、当前、当日范围，不能将模式描述中的“零重复”等同于端到端严格一次。多账号发送任一成功即返回成功；开启once_push时任一渠道成功即记录时段执行，不能替代每成员/每渠道的持久重试。独立AI分析模式与推送模式不同时，当前主流程为避免时间窗混用，会排除RSS/独立展示区输入。源码：同版本 `__main__.py` 的 `_run_ai_analysis`、`_send_notification_if_needed`，及 `notification/dispatcher.py`。
- 借鉴建议（尚未实施）：先扩展统一来源身份/内容版本/游标与共享文章池，再做成员订阅隔离、按实际关注需求复用AI分析、成员+渠道+事件独立投递；采集/分析/推送时段解耦作为后续配置能力。保留现有Python3.12、唯一worker、短事务和持久outbox/分段检查点。股票预警优先补公告/IR等有权使用的来源，NewsNow热榜适合作为舆情补充；不以热度代替重要性，不照搬标题简报作为证券事实判断。与FUTURE_ROADMAP现有方向一致。
- 实际执行：公开源码经web工具读取；只读执行 `rg --files`、`rg -n`、`Get-Content`、`git status --short`，以 `Invoke-RestMethod` 查询公开提交、`Invoke-WebRequest` 阅读固定版本公开源码；执行 `.venv\Scripts\python.exe --version` 为Python3.12.12，完整离线 `.venv\Scripts\python.exe -m pytest -q` 为 **277 passed, 1 skipped in 112.76s**（既有Windows/Linux软链接差异用例跳过）。普通隔离进程因helper_unknown_error无法启动，改用已获自动审查允许的隔离外只读/离线测试命令完成。
- 未验证项：未部署或运行TrendRadar，未实际请求NewsNow/RSS/东方财富、DeepSeek、企业微信或生产服务器；本轮不验证线上即时状态、来源覆盖率、抓取延迟、模型效果及新增来源用途许可。仅追加本节调研记录，保留工作区已有文档变更；未修改业务代码、生产配置、监控开关、订阅或收件人，未真实投递、提交或推送。

## 独立订阅与AI调用粒度设计澄清（2026-10-22）

- 本轮只讨论设计，未实施多成员功能。再次只读核对AGENTS、FUTURE_ROADMAP第2节、analyzer的结果与提示词、monitor分析入队及delivery收件人/检查点；执行Get-Content及git status --short，未读取凭证、运行库或生产服务器。
- 首版建议以“文章内容版本 × 目标 × 规范化分析需求”作为逻辑分析单位，同需求成员复用；推送等级、方向偏好、渠道、静默时间等只影响本地过滤/投递，不因这些字段变化重跑模型。不同公司、关注问题、分析时间范围或私有背景分别处理；不要把不同目标压成一个总等级/方向。关注点不是排除其他重大新闻的硬筛选条件，分析结构需区分关注相关性和目标整体重要性，并保存证据与缺失信息。
- 逻辑任务与API请求拆开：首版每文章/关注组独立请求便于验证、缓存及失败重试；后续可把同文少量公开关注组合并为一次请求，按组ID返回与独立验证，私有上下文隔离。10人×10篇且需求相同可约10次，3个关注组且每文均相关约30次，均不含重试；合并请求减少HTTP次数不等于token成本同比减少。“基础分析一次再个人补分析”可能增加调用和误差传播，作为实测后可选优化。
- 缓存按内容hash、目标、分析需求、模型/提示词/结构版本及隔离域识别，独立订阅版本用于并发一致性，不机械导致全局缓存失效。采集、分析、成员评估及成员+渠道+文章事件投递分层；原子生成通知或可恢复分发任务，发送前复核订阅资格，新订阅默认从生效时间开始，普通配置变更不重发旧闻。
- 外部只查阅公开工程文档以核对任务拆分/受约束输出的通用设计；不据此声称当前DeepSeek接口已具备其他供应商的特定能力。未新增测试或改业务代码；沿用上一轮同代码完整离线基线277 passed、1 skipped（112.76s），本轮未重复运行。未修改线上配置、订阅、收件人或监控开关，未调用新闻、模型或投递接口。

## 独立订阅实现与TrendRadar借鉴计划落地（2026-10-22）

- 操作者明确授权将前两轮分析及TrendRadar可取之处纳入计划，并按计划实现独立订阅；要求子agent优先6.1。本阶段三个实现子任务及最终复核均使用gpt-6.1-sol，主线程负责计划、CLI/worker路由、集成修复与完整验收。保留原工作区已有文档修改。
- 已更新PLAN/FUTURE_ROADMAP，新增INDEPENDENT_SUBSCRIPTIONS实施与使用说明，同步README/ARCHITECTURE/WECOM_SETUP。借鉴统一来源身份、共享文章池、兴趣分类缓存和投递适配；采集/分析/推送时段解耦、其他渠道、舆情日报、正式来源接入及受控并发明确留在后续阶段。没有把TrendRadar本身的多账号发送当作已实现成员订阅。
- schema3新增成员、完整个人配置、审计与确认，以及共享文章/分析、成员评估/基线表。个人配置保留stable ID、别名、隐藏topics、暂停状态、等级/方向、effective_at及版本，在隔离内存SQLite中复用已有ConfigStore领域规则，短事务CAS持久化，不建立每成员文件或调度器。新成员空订阅；显式指定唯一旧配置拥有者才迁移完整原配置/审计/基线，保留旧全局模式。
- 成员准入、撤权、恢复、私有分析范围由可信本地CLI管理；微信管理员和普通成员均只读写本人订阅。明确命令、上下文、确认、自然语言任务和回执绑定成员，模型调用前后校验资格代次与配置版本；确认不能串用。稳定成员ID+上游消息ID去重，撤权再恢复也不重复执行旧消息；恢复时仅刷新既有启用目标的生效时间，不自动恢复暂停条目或补发停用期间旧闻。
- 新增MonitorRouter，每轮读取持久运行模式；旧monitor在租约认领事务内再次检查模式，迁移时拒绝未完成旧队列及活跃监控租约，避免旧广播与新成员模式重叠。监控schema已存在时不再通过executescript隐式提交调用者事务。现有部署的schema/DDL指纹恢复保护继续保留，schema3升级不能直接切回schema2旧镜像。
- 成员检索词按目标取并集共享抓取，文章按来源命名空间、上游身份和内容版本持久化。AI以文章内容/来源、单目标、规范化关注点、组织/私有域、模型/端点/可用revision及提示词/结构版本分组缓存；不同公司不共用一个总利好利空，同需求成员复用。通知阈值由本地判断；每轮最多10次真实新闻模型请求，失败计入、成员模式内部单次尝试，持久轮转防超过10名成员时后排饥饿。文章/缓存/评估15天清理，outbox保留投递幂等证据。
- 成员评估与通知入队同事务；一人同文多目标合并一条定向消息，各目标分别展示分析。分析或发送失败不会吞掉其他成员通知；分段检查点保留。每段发送前复核运行组织、数据库组织、消息组织、成员代次和当前订阅/关注点/阈值，旧无作用域队列不得恢复广播。修复更换企业配置后旧消息发给另一组织同名UserID的边界。
- 迁移ID-only seen首次观察时绑定当前文章版本，不重发原内容，后续实质修订可重新分析。新增/恢复订阅按生效时间处理；显式历史补查必须指定成员和唯一目标，并保留真实订阅effective_at作为投递资格，避免临时回溯窗口使已授权补查被误取消。模拟/预览使用临时库，不触碰正式运行数据。
- 实际执行相关离线命令：`python -m pytest tests/test_subscriptions.py tests/test_config_commands.py -q`最终61通过；成员回调/API/旧端到端46通过；CLI/原监控相关47通过；新增成员端到端验证三成员共享一次AI、发送前收紧阈值取消、仅失败成员重试。最终组织隔离与稳定消息去重联测82通过，补查/CLI/成员端到端相关35通过。均使用`.venv/Scripts/python.exe`（Python3.12.12），autouse网络阻断生效，无真实模型或投递。
- 完整离线回归过程：较早实现345 passed/1 skipped；严格预算与修订后360 passed/1 skipped（117.16s）。补查后全套出现1项新端到端fixture失败，原因为模拟投递时刻早于扫描实际入队时刻；将fixture时间推进至入队后再验证重试，定向6项通过。**最终冻结全部代码后实际执行 `.venv/Scripts/python.exe -m pytest -q`：367 passed, 1 skipped in 120.62s**；唯一跳过仍为Windows环境的真实Linux软链接用例，非新增失败。随后`.venv/Scripts/python.exe -m compileall -q stock_watch`和`git diff --check`通过（仅既有PROGRESS行尾转换提示）。实际执行`python -m stock_watch --help`、`members --help`与`demo`成功；demo仅使用临时库/模拟抓取、模型及收件人。
- 未验证/未执行：未连接生产服务器、未调用真实新闻/DeepSeek/企业微信，未新增真实成员/来源/收件人，未修改线上MONITOR_ENABLED、原三只股票或关注配置，未导入旧系统seen、提交/推送或部署；本轮镜像构建、Linux CI及生产资源/管理回执时延尚未实测。生产仍是此前已授权版本，本轮不把本地schema3及离线测试称为生产迁移/新成员真实收件；上线前须明确旧配置唯一拥有者，按既有备份与队列保护执行迁移和实际账号验收。

## 独立订阅生产发布与原拥有者迁移（2026-10-22，已完成）

- 操作者明确要求部署生产，指定原配置拥有者为当前唯一用户MaTianye。生产实际UserID与输入只存在大小写差异；已按casefold核实唯一身份，并沿用已部署的精确UserID拼写，不改变既有企业微信收件范围。原拥有者注册为admin，微信配置操作仍限定本人。
- 只读生产预检：app/worker均f104a7b…且healthy、UID10001/只读根文件系统，原授权MONITOR_ENABLED=true；schema2/config_version1、3只股票、themes0、seen68、基线3、outbox仅sent1、待投递/意图任务0，integrity_check=ok。配置指纹仍为`d492eb01aaa3f17359f037f590aa926242b51792a8b01e192b4cf945aa97828b`。环境仅做一致性指纹核对，未打印凭证或敏感消息。
- 发布前发现兼容问题：成员撤权产生cancelled终态通知，旧发布脚本将其误认为待发送。已最小修正queue_check并新增真实shell替身回归；完整离线`.venv/Scripts/python.exe -m pytest -q`为**368 passed, 1 skipped in126.72s**（既有Windows/Linux软链接差异跳过）。经可信管理SSH及deploy.lock备份原固定脚本，原子安装修正版，sha256为`39d5917b247e59bc05eb04f93222f74901ca6f6ee46485fa4155f02af7c2af0f`；未扩大受限GitHub入口权限或允许队列豁免。
- 已实际执行`git fetch origin`确认发布前main与远端一致，提交并推送业务版本`0c988dae7cbf1cd1e6ddedae44a0ad6e4dd79d1b`。正常[GitHub工作流39772647559](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39772647559)的test/image/deploy均success；Linux完整离线**369 passed in48.36s**，镜像烟测SQLite3.46.1。当前运行镜像为`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:dd27d25c2846b8bb8223be54d271a7ee7df906fdbc8ef04ea523b6225b9df067`，app/worker、发布记录与current-image均对应同一业务SHA。
- 已实际执行`.venv/Scripts/python.exe tmp/deploy-subscriptions.py status`，核对标准发布完成schema2→3升级、旧全局模式、健康服务与空队列；再执行`migrate 0c988dae7cbf1cd1e6ddedae44a0ad6e4dd79d1b`。在原deploy.lock下停worker/app、复查空队列及配置指纹，另做SQLite online backup；使用同一不可变镜像、禁网/只读根文件系统/UID10001容器，在同一事务中准入唯一原拥有者并迁移配置、审计、seen和基线，再直接重启同一schema3镜像。没有绕过标准发布的旧服务健康要求，也未回退schema2旧应用或用备份覆盖正式库。
- 拥有者实际UserID为`MaTianYe`，与操作者指定MaTianye仅大小写不同且与原唯一收件人/管理员精确一致。现在member_count=active_members=1、role=admin、independent_subscriptions=true，个人配置与原配置逐表匹配、config_version1、股票3/themes0、继承seen68/基线3；全局原配置与审计指纹仍为`d492eb01aaa3f17359f037f590aa926242b51792a8b01e192b4cf945aa97828b`，环境文件指纹未变，MONITOR_ENABLED仍true。未复制配置给其他用户、增加收件人或变更凭证/应用可见范围。
- 已实际执行`verify 0c988dae7cbf1cd1e6ddedae44a0ad6e4dd79d1b`：app/worker均healthy、UID10001:10001/只读根，worker心跳SHA与新版本一致且新鲜；正式库integrity_check=ok，pending_outbox/pending_tasks均0，outbox仍只有原sent1。公网`https://stock.janettepa.uk/health`及`/ready`均HTTP200、code0、新SHA匹配。备份`pre-image-20261022T114624575303Z.db`（schema2）与`pre-subscriptions-20261022T114959417769Z.db`（schema3）均完整性ok、原配置指纹及seen68一致，位于持久数据目录backups内。
- 切换完成于北京时间19:50，属于原调度窗口之外，未手动补跑历史监控、调用真实新闻/DeepSeek或额外发送测试消息。新模式自然扫描/重大新闻真实命中投递、新增成员可见范围/收件、实际资源峰值和管理回执时延仍待实际运行验收；本轮健康及迁移检查不能代替这些结果。既有调度仍由唯一worker负责，首次部署默认监控关闭的约定不变。
- 发布后仅同步README/PLAN/FUTURE_ROADMAP/INDEPENDENT_SUBSCRIPTIONS/WECOM_SETUP/GITHUB_DEPLOY及本记录，执行`git diff --check`；以`[skip ci]`文档提交避免重复构建和重启已验收的同一业务版本。生产运行SHA仍为0c988da…，后续普通代码推送继续走既有完整发布链路。操作辅助文件及私有基线证据保留在忽略的tmp内，不进入提交。

## 个人微信接收与只读双向操作验收（2026-10-22，已完成）

- 操作者要求实现个人微信接收。只读检查当前投递/回调代码，确认现有企业应用text/touser和成员作用域即可复用微信插件，不需要新增业务渠道、修改凭证、开端口、部署代码或重启服务；不安装ClawBot或第三方转发平台，不向个人号好友/群开放任意群发。
- 先明确给出企业微信后台“我的企业→微信插件”、本人扫码关注、组织/应用应出现的操作路径。操作者确认“已关注并能看到应用，可发1条测试消息”；仅将该回复视为向当前唯一成员发送1条明确验收测试的授权，不扩大到其他成员/广播。
- 实际执行 `.venv\Scripts\python.exe tmp/deploy-subscriptions.py status`：生产仍0c988da…、app/worker均healthy、监控true、schema3、独立订阅开启且唯一有效成员与原拥有者一致，待发送/意图任务0、数据库完整性ok。个人配置已由此前用户操作变为版本2，本轮不覆盖回迁移时的版本1或旧全局配置。
- 实际执行 `tmp/wechat-plugin-acceptance.py preflight`：只读核验当前组织/唯一有效成员/现有收件人，企业微信token鉴权和应用信息接口成功，应用身份匹配且可见范围显式包含该成员；输出仅布尔、数量和配置指纹，不输出token、成员标识或完整消息。
- 随后执行 `tmp/wechat-plugin-acceptance.py send wechat-plugin-20261022T125620Z`：北京时间20:56:31，复用WeComClient.send_chunk，send_requests1、API接受1条；唯一收件人与既有已准入成员一致。持久账本 `/srv/stock-watch/shared/data/acceptance/wechat-plugin-20261022T125620Z.json` 记录启动/调用/接口结果，同一run_id再次执行会拒绝；网络结果不明不自动补发，也没有为两个客户端分别发送。
- 操作者明确确认“个人微信已收到，查看监控也能回复”，据此标记当前成员的个人微信文字收件与只读双向操作验收完成。服务器API无法识别最终展示客户端，不把code0或服务端字段当作手机确认；真实客户端结论来自本人反馈。
- 实际执行 `tmp/wechat-plugin-acceptance.py status 2026-10-22T12:56:20+00:00`：同一窗口新增inbox2，完成且已发送的定向回执配对2，接收身份、touser、成员ID及组织一致；未读取或打印完整正文，不独立断言这两条消息均来自某个客户端。本次人工测试投递只有1条，用户主动消息的正常回执另外处理，不将两者混淆。
- 验收前后个人配置版本2、配置指纹一致、integrity_check=ok，MONITOR_ENABLED始终true、代码/镜像版本不变；未修改名单、关注点、成员、应用可见范围或后台凭证。验收工具未调用新闻/模型接口、未强制运行监控，既有后台服务继续按原授权工作。
- 完整离线 `.venv\Scripts\python.exe -m pytest -q`：**368 passed, 1 skipped in 123.04s**；唯一跳过为既有Windows真实Linux软链接用例。个人微信接通属于账号绑定与既有协议路径验收，不因没有业务代码diff就虚构新适配器或部署。
- 新增PERSONAL_WECHAT使用/后续成员接入/故障排查说明，同步README、PLAN、FUTURE_ROADMAP和WECOM_SETUP。当前成员可直接使用个人微信现有应用入口；其他成员、媒体类型及自然新新闻命中投递仍按实际条件分别验收。

## 独立订阅自然扫描与单次模型校验异常排查（2026-10-23）

- 操作者提供09:00和09:05的worker日志；本轮只读核对源码及正式库聚合数据，没有手动抓取新闻、重跑模型、发送消息、改阈值/订阅/成员或重启部署。原唯一worker继续按既有授权运行。Docker日志的01:00/01:05为UTC，与北京时间09:00/09:05一致。
- 实际执行`.venv/Scripts/python.exe tmp/diagnose-analysis.py`：通过既有严格SSH管理别名，在worker内使用SQLite URI `mode=ro`、`query_only=ON`和短读事务读取计数。输出仅版本、轮次、等级/方向分组、数量和心跳，不读取或打印失败原响应、文章/模型正文、个人关注文本、UserID或凭证。
- 北京时间09:08快照：生产仍0c988da…、MONITOR_ENABLED=true、独立订阅开启、唯一有效成员；当前个人config_version2、3只股票及1个主题，推送等级为重大/重要，三只股票均双向/important。worker心跳SHA匹配且新鲜。监控日志中的config_version1来自兼容全局settings，不表示个人配置回退；成员一致性检查实际使用各自个人版本。
- 09:00轮成功，10次新闻模型请求；09:05轮partial，10次请求中1次AnalysisValidationError。两轮共持久缓存19个合规结果：普通/不确定12个、普通/利空7个，should_notify均true；member_evaluations为evaluated19/baseline11，新闻outbox0，既有回执等outbox均sent。故queued0符合当前仅重大/重要的通知门槛，不是微信投递失败；没有据此评价模型重要性判定本身是否正确。
- analyzed计数是实际发起的分析请求，失败也占每轮10次上限；fetched是各查询返回条数之和，可能包含重复，eligible是本轮待评估候选数量，不表示全部已分析。baseline_seen11与迁移继承去重绑定当前内容版本有关，不能推断重新建立了所有目标的首轮基线。失败项目不写有效分析缓存/已完成评估，下个自然轮次仍有资格重试，但须满足24小时窗口、预算和当前订阅；不承诺无限重试或必然推送。
- 当前错误日志仅保留异常类型，失败原响应没有持久化，无法追溯到底是JSON结构、字段类型/枚举、长度还是目标键校验失败；不凭经验宣称某个原因已被证实。后续可补受控校验原因码与匿名任务身份来改善排障，不应记录完整敏感输入/输出或放宽校验来消除报错。本轮未修改业务代码、推送或部署。
- 实际完整离线`.venv/Scripts/python.exe -m pytest -q`：**368 passed, 1 skipped in122.56s**；跳过仍为Windows真实Linux软链接用例。`git diff --check`通过。只追加本节排查记录，辅助工具在忽略的tmp内；没有把只读诊断当作已修复模型输出格式或自然预警已真实投递。

## 与旧服务对比的降噪、重复与成本整改计划（2026-10-23，待实施）

- 操作者反馈新服务token、通知频率明显增多，具体包括阿里巴巴港股卖出重复、日内推送昨晚新闻，以及过多行情/买卖事实，要求分析原因并给计划。本轮限于对比、生产只读取证与计划文档，不改业务代码、个人配置/阈值/成员、监控开关或线上队列，不重启、部署、补跑、试发或额外调用新闻/模型。原唯一worker继续按既有授权运行。
- 并行源码复核均使用gpt-6.1-sol：旧新成本/聚合差异、版本/事件去重/时效缺口、降噪计划及边界。实际只读检查legacy/tencent-scf/index.py、news/config/analyzer/subscription_monitor/delivery/scheduler和相关测试；未把legacy接入运行路径或修改迁移证据。
- 实际执行`.venv/Scripts/python.exe tmp/news-noise-audit.py`，通过既有严格SSH在worker内用SQLite mode=ro/query_only/短读事务汇总，服务器内解析已有Docker轮次日志，只输出受控时间/数量/匿名指纹/字段相等性。09:46冻结证据保存在忽略的`tmp/news-noise-audit-0946.json`：1成员、3股+1主题、16词查询；09:00～09:45共10轮100次真实分析请求，成功97（普通91/重要6）、校验失败3。未读取/输出凭证、关注文本、完整新闻/分析或推送正文。
- 同一快照新闻outbox共6条sent、均attempts1/accepted_chunks1；5条来自前一天，全部入队年龄>9小时、最大14.83小时，入队至发送仅5～19秒。发现两组各2条同URL/上游ID/规范标题重复；阿里一组标题空格及摘要不同，另一组同目标摘要仅空白变化。09:47追加核对：阿里组两个不同股票目标，修正过程中未核实的“股票/主题”猜测。去重缺陷是检索呈现差异进入版本哈希导致，不是同一outbox网络重试；不将完整正文未经核实的“相似事件”混作已证实重复。
- 池中178个文章版本对应140个上游身份，32个身份有多个版本；摘要中位122字符、最大154、无超过350者。故不把理论4000字符输入上限当作当批成本增加的实际原因。两版均未记录模型usage，旧实际SCF触发频率无保留证据，本轮不能量化真实token/账单倍数。
- 确认差异：旧公司名3次检索、新当前16词；旧每轮最多10篇一次AI、新逐版本/目标分析；旧整轮合并消息、新逐文章版本通知；新原始摘要/格式/元数据微改触发新版本；两版原本都是24h/+1h及最旧优先，扩大候选池与持久积压使隔夜回顾持续处理。两版均缺少基本面硬闸门，不能称旧版原本有语义事件去重/严格经营过滤，也不将单成员实耗解释为多人线性放大。
- 新增`docs/ALERT_QUALITY_PLAN.md`并放入PLAN当前优先级：规范身份和格式去重/基本面预筛/失败冷却及usage→2小时实时、09:00～09:15最多一次隔夜经营摘要、重要级每30分钟合并与发送到期→30天事件账本和最多5项小批量。重大新事实、实质更正、经营风险有独立路径；不同股票/关注点仍独立判断，不能为了零请求错用他人/其他目标结果。规则变更不能清库重发历史，先离线回放再发布；目标≥50%降低模型任务/token需实际验证，并非已达收益。
- 查阅DeepSeek官方Chat Completions用量字段和上下文缓存说明，计划保存输入/输出及cache-hit/miss等计数；API缺usage时标未知，不能用请求数/字符数代替token，失败已产生用量也计入。未查阅或调用账号账单/密钥API，没有承诺供应商缓存固定命中或固定节费。
- 实际完整离线`.venv/Scripts/python.exe -m pytest -q`：**368 passed, 1 skipped in129.96s**；唯一跳过仍是Windows真实Linux软链接用例。`git diff --check`通过。保留上一轮未提交的PROGRESS追加内容；本轮只有计划/记录变更，未提交、推送或部署，生产仍为0c988da…。旧平台真实历史账单、改后模型质量/费用、事件去重效果和新推送策略均未验收。

### 2026-10-23 新闻质量与成本整改实施

- 操作者在审阅计划后要求“按计划修改”，并在审批服务额度恢复后要求继续。使用gpt-6.1-sol子agent完成质量规则、批量分析、通知、迁移与文档的分工及交叉审查。
- schema4新增规范来源身份/原始观察/可信修订、保守确切事实事件账本、成员候选与摘要窗口、持久尝试和模型usage。标题高亮、空白、检索摘要和追踪参数不再制造修订；明确事实更正保留独立版本，摘要省略或历史摘录不能回退可信修订。旧评估、投递与原始记录通过映射保留，不清库重发；显式init-db可在非扫描时段幂等补建历史证据。
- 高置信纯资金流、涨跌成交回顾、两融、技术指标与普通评级模板先于AI拦截；经营/行业供需、业绩订单、事故监管等事实保留。普通实时仅可信披露后2小时；来源未知/冲突/未来时间隔离；隔夜经营事实09:00收集，09:10至09:15前最多一次3事件晨报。疑似重大新披露风险在证据约束下保留24小时例外。
- 普通重要事件每成员每30分钟最多1条摘要、每条最多3事件；到期和成员/订阅校验覆盖每段发送，重试不续期。尚未接受的同一事件允许补齐新命中目标的独立影响，已经接受后仅保存分析证据，不再提醒；已成功目标不被同篇其他失败目标阻塞。
- 成员扫描每轮最多10个新逻辑任务，DeepSeek按同组织/公开或私有成员域/重大预算资格分批，每批最多5项；逐项校验/缓存/恢复。失败退避5、15、60分钟，提供方熔断，预算不足不写成已完成。新闻预算默认每小时60000、北京时间自然日300000 token，普通最多使用80%，其余留给疑似重大。真实usage与未知实耗估算分列，配置管理intent另计；真实成员DeepSeek dry-run只预览缓存。
- 东方财富平时主词检索，:00/:15/:30/:45完整覆盖别名和主题词；主词空结果或失败回退全部查询，不修改成员配置。发布脚本新增未发送候选队列检查，仍保留原outbox/管理任务/备份/schema恢复限制。
- 150条合成回放：40条经营/重大/更正全部进入独立分析，40条纯行情、40条过期回顾在AI前拦截，30条格式/摘要变体未引起重复分析；这是规则回归，不是实际模型召回率或实测token节省。实际`.venv/Scripts/python.exe -m pytest -q tests/test_query_policy.py tests/test_image_deploy.py`为61 passed/1 skipped；CLI/成员CLI/批量用量33 passed；迁移/CLI13 passed；完整回归与发布结果在下节追加。
- 实际`.venv/Scripts/python.exe -m compileall -q stock_watch`、`git diff --check`及`.venv/Scripts/python.exe -m stock_watch monitor --dry-run --fake`通过，演练无真实模型或投递。生产只读核对：仍为0c988da…、schema3，唯一成员MaTianYe为admin/generation1，个人v2、3股1主题，环境和全局/个人配置指纹不变，app/worker健康且监控保持既有true授权。
- 在现有可信管理SSH上校验旧脚本哈希后，实际执行任务内`tmp/deploy-subscriptions.py install-tools`原子更新固定deploy-image.sh：39d5917b…→928f1fc1…；原脚本备份为deploy-image.pre-subscriptions-20261023T024659583778Z.sh。未修改受限发布入口、服务器权限或私密环境。自动审批服务曾因账号额度无法完成最后一次本地读取审查，该操作未执行；用户继续后已恢复，无安全绕过。
- 当前已过工作日15:05扫描截止；发布验收不强制补跑、不额外请求新闻/DeepSeek/企业微信。真实成本变化、模型召回率及手机收件质量需下个正常扫描时段观察，≥50%节费仍是目标，旧服务缺usage不能反推实际费用倍数。
- 最后交叉审查修复：历史已发/已评估只绑定它本身的事实修订，不能误标后来的更正已发；新修订时间未知/冲突不得借用旧稿可信日期，也不覆盖当前可信代表。补齐目标升级为重大时，未接受摘要可安全抽出立即提醒；整批输入超限或预算不容纳时自适应拆小，单项超限可查且不拖住其他任务。
- 增补用例定稿期间一次完整运行读到超出200字名称限制的中间fixture，结果1 failed/532 passed/1 skipped；修为合法配置后专用流水线28 passed。最终冻结全部业务代码和测试后，实际完整`.venv/Scripts/python.exe -m pytest -q`：**538 passed, 1 skipped in148.08s**。唯一跳过仍为Windows真实Linux软链接测试，交由Linux CI执行；`git diff --cached --check`、`compileall`通过。发布前与origin/main比较0/0、生产无待发送outbox或管理任务，配置与环境指纹均保持原值。
- 改动提交并推送为`72b72152ff6a777b68e171aa7559e2d2635c27e0`，触发现有发布[run39917582769](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/39917582769)。实际使用任务内`github-ops.py jobs/test-evidence`只读取状态与脱敏汇总；Linux CI完整**539 passed in65.18s**，脚本语法检查通过。此时正在构建双架构镜像，生产验收待下节记录；没有为了验收新增真实新闻/模型/投递请求。

### 2026-10-23 15:30 新闻质量整改生产验收

- 发布run39917582769的test/image/deploy均success，业务SHA为`72b72152ff6a777b68e171aa7559e2d2635c27e0`；生产app/worker实际使用同一不可变镜像`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:2bba91a7ae66b9450b6f514aefae9a1b378e0e2144c2677acb24059a8cd92b31`。镜像真实离线自检通过，容器SQLite3.46.1，仍沿用DELETE journal；没有启用WAL。
- 实际执行任务内`.venv/Scripts/python.exe tmp/deploy-quality.py verify 72b72152ff6a777b68e171aa7559e2d2635c27e0`：app/worker均healthy、UID10001:10001、只读根文件系统，worker新SHA心跳在07:30:27Z；公网`/health`、`/ready`均code0及同一新SHA。MONITOR_ENABLED=true沿用原授权。
- 数据库schema3→4、integrity_check=ok；显式init-db历史迁移marker已完成，236个旧key映射到179个规范报道，保留246条来源观察，8组已发送成员事实证据。8条迁移候选为queued且指向原已sent outbox，只作为去重证据；pending候选/outbox/管理任务均0。升级前后outbox均sent18，没有新增投递或重放。当前模型usage0，未人为补跑已结束时槽或发测试消息。
- 唯一成员MaTianYe仍为admin/generation1，个人配置v2、3只股票/1个主题，完整全局配置及成员表/配置JSON指纹和环境文件哈希与发布前完全相同。没有恢复旧v1配置、扩收件人或重置订阅生效时间。
- 发布自动生成`shared/data/backups/pre-image-20261023T072858443757Z.db`：schema3、integrity_check=ok，全局及成员配置指纹均与发布前匹配。升级schema4后禁止直接运行schema3旧应用；保留备份，不自动恢复覆盖共享库。
- 验收边界：已验证离线决策、批量请求结构/usage、迁移/幂等、通知时效/资格/半段恢复与部署健康；未在本轮新增真实DeepSeek/新闻/投递验收调用。真实模型召回、每100候选token及重复率/手机提醒体验仍需下个正常扫描时段观察，不能将Fake回放或0调用空窗当作实测节费。候选历史按成员全量读取的规模优化留待后续数据增长时处理。
- 15:34重复只读核对：新SHA心跳07:34:27Z，生产PRAGMA journal_mode=delete，app/worker最近10分钟ERROR/CRITICAL/Traceback计数均0；公网健康与配置/环境指纹再次通过，未发送/调用模型。只补文档的后续提交带`[skip ci]`，不重新部署已验收业务镜像。

## 2026-10-30 兆易创新消息偏向只读诊断

- 操作者要求先确定最近四五天兆易创新下跌与利好推送并存的原因，随后明确“先不要修改代码”。本轮提前写入的analyzer/delivery本地改动已全部撤回，`git status --short`确认业务代码和测试文件均无变更；未提交、推送、部署或修改线上配置。仅保存诊断与本节记录。
- 实际执行`Get-Content`/`rg`审阅news/analyzer/quality/subscription_scan/subscription_monitor/delivery及既有只读工具；通过`.venv/Scripts/python.exe tmp/audit-gigadevice-bias.py`使用既有严格管理SSH，对生产SQLite以mode=ro、query_only读取并汇总，不抓取新闻、不调用模型、不投递消息。生产仍为72b72152/schema4/prompt3，监控保持已有true状态，没有改开关、成员、关注点或生效时间。
- 脱敏快照`tmp/audit-gigadevice-bias.json`初查北京时间10:16，补核10:18:47，核心计数一致；窗口10月26日至30日上午。兆易配置为both、重大/重要，非只收利好。入库188篇相关文章，检索摘要24～150字、中位115字；当前配置键能关联110个分析任务：利好30、利空2、不确定78。已发送15个报道事件为14利好/1利空，摘要内事件数不等于手机提醒次数；采集、分析与通知使用不同时间和粒度，不能据此计算模型准确率或来源全网覆盖率。
- 已证实重复强化：10月28日回购类送达5个报道事件；10月30日已送达8个重大利好财报报道事件，反复引用同轮前三季同比增长事实，并非8次独立经营改善。现有保守事件身份仍受不同标题/URL影响；只读证据不能证明所有相关报道完全没有新增细节。
- 已证实遗漏市场风险视角：10月26日AI算力可持续性担忧/板块抛售报道被模型标普通、利空、非基本面、不推送。10月30日09:30的Q3归母净利润环比下滑/公允价值变动转负报道则被正确标重要/利空并送达。正面财报片段主要单独解释同比、营收/利润，未与负面片段合并；尚无证据证明模型将同段明确利空硬判为利好。
- 5个实际前置行情过滤样本正负皆有，均为纯交易回顾，未证实本窗口误杀经营利空；离线合成内存探针另复现“出口限制/财务造假/被立案”等词表缺口，属潜在风险，不冒充本次线上根因。72条时间冲突审计仅对应1篇反复扫描，不是72篇被隔离。
- 外部公开核验：英为财情历史行情与每经10月30日静态报道显示近期为震荡回撤，三季报10月29日盘后披露，不能将它解释为此前四五天下跌的已知原因。逐页核对Q1、半年报、Q3原PDF，确认同比/环比、归母/扣非及投资损益口径不可混用；中国基金报一条快讯的累计归母金额与原报表存在十倍差异，说明需原文核验，不据此推断媒体蓄意报喜。来源：https://cn.investing.com/equities/gigadevice-semiconductor-beijing-historical-data ，https://www.nbd.com.cn/articles/2026-10-30/4630067.html ，https://pdf.dfcfw.com/pdf/H2_AN202610291831176278_1.pdf ，https://www.chnfund.com/article/54bd9326-cc46-181f-c39e-3a24991785bd 。
- 结论与待验证：目前能证实单检索渠道/短摘要、同事件正反片段分开判断、重复利好强化及市场风险信息不推送。不能证实来源故意报喜不报忧，也不能确定这轮回撤由估值、预期差或资金兑现中的哪项造成；未采集的全网负面覆盖、全文对照召回率、发布前一致预期仍未验证。建议优先评估事件合并与原公告核验、正反证据共同摘要、经营影响与市场风险分开报告，保持不强制正负各半；本轮不实施。
- 实际完整离线回归`.venv/Scripts/python.exe -m pytest -q`：**538 passed, 1 skipped in137.45s**；跳过仍为Windows真实Linux软链接用例。`git diff --check`通过；仅有PROGRESS记录变更，没有业务代码/测试变更。离线回归不证明模型效果或新闻覆盖率。

### 同日继续：媒体取向与预期定价分析（仅研究）

- 操作者要求跳出单只股票，比较国内财经来源与WSJ等媒体，并分析利好提前定价的处理方式。本轮继续遵守不改代码要求，未修改业务、配置或线上状态；通过web读取论文原始摘要、官方媒体说明和数据定义，未接入新新闻/行情接口。
- Piotroski/Wong/Zhang（2017）对177万篇企业报道的研究，在同公司/月及同财报事件控制后发现官方与非官方报纸语调差异，支持部分媒体存在结构性乐观倾向；不能外推为所有国内媒体或2026年东方财富与WSJ的总体排名。未找到这两个来源按同事件/时间/体裁匹配的直接对比证据。原论文：https://chicagounbound.uchicago.edu/jle/vol60/iss1/6/ 。
- Pollach/Hansen（2021）对相同财报事件的公司新闻稿、研报与财经报道比较发现，公司稿/研报偏积极，财经记者在其样本中削弱公司积极语调；提示应区分原创采写、公司转述、研报与聚合，不能只按国别评价。原论文：https://journals.sagepub.com/doi/10.1177/0267323121999524 。WSJ官网明确新闻与评论分开，但自述规范不等于实证无偏：https://www.wsj.com/about-us 。
- 2021年财经信息整治原文同时涉及谣言、哄抬和恶意唱空等，作为监管环境的原始背景，不直接声称所有负面事实被禁止或量化当前平台的语调：https://www.cac.gov.cn/2021-08/27/c_1631652531513374.htm 。
- Hand等（2021/2022）支持同时考虑业绩与未来指引相对预期的差异：https://link.springer.com/article/10.1007/s11142-021-09597-6 。LSEG官方数据说明区分业绩预期差、公布前预测变动及公布后未来季度修订：https://lipperalpha.refinitiv.com/2022/11/product-insights-how-to-monitor-analyst-revisions-during-earnings-season/ 。
- 建议但未实施：按事件关联首次披露与原文、经营影响、公布前同口径预期、价格/估值背景及公布后相对表现；保存预期时间快照，缺数据标未知，分析师共识只作代理，不让模型臆造预期；已提前上涨或公布后下跌均不能单独证明充分定价或某条新闻的因果影响。媒体对比应按同事件去重后检查负面事实遗漏、证据链、时效和更正记录，不用利好标题占比或后续股价涨跌替代可靠性评估。
- 以上为概念框架和文献证据，未实测跨媒体语料、未实现新评分/去重/预期或估值模型。业务代码未变，沿用本轮上节完整离线回归结果，不重复执行同一套测试。

## 2026-10-30 新成员命令无回复：准入修复

- 操作者反馈新成员已加入企业及应用allowed user，但“帮助”“查看监控”无回复。代码复核与生产只读检查确认：独立订阅模式下，该成员缺少系统准入。应用可见范围不自动同步MemberRegistry；未准入成员会被HTTP入口拒绝，不生成inbox/回执。未取得该成员历史请求到达服务器的日志证据，因此不将此结论写成已观察到其实际请求返回403。
- 操作者提供精确UserID后，已通过现有可信运维通道为指定单个成员准入，默认subscriber，创建v1空订阅；操作前已备份并核对完整性。短事务内确认原成员记录、个人配置和全局配置保持原值；未重启、部署、更改监控开关或发送测试消息。成员身份参数及详细生产标识不写入本记录。
- 实际执行`.venv/Scripts/python.exe tmp/diagnose-member-access.py`；执行`tmp/admit-member.py`和`tmp/verify-member-access.py`时均传入操作者指定的单个UserID（此处省略身份参数）。后者以只读连接分别验证app与worker的现有授权判断，均通过。已请求成员重新发送命令；记录时尚无新收件/回执，客户端实际收到回复仍待验收。
- 在`docs/WECOM_SETUP.md`补充两层权限、准入和重发验收步骤；未改业务代码或测试，保留本轮开始时已有的研究记录。实际Python3.12.12；相关离线`.venv/Scripts/python.exe -m pytest tests/test_subscriptions.py tests/test_member_cli.py tests/test_member_callbacks.py`：**55 passed in3.21s**；完整离线`.venv/Scripts/python.exe -m pytest -q`：**538 passed, 1 skipped in140.34s**。跳过仍为Windows真实Linux软链接用例；测试通过自动fixture禁止外部网络。

### 同日继续：查询成功与帮助输入核对

- 操作者确认“查看监控”正常，但报告帮助收到模型结构错误。实际再次执行`.venv/Scripts/python.exe tmp/verify-member-access.py`（单个成员身份参数省略），只读核对入站字符特征与回执类型：查询命中view、处理完成且回执sent，仅发给本人；与帮助对应的失败输入存在字形误写，未命中固定帮助命令，随后走自然语言路径并返回结构错误。仅比对白名单词及状态，不在本记录保存原始成员消息。
- 进一步在app与worker的只读连接中，用现有CommandService分别执行固定“帮助”及`help`，均返回help状态且内容等于固定HELP_TEXT，个人版本保持原值；没有触发模型、外部投递或配置修改。已提示重新发送准确命令，真实帮助收件待成员确认。此轮未修改业务代码、测试或线上状态，沿用同一代码此前完整离线538 passed/1 skipped结果；不将拼写更正视为已修复自然语言模型输出质量。

## 2026-11-01 两位成员当前订阅查询

- 按操作者要求，实际执行`.venv/Scripts/python.exe tmp/read-member-subscriptions.py`，通过既有严格SSH，在生产容器内以SQLite mode=ro/query_only/短读事务读取成员注册及各自的MemberConfigStore快照，不读取消息历史或凭证。查询时两位成员分别为4股/1方向与1股/0方向；目标均启用，股票均为双向，推送等级均为重大/重要，无额外股票关注点。详细成员身份和订阅内容仅向操作者展示，不存入本记录。
- 本轮仅查询和更新记录，未修改业务代码、测试、线上订阅、监控开关或部署；未发起新闻/模型/投递请求。真实收件及新闻覆盖效果不在本次查询验收范围。

## 2026-11-02 “已定价”当前实现核查与设计建议（未实施）

- 操作者要求核对目前“已定价”逻辑并说明股票分析及代码实现方式。沿用此前先分析、不改业务代码的要求；只读审阅当前源码，不访问生产、凭证、新闻/模型/行情业务接口，不推送或部署。开始时已有PROGRESS和WECOM_SETUP改动均保留，后者本轮未修改。
- 实际执行`git status --short`、`rg -n`及`Get-Content`。当前analyzer提示v3/结构v2，输入仅标题/摘要/来源/披露日期/URL与目标关注点；AnalysisResult、白名单校验、推送规则没有定价状态、预期快照、行情或估值输入。event_type中的pricing为事件类别，不是股价已定价指标；seen、事件去重和2小时新鲜度也不表示市场已吸收信息。现有模型若写出“已定价”，没有独立数据计算或校验支持。
- 建议分开保存四类证据：事实已公开程度、相对公告前预期的差异、事件前后相对行情、当前估值隐含的经营要求。不将“没涨/先涨过”转换为priced_in布尔值或价格消化百分比；共识只是预期代理，来源过期/覆盖不足/口径不符均返回未知。
- 事件先按公司/市场、公告编号或报告期建立稳定身份，新增实质事实建立版本。每一事实版本的首次可信公开时间作为本次t0；转载沿用原时点。最终财报的新细节与此前预告属于同事件族但不机械共用预告前的旧预期基准。
- 所需快照字段包括as_of、available_at、ingested_at、source/evidence ID、财务期间、单位币种、归母/扣非或GAAP/调整口径、预测人数/分歧/日期，以及价格所属交易所、交易日历、基准和公司行为口径。公告前预期和事后修订分开，结果只使用截止时点已可得的证据；事后行情仅进入后续观察，不倒填原判断。
- 建议新增pricing_context（数据适配/时间快照）和pricing_assessment（Python纯函数计算/枚举与证据校验）模块；模型提取受约束事实和解释，不能自由决定已消化比例。事实分析缓存与动态市场评估缓存分离，后者纳入事件版本、市场/预期快照、as_of、规则版本及估值假设摘要；不能仅沿用目前15天新闻缓存。
- 复评需独立worker入口：目前已评估成员/文章/目标会被跳过，单改缓存键不自动重算。市场快照更新不制造新事件、不清理已发证据、不延长提醒期限，也不默认产生新推送；数据缺失不得阻断已有重大经营风险提醒。采集及远程请求继续在写事务外，由唯一worker调度，测试继续全离线。
- 量化上先计算同口径实际值减公告前共识，亏损或接近零时不硬算百分比，指标方向与指引分别解释。进阶才在明确假设网格下做反向估值/事件两端情景；若展示(P−V_base)/(V_full−V_base)，仅称条件模型情景位置，非客观已定价比例或成功概率，分母退化/超界不截断伪装为0至100%。
- 公开一手核验通过web读取：Hand等财报预期差研究 https://link.springer.com/article/10.1007/s11142-021-09597-6 ；FactSet历史时点共识方法 https://insight.factset.com/resources/at-a-glance-factset-estimates-point-in-time-consensus?hs_amp=true ；Damodaran反向隐含增长讲义 https://pages.stern.nyu.edu/~adamodar/pdfiles/eqnotes/dcfveg.pdf 。未取得或购买具体股票的历史共识/行情数据，未拟合定价模型或验证预测准确率。
- 实际完整离线`.venv/Scripts/python.exe -m pytest -q`：**538 passed, 1 skipped in140.06s**，跳过仍为Windows真实Linux软链接用例。未新增业务代码/测试；该结果仅验证现有基线，不表示上述定价设计已经实现或通过效果检验。

## 2026-11-02 今日成员投递条数只读查询

- 按操作者要求，实际执行`.venv/Scripts/python.exe tmp/count-today-deliveries.py`，通过既有严格SSH，在生产SQLite使用mode=ro/query_only/短读事务，仅查询投递元数据，不读取新闻正文、模型解释、回执正文或凭证。窗口为北京时间当日00:00至17:43查询时点，按sent状态及sent_at归日，新闻与指令回执分别统计；accepted_chunks为成功接受的消息段，不用摘要items数量或计划分段数替代。
- 两位成员的新闻通知分别为11次/4次，对应15条/4条企业微信接受的消息段；前者4次各分2段。指令回执分别0条/1条，消息段合计15条/5条。逐行累加与SQL分组结果一致，共16条成功投递记录、20个已接受消息段；未归属记录、收件作用域不一致及非sent的已接受分段均为0。详细成员身份不写入本记录；接口接受不等同于客户端已读，系统不保存逐段接受时间，不能据此精确重建跨日发送时刻。
- 本轮仅查询及更新记录，未修改业务代码、测试、订阅、监控开关或部署；未触发新闻/模型/消息投递请求。该结果为截至查询时点的部分日统计。

## 2026-11-02 基本面与新闻驱动的收益预测结构设计（未实施）

- 操作者提出以预测关注股票股价变动为目标，要求说明程序结构、需要改变的方面和困难。本轮仅研究与设计，继续遵守此前不改业务代码要求；保留既有PROGRESS/WECOM_SETUP改动，没有访问生产、修改运行配置或触发真实新闻/模型/投递。
- 实际只读执行`rg --files`、`Get-Content`、`rg -n`、`git status --short`，核对worker、分析任务、订阅、ARCHITECTURE、FUTURE_ROADMAP及15天保留/5分钟扫描/半小时普通通知边界。新增`docs/FUNDAMENTAL_PREDICTION_DESIGN.md`，明确当前是文章级经营分类，目标结构应是公司基本面/预期状态与事实事件版本、固定时点收益预测及结果验证。
- 设计分列经营影响、相对事前预期增量、指定窗口绝对及相对收益预测；内部研究预测不冒充市场共识。建议首版5交易日主窗口、1/20日辅助，先财报/指引，再扩其他事件；不是已验证最优参数。来源证据、基本面、内部预测、共识与行情均版本化，研究历史不随15天热缓存删除。
- 预测时间使用系统实际可用判断时点，通知时延另记；公告后、系统分析前已发生涨幅不算预测命中。已有5分钟扫描/别名15分钟补查/半小时普通摘要不直接承诺公告瞬间优势。独立worker持久任务做研究刷新、事件更新、复评及结果采集，不新增Web调度器/cron；保留成员隔离、预算、短事务、outbox/分段恢复及已发去重。
- 规划离线比较行情/行业基线、基本面、再加入新闻/预期差后的样本外增量，并进行实时影子验证。重大事件事前定义、同事件/重叠窗口不混入训练测试两边、保存弃权与全部预测；模型概率需经校准，LLM自报confidence不算预测概率。未建立新模型或验证方向/幅度准确率。
- 外部一手资料通过web读取：Hand等财报预期差研究、FactSet PIT官方说明、CFA Institute回测与模型验证资料、Glasserman/Lin关于LLM历史回测偏差的工作论文，链接在设计文档内。困难包括可靠历史时点数据、市场预期不可直接观察、行业模板维护、样本稀疏/过拟合、延迟和市场环境变化；未采购数据、扩大权限或纳入自动交易。
- `git diff --check`通过；仅文档变更，没有业务代码/测试变更。沿用本聊天同日相同业务代码完整离线回归**538 passed, 1 skipped in140.06s**，未因仅设计文档重复运行；该基线不代表预测设计已实现或具有金融效果。

## 2026-11-03 新增关注时的个股/方向研究底座（设计补充）

- 操作者询问商业模式、竞争优势之外还应建立哪些分析。继续仅分析设计，不改业务代码、订阅或运行状态。只读核对已有设计与git状态，并在`FUNDAMENTAL_PREDICTION_DESIGN.md`的公司状态部分补充新增关注研究要求；保留已有PROGRESS/WECOM_SETUP改动。
- 个股补充十部分：商业模式、行业/价值链/周期、竞争优势证据、盈利驱动、财务现金与负债质量、治理与资本配置、内部情景/外部预期、估值隐含要求、风险/反证/证伪条件、催化与跟踪计划。初始产出为版本化研究基线、关键假设表及事件到经营变量的监控映射，事实/推断/预测/未知须区分。
- 方向另补边界、终端需求与利润池、产业链受益/承压映射、技术替代与商业化阶段、供需/库存/资本开支/政策执行及代表对象；概念关联不等于利润暴露，研究代表名单不自动新增成员订阅。基本研究可用与收益预测可用分别标记，不因基础未齐删除订阅或用模型补造数据。
- 通过web读取CFA Institute《Company Analysis: Past and Present》《Industry and Competitive Analysis》公开说明与Damodaran增长价值驱动资料，支持业务/财务/竞争/投资与现金流综合研究；未对具体股票或方向完成研究，未抓取新的企业数据或调用业务接口。来源：https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/company-analysis-past-and-present ，https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/industry-and-competitive-analysis ，https://pages.stern.nyu.edu/~adamodar/New_Home_Page/littlebook/growthvaluedrivers.htm 。
- 本轮仅文档补充，无业务代码或测试变更；沿用此前相同业务代码完整离线538 passed/1 skipped基线，不将文档设计视为已实现或完成预测验收。

### 同日继续：新闻差异更新流程与重复提醒修复状态

- 操作者询问研究框架下的筛选/已有信息更新操作，并确认重复推送是否仍未解决。本轮仍不改业务代码，仅在`FUNDAMENTAL_PREDICTION_DESIGN.md`补充“事实差异→研究状态→通知资格”的独立决策流程和分类型更新策略；保留所有已有工作区文档改动，不提交、推送或部署。
- 实际执行`git status --short`、`git log -5 --format`、`rg -n`及`Get-Content`审阅quality、subscription_scan、notifications、delivery与已有诊断；HEAD仍e8734bf文档提交，关键业务代码最后变更72b7215（10月23日），本轮无业务修改。`event_identity`仍依赖主体/类型/报道披露日/完整规范标题；新候选默认article身份，跨标题同一业务事件未根治；现有目标分析合并和摘要限频不等于正反事实综合。
- 只读合成内存探针复现同回购/同财报换表述会产生不同事件；同标题摘要新增环比下降、但无明确更正证据时revision_key不变，存在漏重评风险。探针说明规则缺口，不冒充生产最近三日已发生的重复率或遗漏量。
- 经既有StrictHostKeyChecking管理SSH，以docker exec只读取得worker版本/schema和四模块标准化LF的SHA256；北京时间2026-11-03 10:18:15，生产BUILD_SHA仍72b72152ff6a777b68e171aa7559e2d2635c27e0/schema4，quality/notifications/subscription_scan/subscription_monitor均与本地当前文件一致，没有新修复悄然上线。未查询最近三日文章、写库或请求新闻/模型/消息投递。10月30日的回购5个报道事件、财报8个重大利好事件仍只作为当时证据，不称为今日统计。
- 状态结论：报道级、相同确切事件键/成员候选及成功分段检查点保护已存在；不同标题/跨日的同一业务事实重复提醒尚未完成修复；发送成功但结果不明或落盘前中断的网络窗口仍不保证绝对一次。不能把测试通过称为事件语义去重已经解决。
- 设计要求追加证据及事实版本、冻结旧预期、只更新受影响驱动/预测，冲突待核实不覆盖确定值；重复补来源不通知，实质新指标/更正/确认才按成员上次已通知状态评估增量。已接受分段后冻结原文，必要更正另发增量；不清seen、不改订阅生效、不用转载续期。
- 实际完整离线`.venv/Scripts/python.exe -m pytest -q`：**538 passed, 1 skipped in140.14s**（既有Windows真实Linux软链接用例跳过）。本轮仅文档变更；测试验证现有规则的回归基线，不证明上述尚未实现的改进有效。

## 2026-11-03 业务事件归并、事实差异和成员已通知记录修复

- 操作者明确要求按方案实施这三部分。本轮本地修改代码及离线回放，未访问生产、凭证或真实新闻/模型/消息接口，未部署、推送提交、更改成员订阅/监控开关或触发真实投递。普通沙箱启动失败，文件读取与离线测试使用获准的沙箱外命令通道；未扩大服务器权限。
- 新增`events.py`的有限显式业务锚归并、稳定证券身份、事实版本/来源链/更正与当前指针；接入quality和scan。报告期、公告/合同/订单/回购计划标识可跨标题/跨日复用；无可靠锚继续保守确切处理，主题不伪装成已证明公司事件。原始版本保留，未知/冲突改文不能污染可信canonical绑定。
- 事实比较分列期间、币种单位、归母/扣非/扣非归母口径、绝对值/同比/环比、指引与实际、数值/完整区间及实施状态。新增指标重新评估；截短摘录不抹更正；矛盾不覆盖确定值；传闻/观点/预测及否认语气不写为已实施。晚发现的旧更正只归档，不能回滚current；可信首次公开时间只可收紧，观点或转载不续期。原始fact JSON/版本差异保留，独立时间索引与状态指针可收敛。
- 新增`notification_acceptances`，仅真实接口返回接受后随outbox检查点/最终状态在同一短事务落账；候选、已评估及研究最新状态不再冒充已通知。组织/成员/事件/实质变化幂等，完整事实子集及多条保留候选的A+B组合转载防重；已接受任意分段后冻结原文，digest未全部接受不谎称未覆盖条目完整送达。更正按成员实际接受值展示before/after，首次提醒明确区分原披露值。
- 提示升级v4；仅对有证明身份的材料附加程序整理的事实/变化上下文，要求按增量重要性判断。旧重大指标不能让新增普通细节自动变成重大通知。上下文不改源文章归档，不作为外部可执行意图；保留独立目标/关注点/隐私/模型版本缓存与预算边界。
- 升级使用独立`business_report_revisions_v1`和`business_event_receipts_v1`组织标记。真实旧v4哈希、已有quality_history_v1、基线/已评估/过滤/过期决策会映射到同一旧正文的新键，不借最新代表把旧决策迁到新指标。历史sent/部分接受才导入接受证据；旧pending/sending仅在候选侧附事件元数据，原outbox JSON不动，发送前恢复严格同成员/原文修订的元数据防重，实际接受后才记账。既有真实检查点时间不因迁移覆盖；历史partial无精确时点时导入时间只能视为证据观察时间，不用于投递时延分析。
- 新增`tests/test_event_facts.py`、`test_notification_ledger.py`、`test_business_event_pipeline.py`、`test_event_upgrade.py`，并修正跨目标合成独立事件fixture（不能复制另一事件的event_links）。新增`docs/BUSINESS_EVENTS.md`并同步架构说明。开始时已有PROGRESS/WECOM_SETUP和研究设计文档变更均保留；过程中出现的research/research_cli、db/cli及其schema断言并行修改不由本轮覆盖或提交。

### 实际执行与结果

- `git status --short --branch`、`rg --files`、`rg -n`、`Get-Content`：核对方案和扫描/投递/迁移调用点；确认原先事件身份依赖标题、候选默认article身份，以及入队即写quality_member*的混淆。后者保留兼容评估证据，实际防重使用接受账本。
- `.venv/Scripts/python.exe -m pytest tests/test_business_event_pipeline.py tests/test_event_upgrade.py tests/test_quality_migration.py -q --tb=short`：**27 passed in4.22s**，含旧pending不冒充已通知、正文保持、接受后强事件防重。
- `.venv/Scripts/python.exe -m pytest tests/test_notification_ledger.py tests/test_business_event_pipeline.py tests/test_event_upgrade.py tests/test_event_facts.py tests/test_quality_migration.py -q --tb=short`：中间稳定版**106 passed in7.39s**；后续增加旧格式发送前检查及组合口径负例。
- `.venv/Scripts/python.exe -m pytest tests/test_event_facts.py tests/test_notification_ledger.py -q --tb=short`：**80 passed in3.17s**，包含最终扣非归母口径分离。
- 完整回归初轮定位并修复迁移历史source_published_at为None的两例；一次与协作文件更新重叠的回归产生7个旧fixture定义失败，文件稳定后专项均通过。随后的完整`.venv/Scripts/python.exe -m pytest -q --tb=short`：**665 passed, 1 skipped in148.54s**。
- 最终完整`.venv/Scripts/python.exe -m pytest -q --tb=short`：**666 passed, 1 skipped in149.68s**。跳过项为既有Windows真实Linux软链接用例，不伪称Linux生产迁移/效果验收通过。该完整结果覆盖当前共享工作区，包括保留的并行研究模块变更；本轮不将其归为自身实施范围。
- `.venv/Scripts/python.exe -m compileall -q stock_watch`、`git diff --check`：通过；PROGRESS既有CRLF仅有Git换行提示，无空白错误。

### 剩余验收边界

- 有限模板不等于已解决全部跨语言/无标识语义归并，不能用合成测试声称实际线上重复率归零。缺乏可靠业务锚时保守回退；完整基本面、市场预期与收益模型不是本轮实现内容。
- 本地旧v4数据库fixture升级、通知失败/部分接受/隔离/版本恢复均有离线回放；生产库副本、真实成员收件及上线后重复/遗漏效果未验收。本轮没有操作生产，不能把旧聊天中的部署证据当成本次修复已上线。
- 接口已接受但本地落盘前中断、网络结果不明的窗口仍不保证绝对一次；已接受不等于已读。没有清空seen、修改订阅生效时间或为转载续期。

## 2026-11-03 本地研究基线代码与当前关注公司初始归档

- 操作者明确要求“先进行本地修改：按照方案实现研究基线代码，并建立已关注股票的研究基线”。本轮落实阶段A的研究归档、关键假设与监控映射；不部署、提交或推送，不接入收益预测/新采集调度或真实模型投递。保留开始时已有PROGRESS/WECOM_SETUP及研究设计改动；工作区并行出现的业务事件/通知账本修复不回退、不冒充本研究模块实施内容。
- 只读审阅AGENTS、设计与既有代码后，以原有StrictHostKeyChecking管理SSH/SQLite mode=ro/query_only核对当前启用证券并集；仅输出证券代码/名称/核对时间，未复制成员身份/私有关注或消息。得到301308.SZ、600183.SH、600436.SH、603986.SH、688981.SH、9988.HK，写入被Git忽略的data/research/watchlist.json；未修改任何线上状态或请求线上新闻/DeepSeek/微信。
- 新增research.py、research_cli.py及合成测试。schema5追加研究公司/证券、准备任务、不可覆盖基线和复核请求；保存十部分研究、来源时间/位置/币种口径、精确数值、核心假设/反证和事件到指标的映射。公共研究不复制成员背景，支持双上市证券独立币种、无历史占位公司的受控归属、同文件幂等、历史截止与实际建立时间双重约束。迟到旧基线不覆盖当前或清除needs_update，重复导入不能抹复核请求，新闻热数据清理不删除研究历史。
- 事实/推断/假设/未知分开；程序核对四项核心有据事实、最新期财报与同期间指标、支持假设和映射。估值/共识缺失不阻断基本面起点，但expectation_comparison和validated_prediction始终false，拒绝导入未经验证的能力true。无来源事实、任意执行字段、未来资料、无时区日期、NaN/Infinity及浮点财务值均拒绝；整数/精确十进制文本保留期间/币种/单位/会计口径，不执行模型生成代码。
- gpt-6.1-sol研究agent核对公司/交易所/巨潮正式报告并建立六份输入JSON，原始来源定位、事实与条件解释分别留存。兆易2026Q3、江波龙/生益2026Q3及半年报、SMIC2026Q2 HKEX报告、阿里2026六月季度官方报告均有核对；片仔癀只核到2026Q3官方目录，SSE原PDF反复不可达且巨潮公告页timeout，补入正式2026H1原件的业务与多期财务，明确最新期未对齐，不用第三方转载冒充核验。root另外通过web打开江波龙三季报及片仔癀半年报交叉检查；巨潮兆易链接root单次timeout，保留研究agent成功核对和URL而不虚报root重取成功。
- 六份基线均含十部分、至少两条假设及三条监控映射。五家通过基础研究证据门槛；片仔癀partial/latest_financial_period_not_reconciled。当前市场价、历史共识、完整债期等缺项仍为unknown，不生成目标价/上涨概率/“已定价比例”。材料截止保留研究采集阶段时点，实际本地建立为2026-11-03T04:34:41Z；不得在早于created_at的历史查询中冒称已形成判断。
- 本地数据写入前，以SQLite online backup建立data/backups/pre-research-20261103T043249Z.db并核integrity=ok。当时本地库schema2，随后仅本地升级5。实际执行 `.venv/Scripts/python.exe -m stock_watch research prepare --watchlist data/research/watchlist.json`、`research import data/research/baselines`、`research export --output data/research/reports`；六个占位任务原子归属为正式公司，最终6个版本/6家公司，5 usable/1 partial；原16个业务表（app_meta仅排除schema_version元数据）内容指纹全部不变，旧配置/seen/outbox未变化。生产库没有升级。
- 可阅读索引data/research/reports/index.md及六份Markdown/JSON，输入data/research/baselines/和验收data/research/acceptance.json均在持久data目录且不进Git。导出使用安全文件名/Markdown和HTML转义；片仔癀索引明确“三季报待核，已核历史指标见报告”，避免把检查目标期当已核期间。README与RESEARCH_BASELINE.md记录CLI入口、合同/能力/保留边界，研究设计状态仅更新本地研究阶段。
- 实际研究专用 `.venv/Scripts/python.exe -m pytest -q tests/test_research.py tests/test_research_cli.py tests/test_research_migration.py`：**41 passed in0.45s**；覆盖schema4→5配置/投递保留、历史时点、旧回填、事务回滚、准备→正式归属、复核、输入/导出安全、公开订阅并集不复制私有背景、40天新闻清理后研究仍存。最终完整 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**676 passed, 1 skipped in148.29s**，包含共享工作区其他已存在改动，不将这些测试归为本研究模块独有成果；跳过仍为Windows真实Linux软链接用例。compileall和git diff --check通过。
- 实际再次逐份append相同文件核对ID和版本：仍为6版本，和只读证券清单完全一致；SQLite integrity=ok，本地MONITOR_ENABLED=false，收益预测false。后续待核事项：片仔癀Q3原件、各公司更多期财务和独立反证、行情/事前预期数据及后续研究更新接入。已有研究不会自动接入新新闻提示或触发推送，新增关注使用显式research prepare，尚未启用worker研究刷新。

## 2026-11-03 最新版本发布准备

- 操作者授权“将最新版本部署到环境”，发布范围包含当前已完成的业务事件/事实差异/实际接受账本及研究基线代码，研究数据单独进入持久目录。沿用现有组织、成员、订阅和监控授权，不启用新研究采集调度/预测模型，不做额外新闻/模型/试发请求。
- 本地git与origin/main起点均e8734bf；完整离线 `.venv/Scripts/python.exe -m pytest -q --tb=short` 再次 **676 passed, 1 skipped in165.06s**，compileall和diff --check通过。两名gpt-6.1-sol子agent只读审阅事件升级/通知及研究导入，未发现确认阻断；内存库实导6资料、5基础门槛通过/1部分覆盖、两预测能力false、重导仍6版本。
- 新任务内tmp/deploy-current.py替代只支持唯一成员/schema4的旧验收工具，输出只含计数/哈希/版本与状态。实际baseline只读核对：生产72b7215…/schema4，两位active成员、个人版本均3，app/worker健康，原环境哈希208531db…、固定部署脚本928f1fc1…，pending outbox/管理任务/候选均0，journal=delete，完整性ok。成员注册/配置/审计与全局配置分别保存匿名指纹供发布后核对，不在记录保存成员消息或凭证。
- 实际执行 `.venv/Scripts/python.exe tmp/deploy-current.py rehearse 72b72152ff6a777b68e171aa7559e2d2635c27e0`：服务器SQLite在线影子备份留在shared/data/release-checks，当前不可变旧镜像挂载新源码，在--network none/只读根/UID10001/降权能力下执行init_db+prepare_history及6份研究导入，schema4→5、integrity、配置/成员/seen/outbox原状态和正文指纹均保持，重复导入不增版本，导出成功。未下载生产库或把它变成fixture，未停止/写入正式业务库。
- 演练工具先后修正审计表名称、宿主Python路径API兼容及最小权限目录可读性，失败仅发生在读取或影子目录/容器，正式数据未修改；最终结果ok/schema5/6公司/5基础可用/1部分覆盖/idempotent/preserved。正式发布仍经过原队列保护、停机备份、初始化及健康/版本心跳链路；不设置WORKER_QUEUE_APPROVED，不清队列，不改.env或受限SSH入口。

### 2026-11-03 15:40 最新版本生产验收

- 发布业务SHA为f3085e9e113bce25034c3f6fbf6bfbe62f25c2af，经既有main发布[run41588319498](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/41588319498)完成test/image/deploy，三项均success。Linux完整 **677 passed in76.40s**（本地Windows跳过的真实软链接用例在Linux已执行）；正式镜像为`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:9d25cd3a134346eb838585a25611d46590110bea33d33e66df4128a561a8bdd0`。未更改原受限发布入口或固定部署脚本928f1fc1…，未绕过待办队列保护。
- 升级前自动备份shared/data/backups/pre-image-20261103T061543024085Z.db：schema4、integrity=ok，完整成员注册/配置/审计及全局配置指纹与发布前一致。schema5升级后不能直接运行低schema旧应用，不自动恢复覆盖共享库。
- 实际执行`tmp/deploy-current.py verify f3085e9e113bce25034c3f6fbf6bfbe62f25c2af`核对新镜像/版本：app/worker均healthy、只读根、UID10001:10001，新SHA心跳07:40:15Z；公网health/ready均code0与相同SHA，最近10分钟ERROR/CRITICAL/Traceback均0。正式SQLite schema5、integrity=ok、journal=delete；环境哈希208531db…、全局及两位active成员完整配置/审计指纹与发布前完全相同，个人版本仍均3。监控保持既有true授权，没有新增收件人或重置订阅。
- `business_report_revisions_v1`与`business_event_receipts_v1`标记各1，已重建业务事件507、事实271、版本529、实际接受证据91。升级后自然15:00及之前各正常时槽有成功记录，未强制补跑、试发或调用额外模型来验收。原sent outbox仍87；pending通知、候选及管理任务均0。事件表计数不等于手机提醒数，接受证据不代表已读，也不据空窗声称线上重复率归零。
- 实际执行`tmp/deploy-current.py import-research f3085e9e113bce25034c3f6fbf6bfbe62f25c2af`：先持原部署锁并生成pre-research-import-*在线备份及完整性检查，再从stdin接收本地六份公开JSON，使用短事务追加导入并导出到`/srv/stock-watch/shared/data/research/reports/`。输入资料没有放入Git/镜像层或混入成员私有背景；此过程未访问新闻/DeepSeek/消息接口，没有写seen或outbox。
- 实际导入结果6公司/6证券/6基线版本/6研究任务，5基础研究门槛通过/1部分覆盖；重复导入不增版本，预期比较和经过验证的收益预测均未启用。片仔癀保留已核半年报和最新三季报待核状态。导入后再次verify，库完整性、所有配置/环境指纹、健康与心跳均通过；研究资料处于生产持久目录，仍未接入自动研究刷新或实时新闻判断。
- 更新PLAN、业务事件说明和研究设计/使用文档标记实际发布。后续仅文档提交带[skip ci]，不重新部署已验收业务镜像；剩余研究缺口及真实事件归并/手机收件效果按自然运行观察，不将离线程序测试解释为金融预测有效性。

## 2026-11-03 成员订阅与研究网页实施/发布准备

- 操作者要求让stock.janettepa.uk展示所有用户及关注股票，并能进入股票基线分析状态子页。实际HTTP核对原首页404、health/ready均200且f3085e9…；域名已经承载回调/健康/推送，故在现有WSGI app加首页/登录/股票详情，保留原Nginx、DNS、证书、回调与推送路由，没有迁往新的托管平台。
- 参考Sites页面/预览规范，按用户指定的既有服务器部署方式实现；三名gpt-6.1-sol子agent分工只读数据、视图及专用会话鉴权。新增dashboard.py/dashboard_auth.py/dashboard_data.py/dashboard_views.py，settings增加4个独立后台配置字段（密码/会话密钥repr隐藏）。app没有调度器或研究采集，没有修改schema5。
- 总览显示本组织所有成员含停用状态、版本、股票/主题/关键词、方向/等级/关注点和研究覆盖；股票页显示证券币种、四项能力、最新期是否核对、十部分研究/精确指标、假设反证/监控映射、来源与历史。数据使用mode=ro/query_only/短读事务及字段白名单，不读消息/确认/凭证或其他组织。首次访问及所有未认证子页只显示登录，不提前打开资料库；私密响应no-store/noindex，HTML/来源URL转义。
- 独立管理员登录不复用推送密钥；8小时HMAC会话、HTTPS/HttpOnly/SameSite Strict Cookie、CSRF/固定Origin、密码与用户名轮换撤销、有限失败冷却/有界内存。语义占位/缺配置不允许私密页面。源码及测试不保存真实凭据。
- 实际相关离线测试69 passed（当时auth后续加固后全量覆盖增加）；最终完整 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**735 passed, 1 skipped in155.20s**。compileall通过。真实生产库无网络影子演练 `.venv/Scripts/python.exe tmp/deploy-current.py rehearse f3085e9e113bce25034c3f6fbf6bfbe62f25c2af`：schema5保持、6公司/5基础门槛通过/1部分、重复幂等、旧配置/成员/seen/outbox指纹不变；没有写正式业务库。
- 本机loopback预览仅使用demo_admin/demo_member合成身份和公开研究文件；HTTP实际检查总览、兆易和片仔癀详情、登录和CSS均200，链接/表格存在，片仔癀最新期明确待核，不含inline脚本/样式。通过open_in_codex请求展示预览。自动cua浏览器两次初始化均因Windows沙箱helper/受信Node进程失败，未绕用其他浏览器驱动，不能声称视觉/移动端浏览器验收完成；后续按真实HTTPS功能验收记录。
- 实际任务内 `tmp/portal-ops.py provision` 仅在部署锁下原子追加DASHBOARD_USERNAME/PASSWORD/SESSION_SECRET/ORIGIN，原文件私密备份为shared/.env.before-dashboard-20261103T131254566507Z，原所有非后台参数逐行保持。环境哈希208531db…→897f484f…；root600不变，原回调/推送/DeepSeek和MONITOR_ENABLED未变。网页登录信息仅写本机未跟踪.env.dashboard.local，签名密钥仅在服务器；工具stdout只输出路径/哈希/状态，没有密码/会话值。
- provisioning后的生产baseline：仍f3085e9…，两位active、原配置/审计指纹cec5fb02…和全局d492eb01…，schema5/完整性ok、6研究版本；pending候选/outbox/管理任务均0。旧容器忽略新增网页配置，待新发布读取；现有worker授权保持true。本轮不强制扫描、试发、清队列或新增成员。

### 2026-11-03 21:28 网页生产验收

- 业务提交39b61f2521e88a10a125d3e61bd241979fe05d89经[run41643640789](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/41643640789)完成test/image/deploy，三项success。Linux完整 **736 passed in72.13s**（包含Windows跳过用例）。生产不可变镜像`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:6b9eaf8fcb0b98b5e5f04656979908b47d4579c9433ab24a291c3af15c355e2f`，没有修改Nginx/DNS/原受限部署入口或固定脚本928f1fc1…。
- 原链路生成shared/data/backups/pre-image-20261103T132545994557Z.db，schema5/integrity=ok；成员注册/配置/审计及全局配置指纹与部署baseline一致。正式库仍schema5、DELETE journal、完整性ok，研究仍6公司/6证券/6版本/6任务，无研究或成员信息重置。
- 实际 `.venv/Scripts/python.exe tmp/deploy-current.py verify 39b61f2521e88a10a125d3e61bd241979fe05d89`：app/worker均healthy/UID10001:10001/只读根、新SHA心跳13:28:36Z；公网health/ready为200/code0/同SHA，最近10分钟错误计数0。新增网页环境哈希897f484f…与baseline相同，所有原非后台环境参数和两位active成员配置指纹保持原值，MONITOR_ENABLED既有true未变。
- 实际 `.venv/Scripts/python.exe tmp/portal-ops.py check 39b61f2521e88a10a125d3e61bd241979fe05d89` 通过：CookieJar在内存读取专用登录信息，真实HTTPS首页返回登录且no-store，正确CSRF/Origin登录进入总览；六个实际股票页均200并有研究章节及来源，片仔癀最新期保持待核；POST退出清Cookie，随后直接访问子页只见登录不见研究/成员数据。工具只输出成功布尔与页面数量，不记录密码、Cookie或私密页面正文。
- 当前pending通知/候选/管理任务均0，outbox仍sent87，模型usage仍275；本轮没有强制扫描、付费模型或实际消息测试。原微信/推送路径保持同一路由并通过离线回归；不将本轮网页HTTP测试称为重新验证手机真实收件。
- 使用open_in_codex请求展示正式入口https://stock.janettepa.uk/，替换本机合成预览；已停止本任务owned loopback预览进程。实际浏览器视觉/移动适配尚未通过自动浏览器实测，限制已写WEB_PORTAL.md，HTTP与离线功能验收已完成。
- 初始用户名/密码/入口仅保存在本机被Git忽略的.env.dashboard.local，服务器签名密钥没有复制到本机文件。没有把登录密码发入聊天、日志、提交、URL或研究fixture。后续仅文档提交带[skip ci]保存验收状态，不重新部署业务镜像。

## 2026-11-03 网页原生表单“登录页面已失效”修复准备

- 操作者反馈真实浏览器登录被提示页面已失效。复核发现dashboard响应全局no-referrer，而Auth.same_origin严格要求Origin等于配置域名；Fetch标准明确非CORS普通表单POST在no-referrer下Origin为null。原urllib验收手动填正确Origin，漏验该浏览器行为，先前HTTP成功不能证明原生表单成功。这是本轮修复的验收缺口；没有把问题归咎于操作者输入或重置密码。
- root以线上GET取得的Referrer-Policy推导非CORS表单Origin，使用合成诊断凭据及真实签名预登录Cookie发请求，复现policy=no-referrer、Origin受抑、HTTP403和相同页面失效提示。没有读取用户本次表单或记录真实密码/Cookie。gpt-6.1-sol独立只读审查及官方MDN/WHATWG规范一致支持该机制；不是已捕获用户浏览器请求头的断言。
- 最小修复将响应策略改same-origin，保留null/缺失/外源Origin拒绝和全部CSRF签名/绑定校验；跨站来源仍不发送Referer。另复用签名与有效期校验通过的既有预登录Cookie，防多标签页互相覆盖。600秒有效期不放宽，篡改/过期令牌仍拒绝，刷新取新值；会话/密码/环境配置不变。
- 新增tests/test_dashboard_browser_contract.py十场景，按实际响应策略和Fetch非CORS原生POST规则推导Origin，不手动恒定正确值；旧代码7 passed/3 failed，准确覆盖策略冲突及多标签问题，修复后连同鉴权/API **51 passed in2.02s**。完整离线 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**745 passed, 1 skipped in163.53s**；compileall/diffcheck通过，跳过仍为Windows真实Linux软链接用例。
- 真浏览器cua再次因Windows sandbox helper_unknown_error无法启动，未绕用其他驱动；规范合同回放和HTTP复现明确不称为真实浏览器实测。官方依据：https://fetch.spec.whatwg.org/#append-a-request-origin-header ，https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy#effect_on_the_origin_header 。
- 修正ignored portal-ops.py生产验收：从实际页面策略推导Origin，再以同浏览器两次GET的旧表单提交，验证登录/退出；不再默认补入正确Origin。只在内存使用现有网页登录文件，未更改任何凭据，不记录私密页面正文。
- 发布前真实baseline仍39b61f2…/schema5，app/worker健康，成员/全局/环境指纹与上一版相同（897f484f…），6研究版本；pending通知/候选/管理任务0。保留原受限发布/备份/队列保护，不改变监控、订阅、推送或研究数据。

### 2026-11-03 22:03 登录表单修复生产验收

- 业务SHA017c2ae5a06c4b9eb83e7e83de140d9c688bbaf6经[run41648977752](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/41648977752)完成test/image/deploy，三项success；Linux完整 **746 passed in64.62s**。镜像`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:8fdc4a2e2d7233e7d1dcc05e0c9d834b9f1d21c93ae79fdb74dac4c6d1d3d7e1`；自动升级前备份pre-image-20261103T140057178988Z.db为schema5/integrity ok，成员及全局配置与baseline一致。
- 实际执行修正版`tmp/portal-ops.py check 017c2ae5a06c4b9eb83e7e83de140d9c688bbaf6`：从线上响应策略推导普通同源表单Origin，先开首页再开登录页、使用原页隐藏令牌和最新Cookie提交，成功登录总览，六股票页通过，退出清Cookie并恢复访问隔离，health/ready同SHA。工具输出native_form_origin_contract=true/two_tab_form_valid=true/real_browser_used=false；不再把手动Origin的urllib成功当作原生表单覆盖，仍不冒充真实浏览器自动化。
- `tmp/deploy-current.py verify 017c2ae…`：app/worker healthy、UID10001/只读根、新SHA心跳14:03:27Z；公网health/ready code0/同SHA，最近10分钟错误0。正式库schema5/DELETE/完整性ok，原成员注册/配置/审计、全局配置及环境897f484f…均保持；两位active成员、6研究版本、sent87、模型用量记录275，所有待办0。既有用户名、密码、签名密钥未重置，未改监控/订阅/研究或额外试发模型消息。
- WEB_PORTAL/PLAN标记当前修复版本及旧验收缺口；后续文档提交skip ci不再部署。用户需要刷新或重新打开登录页以替换已加载的旧响应策略/表单；现有网页登录凭据不变。

## 2026-11-03 23:00 兆易创新深度研究基线第2版

- 操作者指出初始研究只有最新财报分析、缺少多角度数据和结论，要求按原十部分方案先更新兆易创新。核对确认旧档仅1来源/6指标，最低fundamental门槛不能代表完整研究；本轮不改业务代码、schema、研究能力判定或自动监控范围。
- root与三位gpt-6.1-sol分别调查并交叉审查财务、行业/竞争、治理/估值：以巨潮/港交所公司原件为核心，补2023—2025全年比较数、2026半年与三季度单季/累计、分产品收入/成本/毛利、渠道/终端、研发费用/资本化、库存/应收/受限现金/现金资本开支、供应商集中、关联采购及审批、并购承诺、分红实际完成和回购成交/注销边界；另读TrendForce细分供需、华邦官方业绩、Gartner PC出货和工信部汽车批发数据。发行人转引市场份额限定年份/产品范围，未宣称独立取得完整份额表。
- 取得11月3日公开的公司IR记录2026-004原文公开镜像（10月29日会议），保留待官方同本核验；管理层称成本上涨滞后于售价、高毛利可能先维持再正常化、消费DRAM高价抑制需求及2027MCU展望，均归因管理层并区别前瞻/已实现。新版as_of为2026-11-03T14:53:28.400400Z，没有回填上午旧基线，也未用11月4日材料。
- 数据成果：15来源、66条分类型陈述、99结构化原始/派生指标、8假设、10事件映射，十部分均展开。Q4悲观/基准/乐观收入与毛利参数、费用率12%/税率15%为内部压力假设；近似持续利润27.13/39.34/49.50亿元，不冒充扣非归母精确预测。估值为中周期归母持续业务利润×假设PE敏感性及A/H反算方法；无同期行情/最新完全稀释股数闭环或事前共识，不报当前PE/PB、目标价、超预期或收益概率，后两项能力仍false。
- 9份公开PDF及SHA256、抽取正文和关键表格PNG缓存于ignored `data/research/sources/gigadevice/`；p6/7图像确认Q3短借2亿元为2025年末列，2026列空白不填造0；p17年度分产品及H1 p134合并附注核对，未误用母公司。研究底稿/三路审查/Decimal核算记录在ignored `data/research/working/`。已采纳审查意见：管理层预测保留“预计”、ASP压力测试固定销量/结构/成本而非收入、16.38%明确前五供应商中关联采购/年度总采购、A股跟踪证券与公司A+H身份分开、PE净利润和EV口径不混用。
- 实际执行 `.venv/Scripts/python.exe tmp/build-gd-baseline.py`，归档输入文件SHA256 c0d5fa2f55413cdfb9144bb30adbe7595864d3454158e085f3efaea53fc5d072；规范化数据库content_hash **85d99dd7968dcb7af40f256ef05609074d63e2ab7b8ded76d34a73844aeeab52**。原v1 JSON另留ignored history，数据库历史不可覆盖。
- 离线真实数据验收 `tmp/validate-gd-revision.py check`：副本追加v2、同内容幂等、99指标无重复、分产品收入合计/毛利、累计减半年等于单季、非经常差额、现金减资本开支、三情景Decimal计算与导出均通过；其他研究/配置/业务表指纹不变，完整性ok。初次验收把北京时间12点预期为v1而失败，实际v1在12:34建立，正确应为空；修正验收同时检查12点为空、14点为v1，未修改业务实现或历史时点。`apply-local`在独立本地备份后成功，仅兆易追加v2，其余内容指纹保持。
- 完整离线 `.venv/Scripts/python.exe -m pytest`：**745 passed, 1 skipped in153.27s**；skip仍为Windows真实Linux软链接用例。本轮仅研究数据/文档变化，不新增真实资料测试fixture，未将此前Linux运行冒充本轮重跑。
- 实际生产副本演练 `tmp/publish-gd-revision.py rehearse`：使用现有schema5备份、网络none/只读容器隔离导入单公司v2，旧历史与其他数据指纹保留、幂等/完整性通过，总研究版本6→7。随后 `import-research`在deploy.lock及正式备份 `/srv/stock-watch/shared/data/backups/pre-research-import-20261103T145944049378Z.db` 后导入**同一份**研究，返回v2及同content_hash，其他公司/成员配置/seen/outbox/模型使用记录保持；导出报告同步原持久目录，不重建或重启app/worker。
- `tmp/check-gd-portal.py`通过真实HTTPS认证读回：兆易当前页15source anchors/99指标行且含新版结论，version=1仍1来源/6指标；未登录与退出后隐藏研究数据。只输出数量/布尔，不记录登录密码、Cookie或成员页面正文。该验收是HTTP读回，未称真实浏览器视觉验收。
- `tmp/deploy-current.py status`：生产仍业务SHA017c2ae…/原镜像、schema5/DELETE/integrity ok；app/worker healthy，UID10001/只读根，15:00:27Z正常心跳，近10分钟错误0。全局配置d492eb01…、成员配置/审计cec5fb02…、环境897f484f…及监控原值均不变；6公司/6证券/7研究版本，sent87、model_usage275，pending通知/候选/管理任务0。本轮没有强制新闻扫描、付费模型或真实投递。
- `RESEARCH_BASELINE.md`新增深度研究交付标准，明确其他五家仍是初始材料，PLAN同步当前范围；原始研究/SQLite/备份继续留持久data且不进Git/镜像。文档提交使用skip ci，避免无业务变动的镜像部署。

## 2026-11-04 09:16 阿里巴巴/中芯国际深度研究第2版

- 操作者要求继续按兆易标准更新阿里与中芯。沿用Data研究证据/口径核验和现有十部分档案格式；三位gpt-6.1-sol并行做公司财务、行业竞争及交叉审查，root组装/图像抽核/计算/归档。没有新增业务代码或将研究接入实时AI提醒。
- 阿里：10项来源、127项去重结构化原始指标、43条分类型陈述、8假设/10映射。公司六月2026季（CYQ2/FY2027Q1）、2026三月季及FY2024—2026、SEC 20-F，辅以腾讯/百度/京东原始业绩、NBS消费及官方模型产品价目。新分部与2025六月重列同期比较，年度旧结构另列；CMR收入抵减与管理层同口径值、总capex与公司FCF资格现金支出、GAAP/non-GAAP、股权支付及回购后股数净增分开。六月EBITA桥397.49+56.28−138.61−41.87=273.29亿元，扣非现金SBC/摊销/减值等至GAAP经营151.61亿元；FCF六月22945−67660+45=−44670百万元、FY26 76213−122021−874+73=−46609百万元。回购实际支付与年度普通股净增不混淆。
- 中芯：8项来源、143指标、42条陈述、8假设/10映射。2024/2025全年和2025Q2/2026Q1/Q2 IFRS美元与2026H1 CAS人民币独立序列，辅以TSMC/UMC正式Q3、PC/汽车需求及历史BIS原件。明确全部收入地域与晶圆应用分母、标准8英寸/12英寸等效、12英寸非先进节点、总折旧含制造折旧、集团/归母/少数与联营投资收益。核实半年末无用途受限资金、一年内债务约351.15亿元、中芯北方收购已执行及新增发行股、中芯南方40.90%凭董事会控制并表、少数注资与银行融资区别。
- 关键原件缓存于ignored `data/research/sources/{alibaba,smic}/`，数据/源manifest与三份审查在`data/research/working/`。root用pdftoppm/view_image抽核阿里六月p7分部利润桥及p25 FCF，中芯CAS p7半年数据及p25资产负债/受限资金。采纳审查修正：百度内部管理账未经审计、UMC表述不泛化为全行业；中芯中国90.2%为全部收入地域，出货×价格限定晶圆业务；阿里股份支付桥明确非现金项，防重复扣除。
- 未可验证材料保留缺口：美团Q2官方PDF 403未读取正文不填经营值；华虹发行主体/范围未闭环未纳入；上交所业绩会预告URL两次得到gzip/HTML而非PDF，未作为已核源或据此填写精确日历；BIS2024公告/补贴征求意见稿明确历史非当前全量规则。模型客户ROI、即时零售独立补贴和中芯先进节点/良率等未知不补造。没有使用尚未披露九月季度实际值。
- 内部情景建立于11月4日，明确是季后披露前核验而非季初预测。阿里分部EBITA压力结果179.03/276.11/380.21亿元，OCF减总capex另测、不是公司FCF；中芯Q3原管理层收入环比2%–4%/毛利26%–28%指引与内部压力分开，未推无依据归母。估值提供条件敏感性与价格反算方法，缺同期行情/最新稀释数/事前共识，expectation_comparison及validated_prediction继续false。
- 实际 `.venv/Scripts/python.exe tmp/build-two-baselines.py`：as_of=2026-11-04T01:12:54.617052Z。规范content_hash阿里**330578fadce9c37a5b6d51ff97599303e9aeef8326a695130575bf0cd410cab8**；中芯**9815a5d95034fe0119fd82366c9efa5f4d720432cd34c4fca9ce293d5e3a7320**。原v1另存history且数据库保留，其他公司文件未改。
- 完整离线 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**745 passed, 1 skipped in175.81s**，Windows真实Linux软链接用例仍skip；本轮不重跑此前Linux结果或声称已运行新CI。`tmp/two-revision-ops.py check`核去重、FCF/利润/归母少数/折旧包含等Decimal等式、历史可得时点、v2追加与幂等、其他表及其他公司指纹、完整性/导出；`apply-local`在备份后通过。没有真实资料fixture或外部网络测试。
- `tmp/two-revision-ops.py rehearse`：生产真实副本、网络none/只读隔离容器，两个v2同内容导入通过，总版本7→9；正式`import-research`在deploy.lock及备份`/srv/stock-watch/shared/data/backups/pre-research-import-20261104T011443443439Z.db`后成功，返回相同content_hash。事务内核其他研究/原历史、配置/审计/seen/outbox/model_usage指纹保留，研究导出同步原持久目录，未重启/重建服务。
- `tmp/check-two-portal.py`真实HTTPS认证读回通过：9988.HK当前10来源/127指标、688981.SH当前8来源/143指标，均有v1/v2链接，历史各1来源/8指标；退出和未登录隐藏研究，health/ready code0同SHA。只输出数量/布尔，未记录凭据/Cookie/私密页面；HTTP验收不称浏览器视觉验收。
- `tmp/deploy-current.py status`：业务仍017c2ae…/原镜像、schema5/DELETE/integrity ok，6公司6证券9版本，app/worker healthy、UID10001/只读根，01:15:32Z心跳、近10分钟错误0。当前成员配置/审计0c7da39a…在本轮08:55取证时已不同于昨日，更新后保持当前值；全局d492eb01…及环境897f484f…不变。既有监控09:00起自然运行，sent90→91、模型275→281及5 pending候选为自然业务变化，不伪称全任务期间静止，也没有为研究验收额外调用模型/扫描/发送。仅更新研究数据，未清理这些队列或扩充收件人。
- PLAN/RESEARCH_BASELINE同步三家深度基线与剩余三家范围，文档提交skip ci；研究/SQLite/原件/备份保持ignored data，不进Git或镜像。

## 2026-11-05 研究基线未进入提醒、偏利好与板块异动遗漏诊断

- 操作者询问研究已经上线为何推送仍似新闻复述且偏利好、与ChatGPT三只股票盘前报告有何差异，以及11月4日科创半导体大涨为何缺少解释。本轮完成代码及生产只读定位、报告结构对比，新增`docs/RESEARCH_ALERT_GAP.md`并在RESEARCH_BASELINE顶部明确档案上线与分析接入的区别；没有实施新业务分析链路、提交/推送或部署。
- 实际执行`git status --short`、`git log -4 --oneline`、`rg --files`、`rg -n`及定点`Get-Content`，确认ResearchStore仅在研究CLI/网页等路径读取；实时scan/analyzer不读取基线，fact_context仅是本业务事件事实差异，缓存键也没有研究版本。基线的反证与监控映射尚未成为分析输入或行业采集任务，不能将第2版研究上线称为实时分析已升级。
- 实际 `.venv/Scripts/python.exe tmp/audit-research-alert-gap.py`：沿用既有StrictHostKeyChecking SSH，仅在生产SQLite `mode=ro/query_only`和短读事务下查询；规范换行SHA256核对7个模块全部与本地一致。北京时间09:53:34快照仍017c2ae…/schema5/提示v4，兆易/阿里/中芯均v2，09:50自然监控成功。未修改任何生产库/环境/开关/订阅/队列；不调用新闻、DeepSeek或企业微信接口。普通执行通道初始化失败后使用获准本机通道，未扩大服务器权限。
- 11月3日00:00至核对时点新闻池539条（未达5000读取上限），其中兆易相关119条摘要中位数117字符、最大147字符；搜索客户端不读取来源全文。11月4日已发送摘要内兆易目标判断5项均为利好/重要，订阅却为both/important，未发现统一屏蔽利空。该统计是目标分析条目，不是5条微信消息或已读证据；短样本不能证明每项方向判断错误。
- 11月4日标题含科创/半导体/存储/芯片的池记录73条。按AMD/午后/科创半导体等标题抽查16个报道，当前分析规格与已存事件版本重建缓存命中13个报道/18项目标判断，18项均普通/不确定/market_recap/is_fundamental=false/should_notify=false；包括AMD业绩、密集回购和半导体午后拉升报道。未命中项不冒称从未分析。现有任务要求目标公司新增经营事实，缺少独立行情解释；不能将行业上涨直接认定个股利润上修，但也不应因此省略板块重要变化。
- 同时核对当前仅个股名/别名/代码检索，没有启用行业主题或自动沿研究映射补数据；唯一worker只在工作日09:00—15:00扫描。收盘后原因分析需等次日且仍受基本面/时效过滤。只读汇总中来源时间冲突/过期次数与独立漏报数不同，本轮未据此放宽规则。临时扩展审计曾误用表名而只读失败，修正实际business_event_evidence后成功，未写库或暴露原始错误/敏感正文。脱敏结果仅存ignored `data/research/working/alert-gap-audit-20261105.json`。
- 经用户澄清，实际用list_threads/read_thread读取ChatGPT《三只重点股票盘前监控》11月5日08:55报告，对比其行业数据与原判断、现货与合约、产品范围及证伪条件结构；未向其他聊天发送消息或更改任何定时任务，也未复制完整报告到项目。报告本身同样未解释昨日板块大涨，且本轮未重新核验其全部报价/日历，不能把文字观感视为所有事实已验证或推断底层模型配置。
- 通过web核对11月4日实际行情报道及20:40科技板块点评，来源链接写入诊断。后者的海外业绩、行业供需/回购等仅为公开提出的候选催化，不当作已证明的单一因果或据此调整盈利预测。建议下一步接研究版本/反证到增量判断、按研究问题补行业源、增设独立板块异动综合；上述均未实施，不整体关闭噪声过滤、不强凑利空、不宣称收益预测能力。
- 实际完整离线 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**745 passed, 1 skipped in151.48s**；跳过仍是Windows真实Linux软链接用例。默认测试统一阻断外部网络，本轮无新增业务测试或修改业务代码；回归通过只验证当前实现，不证明上述改造已完成。`git diff --check`通过；本轮仅诊断文档及ignored审计工具/脱敏结果变更。

### 同日补充：同样只输入公司名为何结果不同

- 操作者指出ChatGPT盘前报告同样只提供公司名。本轮澄清先前说明中可能将系统研究责任误归为用户输入不足的问题：公司名足以提出需求，程序应自行展开研究。实际定点读取analyzer/config/news及ALERT_QUALITY_PLAN，确认当前实现是固定检索加新闻分类器，未连接主动补查工具或循环；模型的followup只是待核文本，不触发资料查询。
- 原降噪/去重/费用整改使通知聚焦新经营事实，后来研究上线仍限归档，尚未补上问题拆解、资料核验及综合研究执行。数据覆盖是缺口之一，不能解释为用户必须多填行业词、仅换新闻供应商便可达到报告效果，也没有证据将差异全归因于底层模型能力。
- 仅补充诊断文档，无业务/生产/订阅/自动任务变更，没有外部模型或消息调用。沿用本聊天同业务代码完整离线745 passed/1 skipped结果，不因纯说明文档变更重复回归；`git diff --check`通过。

### 同日补充：实际搜索过滤顺序与新增研究上下文成本

- 用户提出东方财富个股资讯已有新闻、逐篇配合基线及行业资料应可控制token。root与两个只读子agent分别核对news/query_policy、扫描过滤及模型计量/本地基线长度；未委托任何生产变更。实际执行定点`Get-Content`、`rg -n`与`.venv/Scripts/python.exe tmp/audit-news-cost.py`，补充RESEARCH_ALERT_GAP说明。
- 确认全站关键词按时间取每词第一页20条、无分页；通常查主词、15分钟覆盖别名、失败空结果回退。返回后要求标题/摘要出现目标词，未逐条遍历页面资讯清单。web实际打开兆易个股页及资讯入口，行情页“更多”也链接公司名搜索；动态列表未逐篇对账，不能因页面与程序入口不同断言是两套完全不同的源。
- 确认24小时发现池与普通2小时时效不同；先查已处理/接受事实、再行情模板及时间过滤，缓存/预算后每轮最多10新逻辑任务、最多5独立任务合批。前置经营词覆盖行情模板，但模型后仍有is_fundamental闸门。现有API批处理不等于多篇综合研究，加入基线的token并非当前不解释行情的直接原因。
- 生产15:46:33只读汇总11月4日news类别：47成功请求/139逻辑任务，输入63,744、输出26,447、实际总90,191，未知usage0；输入缓存命中18,048已在输入内。范围为全体成员，不是仅兆易；现生产小时60,000/日300,000，昨日总用量30.1%日预算，不据此保证各小时未受限或预测改造后费用。沿用严格SSH和mode=ro/query_only短读事务，不读取正文/成员身份，不调用模型或消息接口；结果留ignored data持久目录。
- 子agent本地长度统计：兆易完整紧凑基线36,715字符/57,797字节，8假设+10映射3,518字符/6,350字节，价格/ASP/毛利/成本4假设+5映射1,825字符/3,261字节。均不是精确token；支持先使用相关研究摘录、共享行业快照及新增文章缓存的可控范围，不假定必须先建全网研究或把完整基线每篇重送。
- 仅文档及ignored只读诊断工具/脱敏汇总变更，未修改业务/测试/线上版本、预算、订阅或监控。沿用本聊天同业务代码745 passed/1 skipped完整离线回归，无需因纯诊断重复；`git diff --check`通过。尚未逐篇核对网页列表覆盖、未实测加入研究上下文后的token及效果，本轮不声称已修复。

### 同日补充：确认证券关联资讯接口与研究token增量情景

- 操作者再次指出个股资讯已含公司及行业内容，并询问30%预算及加入基线后的数量。root只读读取东方财富页面HTML及实际a.js，不执行下载代码；定位栏目ti/tl组件按证券标识请求np-listapi的comm/web/getListInfo。实际兆易mTypeAndCode=1.603986/pageSize20 GET返回code1/20项，含Art_Code/时间/URL和标题未含公司名的DRAM价格新闻。纠正此前仅凭“更多”跳搜索未解释栏目本身取数的取证缺口；未接入生产或声称已验证分页/所有证券覆盖。公开缓存仅留ignored data/research/working/eastmoney-column-20261105。
- 子agent只读历史核对证明旧legacy已用同一全站搜索接口、第一页20条及标题摘要别名匹配，迁移要求保留既有行为；本地没有“比较后认定股票关联资讯更差”的验收证据。采用搜索属于历史实现选择，并非必须如此。来源ID可去同篇，换ID转载仍须事件层；研究映射或关联资讯无需用户补齐公司名关键字。
- 解释30.1%是11月4日news类别实际90,191 token÷应用自设日保护上限300,000，不是账户余额/套餐/资金使用比例，没有修改该上限。web读取DeepSeek官方token_usage中文0.6token/字符粗估，未下载分词器或付费验证；本地无可用官方分词器，不将字节预算公式当实耗。
- 用昨日全系统139逻辑任务、假设同公司平均3项共享背景（47个新批次，不把现有47次混合请求当可共享）、每批1800字相关基线+1000字行业快照、每项输出增加100—300token估算：仅补背景较现状新增约9.3万—12.1万/日，总18.3万—21.1万；若全部改读1500—3000字正文、以117字旧摘要作情景替换，新增约20.8万—36.1万，总29.8万—45.1万。均非改造后实测，未含额外多轮检索/压缩模型调用；任务量、分组/隐私、正文长度会改变结果，可能达到/超过现有日上限，不能以旧30%保证未来额度。
- 实际执行PowerShell中Python3.12公开HTML/JS/关联列表只读请求与本地长度/乘算，补充RESEARCH_ALERT_GAP并将明确假设存ignored data/research/working/news-context-cost-estimate-20261105.json。没有业务/测试、生产配置/预算、订阅或监控变更，也未调用模型或发送消息。沿用本聊天同业务代码745 passed/1 skipped离线回归；`git diff --check`通过。

### 同日计划确认：调整资讯采集并接入相关研究基线（待实施）

- 操作者明确要求将“调整关键词搜索”和“加入相关基线分析”两项加入项目计划。本轮在PLAN顶部新增下一步优先计划，分别列为待实施任务：股票按证券关联资讯采集、关键词补充；新闻与相关基线/反证/行业材料作增量分析。同步RESEARCH_BASELINE计划入口，保留现有诊断及所有既有工作区文档改动。
- 计划写明分页/水位、来源关联保留、旧身份和已通知账本衔接、失败及不支持证券降级；基线/材料版本进入分析规格、相关上下文共享、证据不足降级、正反事实与行情原因区分、实际token观察和具体回放验收。实施先采集后分析，开发/测试/上线/自然效果分别记状态；没有把计划列入当作已实现，也未新增收益预测、交易或独立调度任务。
- 实际只读执行`git status --short`、`Get-Content`、`rg -n`核对现有计划/证据，编辑三个文档后执行`git diff --check`及计划交叉引用检查。纯计划文档变更，沿用本聊天同业务代码完整离线745 passed/1 skipped回归，不重复测试；未改业务/测试/数据库、生产版本/预算/订阅/开关，未访问生产或调用新闻/模型/投递接口，未提交/推送或部署。

### 同日计划确认：三接口与工作日05:00云端研究更新（待实施）

- 操作者要求将三家公司研究基线云端更新方案写入执行计划，并指定每工作日早上5点。新增RESEARCH_CLOUD_PLAN详细计划及PLAN入口：固定周一至周五05:00、Asia/Shanghai；以星期定义工作日，节假日/调休不另套交易日历。云端是唯一周期触发器，app只HTTP、现有worker处理队列，不新增宿主机cron或本地替代任务。
- 记录snapshot/submit/status合同、独立研究队列与检查水位、每公司保存前expected_base_hash检查、幂等/租约恢复、无变化不增版、各公司部分成功、DB提交后仅重试导出及网页分离显示检查/实质更新。周一覆盖周末，来源失败不推进完整覆盖水位，纯时间变化不冒充新研究，沿用十部分深度标准。
- 明确平台接入和无人值守写授权为前置验收；MCP需OAuth，支持秘密变量的云执行环境可走受限HTTPS。已发现当前可用automation_update仅提供本地任务能力，未调用创建，不把本地调度当云端。实际云端任务ID和启用结果待接口、连接及生产验收通过后记录。
- 操作者分工限定为确认可用云端平台/账号，在连接就绪时完成账号登录和必要授权；已有权限范围内的工程、配置、离线测试、部署和核验由助手完成。无需操作者复制服务器命令、重新确认已指定的时间或在聊天提交凭证。
- 本轮只编辑上述计划文档并追加本记录；保留工作区其他任务既有业务、测试及文档改动，不提交/推送或部署，不访问生产、调用付费模型或发送消息。实际执行`git status --short`、定点`Get-Content`/`rg -n`、`git diff --check -- docs/PLAN.md docs/PROGRESS.md`与Python3.12标准库文档检查：计划链接、UTF-8、新文档行尾空白及diff检查通过；未对并行业务修改重新运行或宣称通过pytest。
## 2026-11-05 股票关联资讯与研究增量分析实施验收

- 操作者要求实现两项计划，随后要求继续。完成stock_news证券关联采集、受限正文补读、research_context时点及相关摘录、提示v5/合同v3、基线比较/反证展示；CLI与唯一worker接入。现有监控/订阅/预算/schema均未改值，没有新增研究调度/交易/收益预测。保留共享工作区另一个云端研究计划的文档改动，提交时单独分离，未实施该独立计划。
- 源接口SH/SZ/HK公开只读验证通过，HK补齐五位，pageIndex与返回页码校验；每轮有界24小时复查、失败不推进水位、旧ID/URL别名继承。正文限定官方文章域/路径、逐跳限制重定向、1MB/8000字符，每目标20篇及900秒缓存，未读优先、失败不刷新旧证据时间。源水位在归档成功的同一短事务更新，不因新入口清历史。
- 独立审查修复head早停漏后页、来源原始ID/旧URL绑定令ack回滚、旧长代表覆盖较短新全文三处边界；正文证据小型hash元数据存既有monitor_state，不复制正文。保守事实修订规则保留，无可靠事实锚的纯措辞变化仍不强制重跑旧评估，不宣称全部语义更正/归并已解决。
- 研究取事件前可用版本，后来基线只作背景；partial/needs_update/缺失明确标记，相关假设/反证/映射/指标/来源有界冻结并进入缓存指纹，同批共享公共摘录，成员结果索引独立。不通知的成功分析亦保留研究输入（15天），已通知原文及接受账本不重置。新增模型请求有基线时须返回研究字段，无法比较时禁止假支持/削弱判断。
- 实际相关命令：源兼容专项97 passed；研究相关组合101 passed及补时点后87 passed；质量/事件/采集专项154 passed；root采集研究/迁移组合87 passed。首次完整回归821 passed/2 failed/1 skipped，暴露不同成员共用结果索引问题，补入member.id后专项62 passed，增加新请求研究字段校验后63 passed。最终完整 `.venv/Scripts/python.exe -m pytest -q --tb=short`：**824 passed, 1 skipped in152.95s**；skip为既有Windows真实Linux软链接。compileall及diffcheck通过。默认测试均离线，真实材料不写fixture。
- 单独手动公开采集验收（非pytest）：兆易13条/2全文/associated_complete，阿里46条/2全文；阿里人为max_pages=3正确报告partial，未假称完整。结果在ignored data/research/working/source-client-acceptance-20261105.json，没有付费模型或实际投递。
- 实际 `.venv/Scripts/python.exe tmp/rehearse-research-alert.py`：正式库mode=ro/query_only备份至服务器专用release-checks目录，现镜像挂当前38业务文件，network=none/只读根/UID10001；init_db及FakeFetcher/FakeAnalyzer dry_run前后schema5、DDL/56表全行指纹9d4554c7…一致，5股票/5研究输入且三家深基线均可比较，9版本保留，queued0、真实新闻/模型/投递0。初次新目录umask077仅修本次隔离目录0755后成功，未改固定部署脚本。当前代码归档hash eadabcd5…与回放一致；脱敏结果留ignored data。
- 发布前实际 `.venv/Scripts/python.exe tmp/deploy-current.py baseline`：仍017c2ae…/schema5，app/worker健康、错误0，pending通知/候选/管理任务0；成员3804afd0…、全局d492eb01…、环境897f484f…及监控true既有hash固定。自动审批通道曾因账号用量未完成而拒绝执行（非不安全判定），用户要求继续后相同审批通道恢复；未绕过审核。待按既有受限发布链路提交、推送与核验，新真实模型输出/token与收件待自然时段观察，不以本轮假扫描声称效果验收。

### 2026-11-05 21:05 关联资讯与基线分析生产发布验收

- 业务提交a9a680d764f6ac7cfbf37224425ccaaf7d48a0f7已`git push origin main`，[run42031811058](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/42031811058)的test/image/deploy全部success。实际`tmp/github-ops.py test-evidence 127259902652`取得Linux完整 **825 passed in71.81s**，补齐Windows跳过项；镜像为`ghcr.io/qinyinxiaoyun/stockwatcher@sha256:fa39eba439ea8490650167b7d0e773c706ad42938d5d1eb22485ba8e534040bb`。
- 实际 `.venv/Scripts/python.exe tmp/deploy-current.py verify a9a680d764f6ac7cfbf37224425ccaaf7d48a0f7`：升级前备份pre-image-20261105T130359329396Z.db为schema5/integrity ok；正式库schema5/DELETE/完整性ok，6公司/6证券/9研究版本、成员配置3804afd0…/全局d492eb01…/环境897f484f…均与baseline一致，部署工具928f1fc1…未改。app/worker healthy、UID10001/只读根、新SHA心跳13:04:50Z，近10分钟错误0，公网health/ready均200/code0/同SHA。
- 实际 `tmp/verify-research-alert-release.py a9a680d…`：线上source、research_context、news、analyzer、quality、scan、member monitor、cli、delivery共9模块规范换行hash与本地一致；证券关联源已接入、prompt5/schema3。sent100/model_usage359、待发送/候选/管理任务0保持，监控原true及预算未调整；本轮未强制扫描、付费模型或实际试发。当前已过日内监控时段，新token、模型输出和手机收件需下一自然时段核实，不声称已完成效果验收。
- 本轮暂存19个任务文件，将并行云端研究计划在PLAN/PROGRESS的段落及RESEARCH_CLOUD_PLAN.md留在工作区，未混入业务发布、覆盖或实现。后续只提交本次发布记录与架构说明并带skip ci，不重新构建镜像；不因文档HEAD变化误报业务版本。

### 2026-11-05 云端研究三接口本地实现与离线验收（未创建定时任务）

- 操作者要求按研究云端计划实现代码，并明确先不要创建定时任务。本轮仅在本地实现，未创建/启用云端、本地或宿主机定时任务，未提交/推送、部署或调用生产接口。每周一至周五05:00、Asia/Shanghai仍只是后续计划；保留并行聊天已完成的关联资讯/研究分析发布记录，不混同这两次交付。
- 新增research_updates持久runs/items/checks，schema5→6迁移保留原成员配置/研究历史/seen/通知证据。实现按调用身份隔离的幂等请求、保存前CAS、公司独立结果、完整覆盖水位和七天回看窗口、研究内容指纹去噪、NO_CHANGE不增版/不刷新as_of、INCOMPLETE不推进水位、持久dry-run及fundamental最低就绪防退化。状态/快照含固定安全报告路径，来源缺失不伪造新研究或预测能力。
- 新增三个默认关闭的REST入口、稳定服务身份/独立Bearer、严格有界JSON与三公司白名单。app只受理/查询；现有worker每轮一个研究项，独立于新闻监控开关。备份用SQLite一致副本，CAS/研究/回执同短事务；monotonic耗时与token检查过期租约，导出待恢复保留租约、失败60秒退避且不饿死新任务。报告使用跨进程非阻塞锁、锁内一致读快照、逐文件原子替换/索引最后，异常后可恢复而不重复增版。
- 网页增加材料截止、最近检查/实质更新、覆盖截止/缺口、执行及导出状态；历史页把当前检查状态独立标识，兼容无新表的旧库，不显示principal或提交正文。可选MCP纯HTTP资源端使用官方SDK2.3.0/PyJWT2.15.1，验证本地公钥RS256/issuer/audience/subject/期限及read/write scopes，逐请求读取主体/撤销策略，提供保护资源发现；REST密钥不能认证MCP。不实现私有OAuth登录或发令牌，实际提供方账号/配置仍待连接验收。
- Settings/.env.example默认RESEARCH_API_ENABLED=false、RESEARCH_APPLY_ENABLED=false；MCP显式profile且默认不启动。增加受限Nginx研究路由/4MiB正文与镜像extra，未把配置模板应用到生产。实际安装本地开发依赖使用`uv pip install --python .venv/Scripts/python.exe mcp==2.3.0 PyJWT==2.15.1`；依赖解析安装不属于真实模型或新闻请求。
- 实际相关离线测试包括core/HTTP/worker/网页/MCP，MCP真实SDK传输及合成RSA令牌专项23 passed。第一次完整` .venv/Scripts/python.exe -m pytest -q`为870 passed、1 failed、2 skipped，唯一失败为旧订阅测试硬编码schema5；随schema6更新断言。完成修复及新增回归后重新运行完整同命令，最终 **886 passed, 2 skipped in158.10s**。跳过项为既有Linux软链接部署行为和本机无权限创建软链接；本轮未进行Linux容器或生产重演，不宣称跳过项已验证。
- 实际`git diff --check`与Python3.12文档UTF-8/相对链接检查通过。Docker Compose2.6.0不支持初次使用的no-env-resolution选项；改为明确选择无秘密的.env.example、合成镜像/SHA/目录并捕获输出，执行`docker compose --env-file .env.example -f compose.registry.yaml --profile research-mcp config --format json`后检查服务/命令/profile/回环端口通过，未启动容器。新接口/配置与限制见RESEARCH_CLOUD_API.md，执行计划已同步本地完成状态。
- 未验证项：真实OAuth提供方及账号绑定、外网MCP/持续写授权、生产schema6迁移/新镜像/Nginx配置、Linux锁及软链接行为。研究质量结构门槛不等于自动证明来源事实或深度；真实研究仍按十部分标准执行。定时任务按用户要求不创建，后续须单独开展这些连接/生产验收。

### 2026-11-05 云端研究接口生产发布与任务接入状态

- 操作者追加授权部署生产并按既有prompt创建工作日05:00任务，随后明确选择ChatGPT网页云端任务，并确认没有OAuth服务、需要新配置。本轮已完成生产REST发布和启用；云端任务因Auth0租户/用户授权及网页管理入口尚缺而未创建，未用本地任务或宿主机cron替代。
- 实际 `.venv/Scripts/python.exe tmp/deploy-current.py baseline` 捕获a9a680d/schema5、6公司/9版本，成员3804afd0…/全局d492eb01…/环境897f484f…、sent100/model_usage359，所有待投递/管理/候选为0，app/worker健康。未绕过WORKER_QUEUE_APPROVED。真实只读备份隔离演练`tmp/rehearse-research-cloud.py`升级5→6通过：56张旧表完整保留（app_meta.schema_version预期变6）、新队列为空、幂等及完整性通过，none网络/只读根/UID10001，无生产凭证或真实调用；初始演练把schema元信息也算作完全不变而断言失败，修为单独精确验证元信息后通过，不把该失败当生产数据损坏。
- 提交并推送业务 **6a21afa4d4c24330820467bc3beb525e7ea08ccc**；[run42039946079](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/42039946079) test/image/deploy全部success。实际 `tmp/github-ops.py test-evidence 127287812170` 获取Linux完整 **888 passed in73.44s**（补齐Windows两项跳过）。不可变镜像 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:25c1aea4915eee88e2bdaffe2dd59f539b3e098529d5fb38d0b900907dbaafc8`，容器SQLite3.46.1。
- 实际 `tmp/verify-research-cloud.py verify 6a21afa…`：正式schema6、DELETE、完整性ok；备份pre-image-20261105T135920135621Z.db仍schema5/integrity ok，6公司/9版本和全部既有成员/全局/环境hash保持，发布指针/镜像/SHA/worker心跳及公网health/ready一致，app/worker健康、UID10001/只读根、错误0；固定部署工具928f1fc1…未改。该验证先于有意添加研究配置/试运行记录执行。
- 实际 `tmp/provision-research-cloud.py provision/test/apply/status <完整SHA>` 全通过。在deploy.lock下只增加研究配置，server内生成独立随机token、root600备份/原子更新.env；先API=true/APPLY=false，再经测试后APPLY=true，并重建同镜像app/worker。其他环境行、既有MONITOR_ENABLED=true及成员/预算不变。Nginx只在已核对TLS server加入4MiB REST路径，nginx-t/reload通过；没有启动MCP或修改固定Compose/部署工具。最终环境hash7a991b5c…，白名单三公司、凭证只在服务器，未写入本地、Git或输出。
- HTTPS snapshot200，受理/查询闭环任务 `deploy-check-6a21afa4d4c2` 三公司均dry_run=true/validated，原基线9版本、覆盖记录0、配置/seen/outbox/model_usage逐表hash不变，新增仅1个研究运行/3个校验项，无真实新闻/模型/投递。启用正式保存后旧dry-run仍不会写入。未授权快照401。没有为验收捏造新材料或线上研究增版；首次实质研究/导出等待真实云端研究。
- 旧网页检查脚本假定至少6只关注股，因当前真实订阅并集为5而失败；改为独立读取当前订阅集合，与HTTP链接逐一精确比对，而不是降低到任意数量。实际 `tmp/check-research-cloud-portal.py <完整SHA>` 通过5股票页、三公司“仅校验”卡、全部相关历史链接/历史页、退出隐藏及health/ready；页面涉及8版本/37来源，全库9版本保留。此为HTTP脚本，不是浏览器操作；中间短SHA比较失败也未冒称成功。
- 云端能力实查：list_cloud_environments为空、项目仅local、automation_update创建仅本地；现存两个用户目录只发现AI工程周报，无三家公司研究任务。实际尝试网页工具，Windows helper启动失败，未进入或修改网页。Auth0插件目录搜索无可用结果。服务器实测总内存959MiB，未在原机叠加Keycloak；选择托管Auth0，已请操作者注册租户并提供公开域名（不发送密码/密钥），后续可设备登录一次后配置API/scopes/JWKS/主体策略，再完成ChatGPT授权与真实云端创建。
- 已保存准确工具名、增量/七天更正、十部分标准、CAS/幂等/真实回执和无外部推送的持久正文RESEARCH_DAILY_PROMPT.md；Auth0账号与资源配置清单在RESEARCH_AUTH0_SETUP.md。尚无OAuth租户、研究用户、MCP连接或云端task ID，不能声称明早05:00会自动运行。后续文档提交使用skip ci，不重新构建已验收镜像。

### 2026-11-06 Auth0接入与MCP权限发现修复（发布进行中）

- 操作者提供prod-stockwatch.jp.auth0.com，并分别明确批准官方CLI1.39.0下载/执行、该租户管理权限及本机登录持久化，完成管理员设备登录及独立研究账户PKCE登录。此前自动审批分别拒绝未经明确批准的CLI执行和广泛管理scope；补齐明确授权后原动作通过。中间另一次因账号用量无法完成自动审核，未执行该请求；本轮继续后恢复正常，未绕过审批。
- 官方CLI ZIP SHA256为8f480bd1f9805bf66c61d2c6f7efdacee67fb27b5a5a03d053be1f2326f9612d，与同版本checksums匹配；该结果不冒称发布者签名。令牌/CLI缓存保持本地私有，新增.config/忽略规则，未打印或提交。管理员登录有效期为11月6日08:50+08，后续研究连接使用独立账号/两项scope，不使用此管理令牌。
- 已实际创建研究API（固定identifier=https://stock.janettepa.uk/mcp/research，RS256，3600秒，两项scope，offline access），并核对tenant顶层resource_parameter_profile=compatibility。实际创建native/public客户端，authorization_code+refresh_token、PKCE S256；通过官方连接enabled-clients增量操作启用数据库登录。旧connections fields查询及PATCH enabled_clients字段400，已按实际CLI新接口修正；没有改写其他客户端启用名单。
- 独立账户登录验证issuer/audience/签名/两scope、3600秒期限及真实subject；随后实测refresh grant与旋转新refresh token、身份/受众一致。凭证仅存被忽略.env.auth0.research.local，不输出身份或令牌。ChatGPT静态回调由实际GET https://chatgpt.com/oauth/client.json取得，唯一为https://chatgpt.com/connector_platform_oauth_redirect；Auth0公开discovery也实际确认issuer identification=true，客户端已据此登记，未猜回调。刷新配置为旋转、最长365.25天、空闲30天；bootstrap首次签发沿用当时期限，ChatGPT新授权按新配置签发。
- 接入审查发现旧MCP仅PRM声明read，工具未声明scope、缺write仅返回普通错误，可能导致ChatGPT无法可靠取得写权限。修复固定PRM公开read/write+header方式、工具_meta.securitySchemes，并在缺写权限时返回isError及mcp/www_authenticate升级挑战，保留只读用户读取能力及原成功响应。真实SDK专项23 passed；完整Python3.12离线pytest为 **886 passed, 2 skipped in165.20s**，diff检查通过。
- 尚待本轮新镜像发布、生产MCP网关/JWKS/主体白名单落地及真实只读连接验证。网页工具再次因Windows helper无法启动，当前定时工具仍仅本地；不以此冒称ChatGPT已连接或云端任务已创建。

### 2026-11-06 生产MCP及网页连接完成，云端创建入口仍缺失

- 业务提交2e28e5b965555ead6ab0fb840acd19fab9e56617经[run42139525969](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/42139525969)完成test/image/deploy，Linux完整888 passed in65.54s。本地此前886 passed/2 skipped，真实SDK专项23 passed；本节后续仅文档更新，不重复业务测试。
- 生产app/worker及独立纯HTTP MCP网关使用同一不可变镜像sha256:f3b4a6094e25b8faa42982240362332e11b9a1ca4b113b37a64998472cbab359，schema6。独立Compose stock-watch-research仅回环8001、UID10001/只读根；环境白名单不含企业微信、DeepSeek、门户或REST令牌。JWKS/单研究主体策略存持久目录，root:10001、目录0750/文件0640。Nginx精确暴露MCP与保护资源发现路径，未增加调度器、宿主机cron或固定部署工具权限。
- 实际执行Auth0真实令牌公网MCP initialize/tools/list/snapshot/status读取及坏令牌拒绝，公开发现200、无认证401、工具scope元数据与调用身份隔离通过。安全结果存data/research/working/auth0-mcp-acceptance.json；三公司仍v2，全库9研究版本/0检查/既有1个dry-run运行3项，未提交新研究或触发消息/模型。初次Nginx reload后的HTTP检查短暂失败，后续独立公开发现与真实JWT请求均通过，不将第一次脚本退出冒称全程成功。
- 操作者已在ChatGPT插件详情看到三个工具，并确认网页@StockWatcher调用research_get_snapshot返回三家公司摘要；此项为操作者实际网页验证。随后明确许可仅StockWatcher自动执行操作，实际update_app_permissions返回app_permission_mode=full_access/status=updated；未修改全局或其他插件权限。
- 当前Codex automation_update创建声明仅local cron/thread heartbeat；另有Sites专属云任务接口，需要已发布Sites项目及正式schedule_request_id，不适用于现有自建站。网页控制通道Windows helper此前无法启动。当前没有通用ChatGPT网页云任务创建入口，不因已获得用户授权而虚构能力或任务回执；云端任务尚未创建，周一至周五05:00 Asia/Shanghai仍为待落实计划。
- 已备CREATE_RESEARCH_CLOUD_TASK.md完整创建消息，持久正文保持三公司、增量/七天更正、十部分研究、真实来源、CAS/幂等/回执/无外部推送，并明确每次运行不得递归创建任务。操作者在已有网页连接的聊天发送即可申请云端创建；仍需取得实际平台任务ID、启用状态、时区与下一次运行时间，再验收首次真实研究保存及无人值守刷新。未声称05:00已会自动运行。
- 网关独立Compose未接入既有CI自动切换，未来业务版本需管理员显式同步网关镜像并验证schema/接口兼容；不能把app/worker发布成功等同网关自动更新。本次两者相同版本已核对。成员/全局配置hash及MONITOR_ENABLED=true保持；研究任务未扩大真实监控或投递授权。

### 2026-11-06 操作者确认网页定时任务创建完成

- 操作者明确回复“已经创建定时任务”。据此把执行计划及当前状态改为“用户确认已创建，待配置/首跑验收”，不再请求创建、不增加本地任务或服务器cron；历史未创建记录保留为当时状态。
- 当前没有收到平台任务ID、启用状态、实际时区/下次运行时间或首跑回执。现有automation_update只有已知ID的view入口，没有网页云任务列表入口；未猜测任务ID，未把用户确认当作助手独立读取平台配置。已请求任务卡的可见配置用于核对既定周一至周五05:00 Asia/Shanghai。
- 尚待首次真实研究提交、逐公司保存/无变化/缺口、报告导出和快照水位的服务器回执。创建完成不等于研究已经更新；不为验证捏造来源或主动执行一次完整研究。本轮仅文档状态同步，不变更业务、生产环境、研究数据或插件权限。
- 操作者随后回复下次为“下周一5点”，按已约定Asia/Shanghai即2026-11-09 05:00，与周一至周五05:00计划一致；这是用户确认的任务时间，平台任务ID、启用状态和实际时区字段仍未独立读取，不再重复索取创建或授权。
- 当前会话实际调用已连接StockWatcher的research_get_snapshot（指定三公司、full=false）成功，isError=false；三家公司均version2，说明研究工具可读，不代表周期任务已执行。此只读调用未提交更新、未发送消息；文档差异检查git diff --check通过，业务代码未改，不重复完整pytest或重部署。

## 2026-11-07 网页在此设备保持登录30天

- 操作者明确要求新增“在此设备保持登录30天”。登录表单增加默认不勾选的原生复选框，保留浏览器密码自动填充标记；未选仍8小时，勾选后Cookie与服务器签名会话均固定30天，访问页面不续期，旧8小时会话继续兼容。
- 服务端仅接受remember=1或缺省，拒绝重复/其他值；签名会话仅认可8小时与30天两个期限。退出CSRF按已验签会话期限签发且绑定该会话，长期登录原页面8小时后仍可退出，过期后拒绝。Secure/HttpOnly/SameSite=Strict、同源、CSRF及失败限流保留，凭证轮换同时使两种旧会话失效。
- 实际Python 3.12.12；`.venv/Scripts/python.exe -m pytest -q tests/test_dashboard_browser_contract.py tests/test_dashboard_views.py`为16 passed；专项auth/api/browser合同为77 passed in 2.53s。完整`.venv/Scripts/python.exe -m pytest -q`为912 passed、2 skipped in 182.18s，两项跳过为本机symlink限制，Linux CI待核。本轮测试全程离线，不调用新闻、模型或微信。独立只读审查未发现阻断问题，git diff --check通过。
- WEB_PORTAL.md同步期限与重新登录启用方式。保留此前未提交的无推送诊断与密码说明记录，仅暂存本功能进度；本功能不修改订阅、监控开关、模型预算、新闻等级或研究权限。已执行`tmp/deploy-current.py baseline`只读记录线上2e28e5b/schema6、配置/环境/研究/结构指纹与队列全空。
- 已`git commit`功能版本f6ce3c68c261468b89f96040f4c6c78f96096a26并`git push origin main`，沿用受限自动发布；workflow42368270789的test/image/deploy全部success。`tmp/github-ops.py test-evidence 128390869998`确认Linux 914 passed in 73.16s，覆盖本机两项symlink跳过；实际镜像离线smoke通过，容器SQLite3.46.1。
- 实际执行`tmp/deploy-current.py verify f6ce3c68c261468b89f96040f4c6c78f96096a26`成功：app/worker均新SHA、healthy、UID10001:10001、根只读，近期错误0；schema6与配置/环境/研究内容/DDL结构指纹均同baseline，监控状态与固定部署入口hash不变。新备份pre-image-20261107T113246407340Z.db为schema6且integrity/config/research/structure核对通过；公开health/ready同新SHA且code0。
- `tmp/verify-remember-login.py self-test`通过后，实际`check f6ce3c68c261468b89f96040f4c6c78f96096a26`生产HTTPS验收通过：默认未勾选、8小时Max-Age28800、30天Max-Age2592000，安全Cookie、原生表单Origin与多标签CSRF、GET不续签、退出清理及总览/股票页匿名隔离全部通过。凭证仅从未跟踪文件在内存使用，不输出或持久化Cookie/完整页面。精确到期由离线可控时钟验证；没有等待实际30天，也未做真实浏览器自动化。
- 旧`tmp/portal-ops.py check`首次在总览链接数>=6断言失败：原load_dashboard/load_stock按当前订阅并集展示和开放股票详情，6家研究档案不等于6只仍在订阅。只修ignored验收工具，从生产只读取得当前公开证券集合/研究元数据，要求总览链接精确匹配，再实际`check f6ce3c68c261468b89f96040f4c6c78f96096a26`成功：5个页面链接=当前并集5，研究证券库6；5个实际股票页200，商业模式/来源/期间标签和37个来源锚校验通过，登录/多标签CSRF/原生Origin/退出清理/匿名隔离/health/ready均通过。未为满足旧断言扩大股票访问范围或修改订阅。最终发布记录以[workflow42368270789](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/42368270789)为准。

## 2026-11-09 云端研究首次运行拒绝与补登记

- 从原云端聊天读取实际报告，材料截止为北京时间 04:56。三家公司拟提交 `INCOMPLETE`，收到 `invalid_payload`。补登记前通过 StockWatcher 快照和只读 SSH 核对，三家 v2 的版本、内容哈希、检查时间和成功水位没有变化。生产库只有 11 月 5 日的模拟验证回执，11 月 9 日原任务无 run/item 入队记录。云端聊天历史只暴露报告，网关未记录请求字段，具体失败字段无法复原。
- 离线复核 `ResearchUpdates.submit` 的字段、类型、编号和时间校验。带 `+08:00` 的编号、`INCOMPLETE` 附 `document:null`、来源条目字段越界、日期缺少时区等均能独立复现同一错误。接口正常接受缺口清晰的 `INCOMPLETE`。将工具外层 `payload`、严格字段和已验证的参数示例写入 `RESEARCH_DAILY_PROMPT.md`。已找到云端任务卡 `Automation_532af7615fa0819195d8f04b69954f17`，桌面控制初始化失败，项目正文修订尚未同步至云端任务。
- 原件核验确认阿里巴巴 11 月 19 日美股开盘前发业绩、北京时间 20:00 召开电话会，v2 尚无具体日程。兆易 10 月末 A/H 股数分别为 670,718,327 和 33,253,100，11 月 3 日另回购 178,800 股 A 股待注销。中芯 11 月 12 日交易时段后公布三季报，11 月 13 日 08:30–09:30 说明会。10 月港股净增 59,731 股，来自期权和股权奖励，A 股月内无变化。补登记后另从 [SEC 月报原件](https://www.sec.gov/Archives/edgar/data/1577552/000110465926122960/tm2629111d1_ex99-1.htm) 核实阿里 10 月普通股 19,901,959,514 股且月内无变化。三家全窗口及经营披露仍有缺口。
- 实际运行 `.venv/Scripts/python.exe -c ...` 以 `sqlite3 :memory:` 校验 ignored `tmp/research-20261109-recovery.json` 的真实三项结构和 04:56 截止。通过 StockWatcher 先查询 `research-20261109-045600-recovery-v1` 得 `run_not_found`，再提交一次得到 `queued`。回查同一编号确认 `dry_run=false`，三家公司均为 `incomplete`、`committed=false`、`exported=false`，旧新版本均为 2 且哈希一致，`covered_through=null`。最终快照确认检查时间写入北京时间 10:49，各家成功水位仍为空。保留 04:56 材料截止和本次真实补记时间。
- 实际 `.venv/Scripts/python.exe -m pytest -q tests/test_research_updates.py tests/test_research_http.py tests/test_research_mcp.py` 为 53 passed。全套 `.venv/Scripts/python.exe -m pytest -q` 为 912 passed、2 skipped in 158.64s，两项跳过为本机符号链接限制。此轮业务代码与部署镜像无改动，既有本地诊断笔记继续保留。

## 2026-11-11 三家公司历史资料补核与研究 v3 发布

- 读取云端任务报告、StockWatcher 摘要及只读生产回执。原编号 `stockwatcher-20261111-045942-asia-shanghai` 已正常入队和处理。阿里传 `UPDATE`，但 `complete=false`、1 个失败来源和 1 项缺口导致结果为 `incomplete`。兆易、中芯直接传 `INCOMPLETE`。三家 v2 的成功水位为空，下次会继续从 v2 起点查。以原任务北京时间 `2026-11-11 04:59:42` 为资料截止，补核发行人公告清单、回看区间中的迟到证据及相关经营披露。
- 兆易取得上证 e 互动 11 月 3 日 17:02 发布的[调研原 DOCX](https://sns.sseinfo.com/resources/images/upload/202611/202611031343046597666206.docx)，13 组问答与历史 PDF 一致。11 月 4 日上交所转发的[翌日披露](https://static.cninfo.com.cn/finalpage/2026-11-04/1225655908.PDF)与 11 月 3 日港交所中文件及公司 IR 件字节一致，11 月 3 日回购 178,800 股计一笔。补充 10 月股本月报、公司 11 月 5 日对存储备货的说明，以及 [安波福合作](https://www.gigadevice.com.cn/about/news-and-event/news/gigadevice-and-aptiv-strategic-partnership-automotive-chips)和 [GD32H7 产品计划](https://www.gigadevice.com/about/news-and-event/news/gd32h7-new-generation)。分 SKU 实际售价、库存库龄等尚未公开的量化值留作研究观察。
- 阿里核对港交所和 EDGAR 在窗口内的 3 件公司申报。用 [SEC 6-K 月报同本](https://www.sec.gov/Archives/edgar/data/1577552/000110465926122960/tm2629111d1_ex99-1.htm)确认 10 月末普通股 19,901,959,514 股、月内无变动，补入 8 月配售及 9 月激励发行的股本参照。补入 11 月 10 日 20:36 的[平头哥拟分拆](https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1110/2026111001061.pdf)、11 月 19 日业绩日程、荷兰云地域和双11合规披露。分拆仍待审批、备案及最终决定，发行条款待定。
- 中芯核对上交所和港交所发行人目录及[10 月股本月报](https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1105/2026110501765.pdf)，A 股不变，港股净增 59,731 股来自期权和股权奖励。核实 [11 月 12 日交易时段后披露 Q3 及次日上午说明会](https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1030/2026103001126_c.pdf)，将日程放入催化模块。另核对联电和台积电 10 月经营数据。中芯 IR 独立页面返回 403，以沪港正式公告覆盖发行人披露。三家沿用截止时已公布财报口径和既有估值能力限制。
- 实际 `.venv/Scripts/python.exe -m pytest -q` 为 912 passed、2 skipped in 160.49s，本机符号链接相关两项跳过。实际 `tmp/rehearse-nov11-history-update.py` 使用生产公开快照及最终提交包在内存库验证旧哈希、三份文档、回执、成功水位和真实 Markdown/JSON 导出。临时文件位于 ignored `tmp/`，业务代码未改。
- 用 StockWatcher 提交 `research-20261111-045942-history-v1`。最终回执与 `tmp/check-nov11-research-receipt.py` 只读核对均确认三家 `completed`，v2 → v3，`committed=true`、`exported=true`。再次读取快照确认 v3 哈希与回执一致，三家 `gaps=[]`，`covered_through` 与 `window_from` 均为 `2026-11-11T04:59:42+08:00`。项目 `RESEARCH_DAILY_PROMPT.md` 补入正式同本回退与待披露日程规则。此次实际更新经生产队列验证，云端下一次定时运行结果尚待观测，云端任务正文未在本轮同步。

## 2026-12-01 云端研究长期停滞与中芯更新失败只读诊断

- 操作者要求检查近期自动任务持续失败。本次读取原云端聊天、StockWatcher 生产摘要与 11/12、11/20、11/24、11/30 回执。三家仍 v3，水位均为 11/11 04:59:42。抽查旧运行是正常处理的 incomplete；11/26、11/27 和 12/1 云端报告未提交，生产最新入队仍为 11/30。不是每轮均发生同一种接口失败。
- 11/30 编号 `stockwatcher-20261130-045837-asia-shanghai` 的中芯 UPDATE 确为 failed / validation_or_backup_failed，其他两家 incomplete，全部 committed/exported=false。实际 `.venv/Scripts/python.exe tmp/check-research-validation.py stockwatcher-20261130-045837-asia-shanghai` 两次只读复验生产已保存项：相同 worker 镜像内只执行纯 `_validate`，以提交和当前时钟均结构有效，但 fundamental=false，唯一原因 latest_financial_period_not_reconciled。financial_review 的 period=2026Q3/source_id=SMQ326CAS、latest_available_checked=true，财务质量指标有匹配项，但该章节没有 fact 引用此来源。既有 v3 fundamental=true，故在备份前触发就绪状态退化保护。公司/as_of匹配，原保存内容一致，database_changes=0；未运行 process_one、备份、导出或重新提交。
- 独立源码复核确认 UPDATE+complete=false 可入队，前置校验成功后仍会转 incomplete、不保存文档。它不是此次 validation_or_backup_failed 的单独原因，却是修复引用后仍阻止发布的第二道条件。未完成检查不会合并为有效基线，失败项不会自动重排，通用错误码也缺具体阶段/字段。不能为发布直接将未完成覆盖改为 true。
- 实际 `.venv/Scripts/python.exe tmp/check-nov11-research-receipt.py stockwatcher-20261125-045941-asia-shanghai` 核实当时报告为 queued 的任务已全部终结为 incomplete，不是长期积压。线上业务 SHA 仍 f6ce3c68c261468b89f96040f4c6c78f96096a26、schema6。当前云端 view 仅显示任务卡，未取得保存正文；本地历史明确11/11当轮修订未同步，但不能据此断言12/1仍未同步。没有 token/执行时限/凭证故障的确证。
- 新增 RESEARCH_UPDATE_DIAGNOSIS_20261201.md 保存分阶段证据、确切字段失配、完整覆盖合同和修复顺序。本次为只读诊断与文档记录，业务代码、生产数据、自动任务、监控配置未修改，没有发送外部消息。未重复完整 pytest，未把历史测试或本次诊断当作未来自动运行已修复；后续仍需实施并验收修复。

## 2026-12-01 研究部分覆盖保存与缺失链接恢复（发布进行中）

- 操作者授权实施修复，明确要求寻找其他可信来源，无法取得原始可信数据时可暂标缺失链接。ResearchUpdates 保持合同1/schema6，允许有实质变化且文档校验通过的 UPDATE 在 coverage 不完整时保存、导出，保留 gaps 和旧成功水位。coverage_anchor 持久化于既有回执JSON，连续部分更新也保留原 window_from；NO_CHANGE 完整覆盖后才推进，INCOMPLETE 仍不保存文档。
- 文档校验、公司/截止错配、基本面就绪状态退化、旧档读取、备份分别返回安全阶段错误码。退化防护继续保留，财务核查关联给出六项布尔诊断；snapshot 增加不含身份、编号或正文的 last_attempt 与明确合同要求。门户显示内容保存与覆盖待补核两个结果。备份不持数据库写事务，冲突/旧截止/校验失败不备份。
- 原11/30提交包已从生产只读恢复到ignored工作目录，canonical hash与原记录一致。重新读取港交所IFRS、巨潮CAS、上证e互动正式原件，补 financial_quality 的 CAS事实引用；另核IFRS p12购建物业厂房设备现金流出和CAS p16年前三季度长期资产现金支出，移除已取得的现金购建缺口。公司IR金融资料页403，完整跨准则逐项调节、股份变动原件尚未闭环，明确用unknown/缺失链接及coverage.gaps保留，未伪造来源或补齐水位。
- 实际 `.venv/Scripts/python.exe tmp/prepare-research-recovery.py`、`tmp/rehearse-research-recovery.py` 验证真实中芯恢复包：fundamental=true、部分coverage可committed/exported、旧窗口与缺失项保留、实际SQLite备份integrity ok、Markdown/JSON导出及幂等通过。此为离线演练，尚未生产提交。实际研究/API/MCP/worker/门户相关专项为97 passed、1 skipped；完整 `.venv/Scripts/python.exe -m pytest -q` 为929 passed、2 skipped in175.62s，两项为本机符号链接限制，Linux CI待核。
- DAILY/CREATE/API三份文档同步逐公司闭环、可信同本回退、缺失链接与财务来源关联、新回执规则。云任务直接update入口仅接受本地任务类型；桌面控制初始化失败。用户随后明确授权向原云端任务聊天发送更新指令，已发送4189字符新版正文，要求仅更新既有工作日05:00任务并回读保存结果，不立即运行研究。平台保存回执仍待核实，未将发出消息视为更新成功。
- 实际 `tmp/deploy-current.py baseline` 捕获生产旧镜像f6ce3c6、schema6、配置/环境/研究/DDL指纹及研究/投递/异步/候选队列全空。独立研究MCP网关需单独同镜像同步，已准备仅改其compose镜像与BUILD_SHA的ignored验收工具，认证验收使用现有StockWatcher连接器。尚待本轮提交、CI发布、网关同步、真实恢复及最终验收；其他既有本地笔记保留。

## 2026-12-01 部分覆盖研究修复已发布与中芯v4恢复

- 业务提交并推送 `216a24c9fe3ab866fe13e55a6358de712f6f457c`，工作流 [46649691894](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/46649691894) 的test/image/deploy均success。Linux job142650232527为931 passed in66.33s，包含本机符号链接跳过项；镜像真实禁网smoke通过，SQLite3.46.1。发布镜像 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:4326dca196d02c52f46b1c4c06dca125019490e92d99daee92669a70d3c1f28e`。
- 实际 `tmp/deploy-current.py verify 216a24c...` 通过：schema6、integrity ok，配置/成员/环境/研究全表/DDL指纹与baseline一致，备份pre-image-20261201T125151114043Z.db为schema6/integrity ok，app/worker健康且同新SHA，公开health/ready同新SHA，研究及其他待处理队列全空。先完成发布验收，再进行有意的研究内容恢复。
- 实际 `tmp/sync-research-gateway-image.py status` 确认网关原为2e28e5b。随后以同完整SHA执行sync，仅更新已核独立compose的image和BUILD_SHA；app/worker/gateway同新镜像与SHA，网关UID/只读根/回环端口/权限、OAuth材料、共享环境、Nginx、固定部署工具及保护数据/结构指纹保持。公开发现正常。通过现有StockWatcher真实认证连接器独立读取新partial_update合同、财务要求和last_attempt，未借用或刷新本地旧JWT。未增加服务权限或调度器。
- 原任务聊天回执确认平台已更新既有Automation_532af7615fa0819195d8f04b69954f17，12/1 20:45:24北京时间保存4189字符正文，回读逐字一致；启用状态、工作日05:00 Asia/Shanghai、原线程/运行环境均保留，未创建重复任务或立即执行研究。主agent已读取该回执；view卡也可见，但原始平台正文由原任务执行者回读验收。
- 补核又找到官方CAS原件p6的同币种CAS/IFRS归母净利润、净资产调节表，以及HKEX11/11与11/12股份披露原件和完整目录。移除对应旧缺口，保留原13来源并新增3份Q3及2份股份原件共18来源。发行人IR页面403、补充经营及行业范围未完整复核的部分以unknown/缺失链接保留。11/30 21:59新文件超历史04:58 cutoff，留待后续核验。最终恢复包修改后再次执行 `tmp/prepare-research-recovery.py`、`tmp/rehearse-research-recovery.py`，文档就绪、真实备份、导出、旧窗口与缺口保留及幂等全部通过。
- 通过StockWatcher先核当前基准hash和恢复run_not_found，再实际提交 `research-20261130-smic-recovery-20261201-v1`。终态completed：中芯v3→v4、committed/exported均true、coverage_complete=false，new_hash=641c909adb74e85f94d7452459369afd9ae4b226c42eeda1a33c7e15960ce261，材料截止11/30 04:58:37。最终快照和 `tmp/check-nov11-research-receipt.py` 只读回执均确认水位/window_from仍11/11 04:59:42、缺口1项、错误空。旧只读helper初次因新回执gaps重复字段报错，修为只输出缺口数后复查通过，未误报生产提交失败。
- 本轮真实恢复中芯，兆易和阿里仍v3且保留各自原检查记录；三家公司共同服务端与新任务要求均已更新。下一轮自动计划尚未发生，不把手工恢复或任务保存当作明早自动运行已成功。未触发新闻扫描、模型或企业微信投递。业务测试已完成，后续仅记录文档，不重复构建镜像。
- 实际门户HTTP `tmp/portal-ops.py check 216a24c9fe3ab866fe13e55a6358de712f6f457c` 与增强 `--smic-recovered` 均exit0。5个当前股票页面精确匹配订阅并集、5研究页62来源锚点、期间标签、登录/多标签CSRF/Origin/退出隔离、health/ready全部通过；增强校验中芯v4/hash/Q3/18来源、已完成/已导出、coverage=false、旧水位、缺口文字与HTML逐字hash、失败来源1全部通过。增强helper首次自设“缺口须有实际URL”前提不成立，已按允许暂缺原件链接的合同改验真实缺口文字和单独的失败来源；未为验收编URL或修改研究。此为真实HTTPS验收，不是浏览器UI操作。提交文档只记录证据，使用skip ci保留已验收业务镜像。

## 2026-12-01 兆易与阿里v4即时更新

- 操作者追加要求两家公司有需要即现在更新。本轮读取两家完整v3生产基线，材料截止固定为北京时间2026-12-01 22:03:05，分别核原件、整合完整文档、独立复核后逐公司提交。此前只恢复了中芯失败包，并不代表另外两家没有实质新增。
- 兆易核港交所中英目录、沪市公告/定期目录、公司中英新闻及上证互动/路演。窗口内三份翌日回购及2026-098进展按沪港同本去重；11/25累计4089200股拟注销未注销，A股已发行670718327保持，现金累计约13.60亿元保留进展公告百元精度。新增11/17发行人官方答复、E53x产品、德赛西威实验室和TrendForce公开容量分化摘要，区分计划与兑现、实际价格与行业观察，保留旧数值情景和估值能力限制。22旧来源及全部旧指标保留，新增至30来源，财务复核仍2026YTD9M/Q326。目录与相关公开范围核验完成，未公开ASP、库龄/成本与完全稀释数据在正文列unknown，不把不存在的新值当取证缺口。
- 阿里核11/19港交所业绩及SEC同本、12/1 19:21公布的FY2027中报、11/23奖励、11/16监管持仓、11/25中通权益申报及BIS原稿。追加新分部及同比重列、GAAP/nonGAAP利润桥、FCF资格支出/总capex区分、季度相加到半年、旧冻结情景与实际对账、回购/授予/市场股数/EPS分母区分，以及境外算力限制风险。18旧来源及旧指标保留，增至24来源；financial_review切为CY2026Q3 / FY2027Q2/ALI_SEP26_RESULTS，同source fact与同period指标关联闭环，fundamental保持true。
- 阿里中报权益变动表与摘要存在待核差异。Python uv默认CA下载失败，没有绕过TLS；改用Windows正常TLS的Invoke-WebRequest下载官方PDF到ignored tmp/pdfs，用pdftoppm实际渲染PDF第52页，root与独立agent均确认印刷F-7、net income行75191/−427/74764，非文字提取错位，与摘要74864尚待发行人解释或更正。未据此擅改季度/半年主表。股数口径桥、中通交易单位/税费、同行行业范围另列具体待核，共4项，允许已核研究先保存。
- 实际 `.venv/Scripts/python.exe tmp/verify-two-company-research-candidates.py tmp/research-20261201-two-company-snapshot.json <candidate>` 对两份真实载荷分别通过内存库v3→v4、真实SQLite备份integrity、真实MD/JSON/index导出、请求与新编号同文幂等、配置/seen/outbox保留、完整/部分覆盖anchor。阿里最后统一利润率舍入（8838/60973=14.49494%，两位14.49），重跑最终载荷后通过。业务代码未改，不重复同日已通过的931项Linux回归或重新部署。
- 两家均先通过StockWatcher刷新CAS并查新run_not_found，再生产提交。兆易 `manual-gigadevice-recovery-20261201-v4` completed，committed/exported=true、v3→4、hash3a0383506f589d900e42287da87c4f881e58bb4d84b8495494f3332c23a0d429，coverage_complete=true/gaps0，water/window_from均推进12/1 22:03:05。阿里 `research-20261201-220305-alibaba-v4` completed，committed/exported=true、v3→4、hash5ce55c321a9494e24092433e358420dc44f4c7c68791fe49c6657989134e16ea，coverage_complete=false/gaps4，材料截止12/1 22:03:05，water/window_from保留11/11 04:59:42。最终三家公司快照均v4，中芯仍保持此前已验收版本。两条只读数据库回执与插件最终快照一致。
- 实际 `.venv/Scripts/python.exe tmp/portal-ops.py check 216a24c9fe3ab866fe13e55a6358de712f6f457c --two-recovered` 唯一一次增强HTTPS验收exit0：5个股票页精确匹配当前订阅并集、5研究页76来源锚点，新增两家v4/精确hash/财务期间/30和24来源、完成导出、覆盖状态、缺口原文与water逐项一致；登录/多标签CSRF/Origin/退出隔离/period label/health/ready全部通过。本轮未重新跑SMIC专项，但其常规页面仍覆盖。没有实际浏览器UI操作或触发外部消息；仅研究数据和文档更新，监控/配置/调度/业务镜像保持。

## 2026-12-02 两家公司研究与备份空间修复

- 操作者追加要求立即更新片仔癀和生益科技。只读生产完整快照确认两家均v1，材料截止统一为北京时间2026-12-02 08:28:37。两家不在云端三公司写入白名单，沿用既有六公司ResearchStore手工维护路径准备备份、CAS与导出；不扩大OAuth白名单或伪造云端运行回执。
- 同时发现12/2阿里云任务真实终态为backup_failed、committed/exported均false；旧v4保持。服务器数据库514105344字节，剩余约172339200字节，连完整一致SQLite快照也无法容纳；备份目录权限及容器UID正常。此为已证实的容量阻断，未以新闻、取证或payload猜测替代诊断。
- 准备受限两目录的25份旧备份无损归档计划，保留每目录最新两份raw，预计原2425520128字节压为762217090字节、释放1663303038字节。源SQLite完整性、源stat、SHA256、gzip解压SHA、文件落盘与原子无覆盖发布均核对后才移除对应raw。第一次执行被自动审批拒绝，未创建进程；操作者明确授权“允许，校验压缩副本后移除对应原件”后才执行同一已审计划，归档最终结果待核。
- 新worker研究备份仍先建立完整一致SQLite快照，并核完整性；随后私有gzip压缩、流式解压比对SHA256，通过后发布并fsync，再清理本次raw中间文件。失败不进入研究写事务，不删除历史备份。新增压缩失败、回读不符、调用方事务及目录落盘次序用例，真实队列重试验证改为从压缩备份恢复核对。独立审查未发现阻断问题。
- 实际Python3.12.12完整 `.venv/Scripts/python.exe -m pytest`：933 passed、2 skipped in161.60s；两项为本机symlink限制，Linux CI待核。测试全离线，未调用新闻、模型、企业微信或服务器。生产发布、两家公司新版本、持久手工回执与门户验收尚待完成；原有未提交笔记保留。

## 2026-12-02 两家公司v2发布验收

- 在操作者明确授权后，实际执行 `tmp/archive-research-backups.py apply tmp/research-backup-archive-plan-20261202-1536MiB.json`，25/25归档成功，原2425520128字节压为762217090字节，逐份SQLite完整性、解压SHA256、属主权限和落盘校验通过；归档后free1835536384字节，原4份最新raw保留。最大单份513449984字节，完整性13.501s、gzip/回读/发布18.286s，最大压缩临时172923721字节。没有重复执行或扩大删除范围。
- 业务提交 `80d76cc96f11695b66a86e214ea4de9d5a91aab4` 已推送并发布，工作流 [46783311325](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/46783311325) test/image/deploy均success；Linux job143126798906为935 passed in50.98s，包含本机跳过项。实际容器SQLite3.46.1，生产镜像 `ghcr.io/qinyinxiaoyun/stockwatcher@sha256:06708a5fc779cb7ba5629cb3ce342d0c1115116d21a9460864c8eaaf6ef29632`。实际 `tmp/deploy-current.py baseline`、`verify 80d76cc...` 确认schema6/integrity、配置/成员/环境/研究全表/DDL保护指纹一致，app/worker健康，自动pre-image备份可核。随后 `tmp/sync-research-gateway-image.py sync 80d76cc...` 同步网关；真实认证StockWatcher快照读取成功，三公司白名单及原v4/hash不变，未扩大权限。
- 片仔癀补读交易所三季报原件、经营数据、半年报及年度历史数字，来源2增至10，新增利润/扣非/少数股东、库存与应收、采购付款与现金流桥；Q3利润下滑和现金改善分别解释，不把采购减少形成的现金释放当需求改善。补核治理代行、京东合作和海外渠道的实际阶段，商业合作与首单不当成熟收入。最新财务核验2026YTD9M/PZH_Q326，基础研究false转true，收益预测能力仍关闭。保留旧来源ID与旧指标，仅校正S2跨公司定位。完整公告分页、年度问询及离任原件、同行行业窗口、集团投资桥四项缺口明确保留，缺少的原件链接不编造。
- 生益补核官方窗口目录中的15份公告及历史财报，来源2增至15、67项指标（原11项逐dict保留）。补齐H1/9M/Q3毛利与现金桥、少数股东与融资、应收库存及供应商信用，区分原料成本传导、高端结构和子公司PCB贡献；回购是持股/激励用途，未当即时注销。明确本公司26SYKEB交换生益电子股票与广新26GXKEB1交换既有生益科技股票的主体差异。12/3说明会、12/16股东会在cutoff时仍为计划。旧数值情景冻结，不以已知Q3结果重新制造事前预测。最新财务核验2026-01/09/S1，基础研究保持true；未公开的分规格售价、产能利用率及Q4实际仍列未知，不当窗口取证缺口。
- 实际 `tmp/manual-research-maintenance.py check` 在临时私有DB完成两家v1→v2、真实gzip备份恢复/integrity、旧历史/来源/指标/情景保留、MD/JSON/index导出、两次执行幂等、手工收据及空MCP队列验收。临时helper最初的Windows POSIX权限断言与连接未关闭导致的本地清理问题已修正，仅check模式适配Windows，生产Linux的0600约束不降。正式维护固定两cid/证券/内容hash、短事务CAS及authorizer禁止非研究写/历史改删，备份在事务外；不伪造MCP run/item。
- 实际 `tmp/manual-research-maintenance.py apply 80d76cc...` 在worker内成功，持久收据 `/data/research/manual-updates/manual-research-6faacde49a4251d7d6e8be95.json` 为completed、committed/exported均true；新备份 `/data/research/backups/ompnfz8a.sqlite.gz` 为182478746字节，写事务0.5267秒。片仔癀v1→2、hash9fec6f0915b926e290d7682ceb0af5b74b214d614944f5a7517de16573da5564，coverage=false/gaps4/nullwater/旧anchor11月3日保留；生益v1→2、hash2dfd6bdba62d09c1f67ef32dfc877bfb6ba5ecfb892214c072f7e1cdfec5b48e，coverage=true/gaps0/water推进2026-12-02 08:28:37+08:00。真实checks两行与手工收据共同记录覆盖结果，未制造自动任务完成状态。再次执行同apply只验既有收据、实际导出JSON与checks，idempotent_existing_receipt=true、无新增版本/备份。
- 实际 `tmp/portal-ops.py check 80d76cc... --pzh-sy-updated` 通过：5个当前股票页、97来源锚点，两家v2/精确文档hash/财务就绪及期间/关键财务与风险正文/全部来源/真实手工水位及缺口显示均一致，登录/多标签CSRF/Origin/退出隔离/health/ready通过；未做真实浏览器UI操作。最后 `tmp/verify-dec2-research-state.py` 只读验schema6/integrity、配置/成员/环境/DDL不变、旧v1原hash及另三家v4保留，研究baseline15→17/checks3→5，而runs20/items52不变，收据和备份0600。
- 本次材料截止固定早间08:28:37，实际写入时间单独记录，不把下午执行时间冒充新增资料截止。没有修改定时任务范围、触发新闻扫描/模型/企业微信或启用新的监控。最终剩余1041088512字节（约0.97GiB）；压缩减少每次备份占用，但尚无自动过期清理策略，不能据本次成功声称长期容量已解决或下一轮定时运行已经验证。原有未提交诊断笔记继续保留。

## 2026-12-02 存储容量与自动清理只读盘点

- 操作者询问当前各类存储占用和自动过期/清理规则。北京时间17:13–17:18实际运行 ignored `tmp/audit-live-storage.py capacity`、`rules`、`database`、`details`、`retention`；通过既有严格主机校验SSH只读取得statvfs/du、Docker日志配置和空间汇总、systemd/cron/logrotate/journald配置、SQLite dbstat及过期边界。原始结果分别保存在ignored `tmp/storage-audit-20261202-*.json`。不读取消息、环境凭证或日志正文，不执行删除、压缩、VACUUM、prune或服务修改。
- 主分区ext4共24566587392字节（22.88GiB），已用22399762432字节（20.86GiB），业务可用1041080320字节（0.97GiB），另1125744640字节（1.05GiB）为文件系统预留，df显示96%。数据目录与系统共用此分区，inode使用约4%而非inode耗尽。RAM1005805568字节、available455598080字节；swap文件实际占盘2516586496字节（2.34GiB），当前使用461111296字节。
- 互不包含的大项：StockWatcher持久数据4814118912字节（4.48GiB），/usr4474650624字节（4.17GiB），VSCode远程组件3572596736字节（3.33GiB），Rust工具链1263706112字节（1.18GiB），/var/log2649489408字节（2.47GiB，其中journal2458013696字节/2.29GiB），Docker目录1086918656字节（1.01GiB）。Docker 15镜像/1活动镜像/3运行容器，工具标记887.4MB镜像可回收，未据此认定可全部删除。未核个人开发工具当前用途。
- StockWatcher内部：普通备份1538215936字节（约1.43GiB）、研究备份约1.52GiB，两处合计约2.95GiB、31份SQLite备份（5raw/26gzip）；release-checks旧演练副本1104125952字节（1.03GiB，多为11/3–11/5）；主SQLite542068736字节（516.96MiB）。研究导出约1MiB且固定文件名覆盖，不是主要大项。备份包含整个库，不仅是研究表；新研究gzip备份182478746字节，建快照与压缩共存峰值约691MiB，此时0.97GiB余量仅能支持少量连续新增备份。
- SQLite schema6/journal_mode=delete/auto_vacuum=0/freelist_count=0。新闻观察表quality_article_observations170612行、441528320字节（421.07MiB/数据库81.45%），质量判断168956行、40816640字节（38.93MiB），观察索引16670720字节（15.90MiB）。研究基线17行仅819200字节（0.78MiB）。源码quality.py545–548每次抓取都追加标题/summary，即使规范文章未新增；观察170612次仅4493个article/revision组合，说明抓取历史重复存储是主要数据库占用，研究文档不是主因。
- 当前容器实际均json-file/5m×3（每容器约15MiB上限），实际三容器日志合计约227KiB；不是开发compose的10m配置。宿主logrotate.timer生效，Nginx每日轮转保留14份并压缩，其他系统日志按各自配置。journald只显式Storage=auto，安装版本systemd245的本机手册说明默认MaxUse为文件系统10%且封顶4G，KeepFree默认15%且封顶4G；MaxRetentionSec默认0，无按天删除上限。其他程序占满空间时不能期望journald立即回收已有全部日志。tmpfiles每天运行，但/tmp年龄字段为“-”，不是统一按天清理；容器/tmp是32MiB tmpfs，重建释放。
- 已部署subscription_scan.py SHA256与本地相同、监控保持原enabled=true。源码833–843确有15天评估/正文/分析缓存/旧去重/analysis-context清理，30天观察/判断/过滤审计清理；触发依附工作日09:00–15:00每5分钟扫描末尾，异常提前退出/监控关闭/非扫描时段不独立执行。最近成功扫描为北京时间15:00。15天表及30天policy_audit实际没有早于此轮cutoff的行，但observations与decisions各有15829行早于真实30天截止。
- 已用纯内存SQLite复现具体时区偏差：monitor._iso将30天cutoff规范为2026-11-02T07:00:01+00:00，而quality._iso保留+08:00，存储的2026-11-02T09:00:20.887331+08:00按文本比较不会删除，julianday规范比较应删除。该偏差会延后部分真实过期记录回收，尚未修改业务代码。即使DELETE成功也通常只供库内页复用，当前没有周期VACUUM/增量回收。
- 普通新闻2小时、晨报09:15、合格重大披露最长24小时仅控制通知资格；worker将候选标记expired不物理删记录。研究备份/发布前备份/手工收据/演练副本/旧镜像和发布目录无已安装的按天/份数/容量保留任务；此前“25份归档、每目录留两份raw”仅一次性授权操作。研究版本、模型用量、收发记录、通知账本及不少事件/修订历史表也无统一年龄清理。系统定时器和cron未见项目备份、镜像或数据库回收任务。
- 本次仅诊断并记录，无业务代码、生产配置、研究内容或监控改变；未重跑无关pytest，现有业务镜像80d76cc的935项Linux回归仍是对应代码的既有验证。后续如需清理须区分演练副本、回滚备份、日志与开发工具用途，不能把Docker标记可回收或旧时间戳直接当可删授权。原有未提交笔记保留。

## 2026-12-02 系统增长、Swap与历史新闻用途复核

- 操作者追问/usr、VSCode增长来源、系统日志/Swap内容及限额、备份为何大于现库、新闻能否分析后删除。实际运行只读 `tmp/audit-live-storage.py footprint`，结果保存ignored `tmp/storage-audit-20261202-footprint.json`；核/usr目录、apt历史的日期及包名（不输出Commandline/操作者/凭证）、VSCode各版本大小和日期、swap文件元数据与进程汇总、journald最近2万条的单位/时间/级别聚合，不输出日志正文。两名独立agent只读追踪部署史及新闻复用路径；未执行实际清理或缩容。
- /usr实物大项包括共享库750432256字节、固件747261952字节、内核模块615522304字节、LLVM253898752字节、内核头文件276144128字节、Docker插件169947136字节。apt确有10/21 13:46安装apt-transport-https、13:47以Docker CE/containerd.io/buildx/compose等替换原docker.io/containerd/runc，以及10/22安装tree；11/25有少量发行版元数据包更新。故宿主组件在部署期间确有变动，不能仅据repo无apt脚本推断无变动；但无部署前/usr分项基线、无旧新Docker实际文件大小对照，不能将4.17GiB或具体净增量全部归于本服务。dpkg残留配置包的Installed-Size不等于当前实物占用，不据未筛状态的包表推断仍装了多套旧内核。
- VSCode cli/servers确有5套Stable哈希目录，总3536924672字节；各687542272–727572480字节，目录mtime分别11/6、11/10、11/11、11/18、11/25，属于多版本远程服务端累积，而extensions目录仅约8KiB。目录mtime不是经审计的安装时间，进程exe未匹配这些版本也不足以证明都可删。StockWatcher在Docker镜像内安装Python依赖，当前镜像由GitHub构建、宿主只pull；镜像内部/usr与宿主/usr分开计入Docker层。首次部署10/21只记录磁盘余6.2GB，没有/usr/VSCode细项。
- swapfile大小2516582400字节，mtime/ctime均2023-11-21，首次部署进度明确原swap不变，未见本服务扩容记录。此次使用473694208字节（约452MiB）；进程VmSwap最大为mysqld366620672字节（约350MiB），gunicorn等仅小部分。Swap存放换出的运行时内存页，不是新闻/研究归档，现有2.34GiB就是固定文件容量上限。可缩文件但须迁移在用页并核实际峰值；本机仅约1GiBRAM，不能把空闲Swap视作可无代价删除的缓存。尚未决定或执行缩容，MySQL是原机既有服务，用途未审完。
- 最近2万条journal元数据样本涵盖UTC12/1 19:55至12/2 09:37，其中ssh.service17355条（86.8%）、trojan-go585条、cloud-init-hotplugd580条、docker45条，其余内核/网络/登录/cron等；此为近期条数抽样，不代表全2.29GiB历史字节分布，也不能据此判断SSH记录内容或攻击。可以把journal设计限额改为512MiB与最长14天并轮转回收旧归档，约释放1.8GiB为量级估计而非已执行收益；实际活动日志粒度需遵守systemd限制。此处仅建议，保留时间未获新决策，未删日志。
- 备份比现库大是31份历史整库副本累计：部署、部分配置/凭证维护、研究导入、每个实际有变化的研究UPDATE各曾备份，全库包括新闻观察、状态及任务等，不仅研究文档。10/21至12/2约42天，多次发布/研究/验收足以累积；其中25份已压缩、历史库大小不同，不能按31×当前517MiB估算。备份缺少轮换与容量上限属于现有策略缺口，不是新闻/研究本身必须占到2.95GiB。
- 源码analyzer.py261/355、subscription_scan.py162/576与research_context.py89确认，新模型分析输入是当前新闻（summary最多8000字符）、相关研究摘录（上限16KB）及同事件事实变化，不会把全部历史文章拼到prompt。历史正文/规范修订可用于确认更正与避免旧摘录覆盖新事实；最近24小时候选池补处理预算延迟/失败/其他成员或目标，15天分析缓存节省重复token，事件事实和notification_acceptances防重复投递。不能把“某次已分析”视为所有消费者已完成。
- 最大observations表主要是每次抓取重复保存标题与summary，运行时仅quality.py412在旧库缺少quality_article_revisions代表时回退读取；quality_decisions在业务代码中无后续SELECT，只追加与30天删除。这两类可以在补齐代表、保护待处理及修订证据后，按正文哈希共用内容/聚合次数/保留状态变化，大幅缩减。4493个article/revision组合不等于4493份逐字相同原文，不能据此承诺删除97%。建议完整抓取明细只短期保留、保留唯一正文/有效修订、现0.5MiB分析缓存及精简事件/发送指纹、0.78MiB研究历史；具体保留窗口与迁移尚未实施。
- 同时查阅Microsoft Remote SSH官方说明、systemd journald/journalctl官方手册及Linux/util-linux/RedHat Swap文档，确认远程端安装机制、按容量/时间限日志、只回收已归档日志、Swap重建/缩减原理；不以新版本文档默认替换已核systemd245的实际服务器配置。本轮仅解释和方案边界，不变更生产数据/服务，不重复业务pytest；原有未提交笔记保留。

## 2026-12-02 四项存储策略实施

- 操作者明确要求数据库备份全局仅最近一份、相同新闻不再每轮复制全文、系统journal512M/14天、VSCode只留当前版；随后要求完成后优化股票概览HTML并授权项目内继续修改。按顺序先完成存储实施及验证，页面工作另记后续阶段；保留既有本地未提交诊断笔记，不擅动Swap、Rust或其他服务用途。
- 通用backups模块以同一跨进程锁、唯一managed archive与原子latest.json指针，统一部署及研究更新的恢复点。SQLite一致快照/integrity、gzip回读SHA、文件与目录fsync完成后才退休旧受管文件；指针中断与受管孤儿可恢复，未知legacy路径不自动扫删。发布使用临时worker容器，不在app中执行后台备份；首次历史副本由已冻结40个具体SQLite路径清单归并，实际删除待正式迁移及新恢复点验收后执行。
- schema7将观察元数据与逐字title/summary正文分离，新增quality_article_contents/quality_observation_records，原quality_article_observations为保留13列的只读兼容视图。按128行分页迁移，原观察ID、sqlite_sequence高水位、来源、时间与正文/更正全部保留；真实不同摘录不按revision粗并。新增哈希碰撞保护、迁移失败回滚/重入、旧代表回退及孤立内容GC测试。15/30天清理统一按实际时刻比较，修复+08/UTC文本偏差，不删除研究或发送账本。
- 实际只读 `tmp/deploy-current.py baseline` 捕获schema6/80d76cc、原配置/成员/环境/研究/结构保护指纹，研究/投递/管理/候选队列均空。实际 `tmp/verify-storage-data.py capture` 流式记录59张原表和170612条新闻完整字段SHA，仅规范化schema标记、排除worker心跳，未输出敏感行。后续正式库将逐项复核，而非只验行数。
- 实际 `tmp/storage-release-ops.py rehearse 80d76cc...` 在当前生产镜像运行时挂载候选代码、禁网/只读根/UID10001/192MiB容器，以临时生产克隆演练schema6→7、重入、VACUUM及新备份恢复。170612条观察原字段SHA一致、唯一正文4505份、所有其他表SHA不变、FK/integrity通过；迁移后634519552字节整理至171851776字节，gzip42963266字节，恢复后全表SHA同；耗时77.035秒、RSS峰35820KiB，临时克隆finally清理。新备份API不新增远程依赖。
- journal已实际 `tmp/host-storage-maintenance.py apply-journal`：原子安装唯一受限dropin，核有效512M/32M/14day，restart/rotate/vacuum后service active；占用2458001408→503349248字节，释放1954652160字节。VSCode在活跃CLI同commit源码确认native KEEP_LRU固定5且无可设为1的选项，因此新增独立缓存维护unit/timer，保持唯一股票worker与原监控权限。保留native LRU首个有效server1.148.0/661626…及launcher；4个旧版无活动引用，预计释放2809344000字节。持久退休清单/隔离目录覆盖半删与重启恢复，同commit新旧路径引用单独辨识，设置/extensions不动；正式安装清理尚待Linux测试通过。
- 已受控 `tmp/storage-release-ops.py install-script 80d76cc...` 更新root-owned固定部署脚本，旧SHA256928f1fc…→abfc0d3…，仅备份分支改用共用模块/worker，权限与部署gate授权保持。原研究备份/迁移备份目录尚未删，原有效基线保持。独立只读审查覆盖备份原子性、schema7语义及VSCode中断恢复；阶段验证结果和正式发布回执待下段补齐。
- 实际最终完整 `.venv/Scripts/python.exe -m pytest` 为973 passed、10 skipped in161.21s；10项均Windows符号链接或Linux descriptor-safe删除/中断恢复语义，由Linux CI继续验证。早期并行编辑收集快照的旧失败未作为最终结果；root新增same-commit当前/退休进程引用测试后修正Windows测试路径模型（生产POSIX逻辑不变），重新全套通过。代码已冻结，尚待CI发布、VSCode正式安装、生产compact/单副本归并及最终门户验收。

## 2026-12-03 存储策略发布验收

- 存储提交774c5193dd3661261a8f259a9a57ecd6926032ba已推送并发布；工作流46900899937的test/image/deploy全部success，Linux实际983 passed in73.48s，包含Windows跳过用例。真实镜像SQLite3.46.1，摘要00baeb39f52503f7e4c00a2942fb74695580a40fa19e661c241f6f0cde933ec4，app/worker/research-gateway已统一该提交，均健康、UID10001、只读根；监控开关、环境、白名单及权限保持。
- 实际 `tmp/storage-release-ops.py finalize 774c519...` 持有部署锁完成生产schema7核验、VACUUM、可恢复备份及冻结历史路径归并，耗时28.282秒、RSS峰28084KiB。迁移原170612条观察完整13字段逐项SHA一致，4505份唯一正文；其余业务表、配置、研究及结构保护核对通过。库由634519552整理至171851776字节，恢复gzip后全表SHA/FK/integrity通过；之后正常扫描增长并非迁移丢失或重新复制全文。
- 正式新恢复点验收后才删除冻结的40份旧SQLite副本（31备份、9演练），释放4264042496个已分配字节；保留迁移证据、旧代码和ZIP。全局latest.json只指向1份受管备份，部署与研究共用；本次没有扩展手工导出路径的自动删除范围。
- 实际 `tmp/host-storage-maintenance.py apply-vscode` 安装受限独立服务/五分钟timer并移除4个旧版，释放2809344000字节，保留当时当前版、launcher、设置及extensions。12/3再次核验已随原生升级自动仅保留Stable-fd90a6deb021003d28f232fd2199a70348aa3d28，timer active、服务成功，证明后续升级仍执行仅当前版规则。journal已限制512MiB/14天，本次约480MiB，既有轮转成功；Swap及其他服务未改。
- 实际 `tmp/release-v7-status.py 774c519...` 于北京时间12/3 10:24复核：库174698496字节、唯一gzip备份42988446字节，压缩SHA/解压SHA/SQLite头及schema7均通过，磁盘可用10347745280字节（约9.64GiB）。public health/ready正常。实际 `tmp/portal-ops.py check 774c519... --pzh-sy-updated` 验证5只订阅股票、6研究证券、99来源锚点及登录/CSRF/Origin/退出，真实认证StockWatcher快照可读；未触发真实消息或模型请求。
- 宿主旧SQLite对新增julianday表达式索引产生的integrity误报已通过运行时差异定位：宿主只作只读普通SELECT统计，正式完整性/恢复/全表SHA全部在部署的SQLite3.46.1容器运行。实际 `tmp/verify-storage-data.py verify` 修正为容器内核验后通过；未删索引或放宽数据库检查。执行回执存于ignored tmp/storage-release-finalize-20261202.json及tmp/storage-final-status-20261202.json。

## 2026-12-03 股票概览页面优化

- 概览改为墨青导航、暖白主区及四项全量统计，股票研究前置，成员订阅默认折叠、搜索时展开。卡片直接展示研究版本、有效关注人数、财务期间、材料截止、来源数和研究入口；资料缺口可原生展开。保持同源外链CSS，无新脚本、字体或行情依赖。
- 基本面可参考与资料覆盖分开：gaps存在或coverage_complete=false明确待补核，未知覆盖不由空gaps推断完成；只有显式true且无gaps标为本次窗口已核验。全局统计与搜索结果数量区分，基础研究待完善明确为未列入可参考的股票。停用成员及暂停/未启用关注不计有效人数；方向both/positive/negative与推送all/important/none按真实枚举展示。
- 独立只读审查通过。实际专项 `.venv/Scripts/python.exe -m pytest tests/test_dashboard_views.py tests/test_dashboard_data.py tests/test_dashboard_api.py tests/test_dashboard_browser_contract.py tests/test_dashboard_auth.py` 为103 passed；覆盖未知/部分/完整资料、转义、真实枚举、全量搜索口径、成员停用及有效关注。完整测试首次工具执行通道中断且未取得最终回执，未冒称通过；实际重跑 `.venv/Scripts/python.exe -m pytest -q` 为979 passed、10 skipped in195.68s，跳过项由Linux CI继续核验。退出状态与测试摘要存ignored tmp/overview-pytest-20261203-result.json和log。
- 使用本机Edge158/Playwright对纯本地公开公司与模拟成员fixture实际渲染1440/1024/768/390/320px，概览无横向溢出、无运行错误；搜索、空态、资料展开和成员折叠通过，root查看了桌面/平板/手机和登录截图。发布前另用真实HTTPS浏览器完成旧版登录、两尺寸概览、搜索、空态、研究导航和退出基准；未持久化登录cookie或输出凭证。
- 实际 `tmp/overview-release-check.py capture` 在生产容器SQLite3.46.1捕获schema7配置/成员/研究全表及DDL/环境保护指纹，integrity/FK通过。新页面仅改views与展示测试，未修改研究数据、监控配置、权限或调度；正式发布后继续核对保护指纹、单备份与线上浏览器效果。

## 2026-12-03 股票概览发布验收

- 概览提交dc1c638f133f65ba49c3a583ca58e3da8570b575已推送并部署，工作流[47068659910](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/47068659910) test/image/deploy全部success，Linux实际989 passed in51.14s。生产镜像摘要1d8e6d4a9687a8abceabbe5add392682fc0d84bf918f503092dbb68b2a82f078，SQLite3.46.1；app/worker健康，同步research-gateway后同镜像同提交，网关只读根、UID10001、compose权限和白名单保持。
- 实际 `tmp/overview-release-check.py verify dc1c638...` 与发布前schema7保护指纹完全一致，配置/成员/研究全表、DDL、环境无变化，容器内integrity/FK通过。实际已认证StockWatcher research_get_snapshot(full=false)成功，contract_version1、原3家公司白名单可读；未创建研究更新或触发真实消息、新闻或模型请求。
- 实际 `tmp/portal-ops.py check dc1c638...` 核对当前订阅并集5只股票、6研究证券、5详情/99来源锚点、period标签、未登录隔离、多标签CSRF、原生Origin、退出和health/ready全部通过。本次不重跑各公司的专项更新核验，不能把对应false字段误读为新版研究提交失败；完整研究保护指纹已独立核对。
- 实际 `node tmp/check-live-overview.cjs after` 使用Edge158.0.4370.45完成真实HTTPS登录、1440/390px概览、成员折叠/缺口展开、搜索、空结果、研究导航、390px详情与原生退出，均通过且无横向溢出/页面运行错误。root实际查看线上桌面/手机概览及详情截图，正文状态与已保存记录一致；仅保存ignored截图，不持久化cookie或打印凭证。
- 实际 `tmp/release-v7-status.py dc1c638...` 于北京时间16:52验收：主库174698496字节，单份最新gzip备份37698467字节（约36MiB），双SHA/SQLite头/schema7通过；部署前旧恢复点已轮换、没有累积第二份。磁盘可用10286182400字节（约9.58GiB），VSCode仅Stable-fd90a6deb021003d28f232fd2199a70348aa3d28且维护timer active，journal512MiB/14天策略保持；监控和原环境开关未改。全部授权变更已完成，无待执行生产步骤。

## 2026-12-29 三家公司增量更新修复

- 对照云端任务历史、逐日报告及生产只读台账。12 月 21–25 日和 28 日六轮在平台显示 completed，历时约 28、9、29、33、25、32 秒，服务器没有本轮新增请求。不能把这些未提交归为数据库拒绝，也没有证据指向硬性超时或额度耗尽。29 日原任务已提交三项，兆易创新 v6→v7 保存导出成功，阿里巴巴 v7 和中芯国际 v6 记录未完成检查。12 月 2 日的备份错误与本次无提交分开处理。
- 实际执行 `.venv/Scripts/python.exe tmp/dec28-audit.py capture`，生产 schema 7 完整性、外键及旧版导出匹配通过。经授权的研究连接读取三家摘要和逐家全文，旧合同要求每次 UPDATE 重传全文，旧任务还要求按覆盖时间串行查完整基线、检索、提交并等导出。三份当前文档共约 20.8 万字符。该流程增加了处理负担，平台没有提供提前停止的内部原因。
- 添加受限证据增量、简短快照及同身份回执恢复。服务端以固定旧版本合并后执行完整校验，保留备份、乐观锁、幂等、导出及独立覆盖水位。未修改权限、监控、数据结构或投递。任务正文改为核验单家公司后立即提交，再集中跟踪回执，指定可信同本回退和缺失链接。
- 实际执行 `.venv/Scripts/python.exe -m pytest -q tests/test_research_updates.py tests/test_research_update_worker.py tests/test_research_http.py tests/test_research_mcp.py` 为 95 passed、1 skipped。完整 `.venv/Scripts/python.exe -m pytest -q` 为 993 passed、10 skipped，耗时 187 秒，跳过项涉及 Linux 行为或本机不允许的符号链接。发布、任务原位更新、生产三份材料的保存导出和下次定时运行另行验收。

## 2026-12-29 三家公司更新发布及分析输入核验

- 已推送 `714b10d9ef434f8cbb712839cd7a9031fe62f38b`。[发布工作流](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/52430585012) 的 Linux 测试为 1003 passed，镜像和部署成功。执行 `tmp/sync-research-gateway-image.py sync 714b10d…` 和 `tmp/dec28-audit.py release 714b10d…`，三进程健康，发布未改变研究、配置、权限、DDL 或环境。已认证的研究快照可读到摘要增量合同和本身份运行编号。
- 直接修改并回读既有云端任务正文，4189 字符缩至 1670 字符，逐字比对通过。任务 ID、模型、环境、时区及工作日 05:00 计划均保持不变。下次实跑另验，未新增调度。
- `.venv/Scripts/python.exe tmp/dec29-rehearse.py` 对照生产三份公开快照在独立临时数据库重放，校验备份轮换、重复请求、原始十章、假设与监控映射、财报、JSON 和 Markdown 导出。核对 Markdown 时已按实际转义格式检查证据编号、URL 和题名。原快照与摘要紧凑 JSON 分别为 294970 和 14460 字节。三份增量请求合计 26051 字节，合并后文档共 307934 字节。
- 通过原研究连接逐家调用 `research_submit_update` 和 `research_get_run_status`。北京时间 10:26 三家依次 completed，committed 和 exported 均为 true，增量、合并后全文、回执及网页一致。兆易创新 v7→v8，`research-20261229-020726-gigadevice-verified-v1`，44 份来源。阿里巴巴 v7→v8，`research-20261229-021548-alibaba-verified-v1`，37 份来源。中芯国际 v6→v7，`research-20261229-021548-smic-verified-v1`，26 份来源。
- 兆易区分新增公司回购与朱一明的同一增持计划，加入 GD32 开发平台及存储渠道反证。阿里核对三份委员会章程、SEC 中报同本、ADS 比例与交易总价、云业务和监管，保留中报两表差异。中芯核对 11 月末同本及两份 12 月港交所原件，补充同业和监管。已核实的历史缺口按项移除。完整行业及监管覆盖和部分原始链接仍待核，三份 coverage_complete 均为 false，完整水位仍为 12 月 1 日及 11 月 11 日。没有把新增文档等同于全窗口核验完成。
- 实测 `tmp/dec28-audit.py after 714b10d…`、`tmp/release-v7-status.py 714b10d…`、`tmp/portal-ops.py check 714b10d… --dec29`。历史版本完整、导出逐份匹配、三份均具备基础研究能力、无待处理项、完整性和外键正常，单一压缩备份及两次哈希校验通过。HTTPS 登录后 5 个详情页共 132 个证据锚点，三家公司新版本、全部 20 个新增来源、28 条陈述及缺口在网页逐项核验通过。
- 使用 `tmp/dec29-context-check.py detail` 在离线副本模拟 9 个相关主题的入库前后新闻。原路径版本选择正确，但固定四章、同分偏向旧记录，9 个主题无一选到本轮新增来源。修正后 9 个主题均在实际分析提示词中选到对应证据，原时点新闻均保留旧版，紧凑 JSON 为 9432–15449 字节。只测输入，未调用真实模型或向用户投递。未改变新闻采集、等级、投递、预算或权限。
- 相关回归 `.venv/Scripts/python.exe -m pytest -q tests/test_research_analysis.py tests/test_research_updates.py tests/test_research_update_worker.py tests/test_research_mcp.py tests/test_research_http.py` 为 129 passed、1 skipped。
- 完整离线回归 `.venv/Scripts/python.exe -m pytest -q` 为 1006 passed、10 skipped，耗时 184.09 秒。Linux 及线上摘录验收另记。

## 2026-12-29 摘录发布和历史章程补核

- 摘录修复已推送至 `d61517118ce3b6dce828ad30b03252a0bc821e83`。[发布工作流](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/52465443344) 测试、镜像和部署均成功，Linux 实际 1017 passed in 90.44s。执行 `tmp/sync-research-gateway-image.py sync d615171…`、`tmp/dec28-audit.py context d615171…`，三个进程健康且使用同一镜像，完整研究、表结构、环境和用户配置与上次研究提交后比对一致。首次重新验收网页时遇到 URLError，重试通过。
- 找到港交所 2024 年 8 月 28 日三份[提名](https://www.hkexnews.hk/listedco/listconews/sehk/2024/0828/2024082800073.pdf)、[薪酬](https://www.hkexnews.hk/listedco/listconews/sehk/2024/0828/2024082800071.pdf)、[审计](https://www1.hkexnews.hk/listedco/listconews/sehk/2024/0828/2024082800067.pdf)章程，分别与 2026 年 8 月 19 日修订、12 月 16 日披露的文本对照。补录技能矩阵、委员会自评频次及保留职责。未从条文推断实际审计减少或新增授股。通过 `tmp/dec29-rehearse.py charters` 后单独提交阿里巴巴 `research-20261229-alibaba-charter-comparison-v1`，北京时间 15:07 保存 v8→v9，40 个来源。查询终态及全文均与预期一致，旧章程缺失已解决，保留其余资料缺口。
- 实际以项目 Python 3.12 执行 `tmp/dec28-audit.py charters d615171…`、`tmp/release-v7-status.py d615171…`、`tmp/portal-ops.py check d615171… --dec29 --charters`、`tmp/dec29-live-context.py d615171… charters`。最终为兆易 v8、阿里 v9、中芯 v7，三家终态均 completed 且保存、导出双真。发布与研究提交合计增加 23 个来源、32 段陈述。5 个网页共 135 个来源锚点，三家公司新增证据、结论、缺口及版本全部匹配。数据库完整、旧版本保留、无排队项，单一备份校验通过。
- 在已发布 worker 内以 SQLite 只读连接对 10 个离线示例的事件前后共 20 个时点进行验证。先前事件保留旧基线，后续事件的新证据均进入正式提示词，最大研究摘录 15952 字节，零数据库写入。没有发起付费推理或真实投递。原定时任务正文与已保存版本一致，下次计划北京时间 12 月 30 日 05:00，实际定时提交结果待该轮回查。

## 2026-12-30 定时漏交复盘与单家公司提交修复

- 原任务北京时间 04:58:10–04:58:49 约 39 秒后标记完成。回读报告明确为提交 0/3，服务器快照和只读队列台账也没有本轮编号。上次三家公司已发布的版本仍为 v8、v9、v7。上次更换提示词后，内容仍要求先查三家，加上整套提交字段，实际出现查完线索就汇报的情况。证据能定位到提交前结束，未取得平台内部停止原因。没有证据证明该轮发生接口拒写、数据库故障、硬性超时或预算耗尽。
- 通过原有 `research_submit_update` 增加单家公司简式。根据认证身份、当天快照键及原请求生成可重试编号。读当前版本取得指纹，仍在 worker 写前比较。事实与判断分存并带出处，保留全文校验、备份和导出。重复正文、已知网址、失效版本及未来日期均有校验。检查、缺失和新增资料分开记录，简式只允许部分核验，提交时继承最新历史缺口。增加最近收件时间及缺失链接、已查无新变化的网页标签。无新增触发器、外部抓取或权限。
- 任务正文调整为逐家查原文后提交，再查下一家，按返回编号回查，最后只报三行。完整核查、财报更新、纠错和关闭旧缺口保留原合同。正式任务需待网关同版后再切换。
- 重新核对兆易 12 月 29 日五份港交所披露、阿里四份 Form 4 发行人同本、中芯 11 月说明会后半段与华虹业绩。中芯 12 月 29 日境内转载同 28 日港交所原件，未重复计入。独立 IR 入口和境内原件仍缺，未推算 SEC 受理秒级时点。用项目 Python 3.12 执行 `tmp/dec30-rehearse.py`，三份离线稿共 11 条新增来源及 19 段陈述，覆盖增量、单家公司简式与完整文档，重放、历史、备份、JSON 和 Markdown 均正常。正式写入和网页验证另记。
- 最初新闻抽查 10 例中，Form 4 标题误选旧章程，泛指晶圆代工同业的测试未选到新增的华虹证据。加入表单编号识别、保留同来源同节的解释，并明确华虹材料的同业身份和日期。用 `tmp/dec30-context-check.py` 和 `tmp/dec29-context-check.py` 在临时库重验 10+9 例前后时点。全部匹配相应证据与历史版本且摘录不超过 16000 字节。未发起真实模型调用或投递。
- 专项命令 `./.venv/Scripts/python.exe -m pytest -q tests/test_research_updates.py tests/test_research_mcp.py tests/test_research_http.py tests/test_research_update_worker.py tests/test_research_analysis.py tests/test_dashboard_data.py tests/test_dashboard_views.py` 为 185 passed、1 skipped。首次全量 1035 passed、10 skipped。最终 `./.venv/Scripts/python.exe -m pytest -q` 为 1037 passed、10 skipped in 164.81s，跳过项均涉及 Linux 或符号链接。

## 2026-12-30 三家公司正式保存与原任务切换

- GitHub 主分支发布 `fc3f846826f0f757f6fcdd69844c8035c0c1d5ca`。[工作流](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/52655296245) 中 Linux 全部 1047 项测试通过（79.16s），构建及部署完成。执行 `tmp/sync-research-gateway-image.py sync fc3f846…`、`tmp/dec28-audit.py release30 fc3f846…`。三进程镜像一致，配置、权限、历史研究和 schema 7 均未因部署改变。通过原研究连接确认简式字段、日期和版本。
- 原定时任务昨晚之后的新增材料人工补核。用已认证的 `research_submit_update` 依次单独提交，再用 `research_get_run_status` 查询终态、`research_get_snapshot` 分公司核对全文。北京时间 09:40:39 至 09:41:04，三份独立回执均已保存、已导出、版本指纹与全文一致。
- 兆易创新 v8→v9，50 条来源，`research-20261230-gigadevice-primary-v1`。核对[行动方案](https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1229/2026122900980_c.pdf)中股东回报、全新研发流片目标及风险提示、资金安排和容量分化。阿里巴巴 v9→v10，44 条来源，`daily-alibaba-61a6c24df70b5c2dcefb1a2cf8eefb6d`。通过简式核对发行人 IR 的四份 Form 4，普通股归属 82,418 股，缴税卖出 38,286 股。实际将相同请求再发一次，返回原终态，未产生新版本。中芯国际 v7→v8，27 条来源，`research-20261230-smic-primary-v1`。补核[三季度业绩说明会](https://sns.sseinfo.com/resources/images/upload/202611/202611171710017158518233.pdf)第 4–6 页与华虹可比口径，修订来源定位，未重复计数沪港股本。
- 执行 `tmp/dec30-rehearse.py live-time` 按实际收件时刻重算，三个内容指纹完全一致。执行 `tmp/dec28-audit.py after30 fc3f846…`、`tmp/release-v7-status.py fc3f846…`，历史版本未变，持久导出一致，队列无挂起，单份备份双哈希一致。完整覆盖仍为兆易 12 月 1 日晚，另外两家 11 月 11 日凌晨，行业与监管窗口等未完成。
- 旧的通用网页验收工具含本次不需要的管理员配置能力，复制脚本时被自动审批拦截。未改动登录设置。改用 `tmp/dec30-live-context.py fc3f846…` 在生产只读连接内生成详情页，检查 3 份档案的 121 个来源锚点、全部陈述、最近收件、缺口及导出标记。10 组示例前后共 20 个时点选版正常，最大摘录 15866 字节，未调用付费模型、未真实投递。未用管理员凭据重新登录浏览器。
- 原任务 `Automation_532af7615fa0819195d8f04b69954f17` 已用简式正文替换，1670→926 字符，回读与仓库正文一致。名称、环境、连接、启用状态、时区和工作日 05:00 计划均保持原值。12 月 31 日实跑验收另记。

## 2026-12-30 兆易 MCU 同业交叉验证

- 继续核对 [意法 12 月 10 日说明](https://newsroom.st.com/media-center/press-item.html/stm32-pioneering-the-convergence-era-2026.html)、[新唐三季度说明会](https://www.nuvoton.com/news/news/all/TSNuvotonNews-000645/)及 [11 月收入](https://www.nuvoton.com/about-nuvoton/investors/financial-information/monthly-revenue/2026/index.html)。把本地交付、工具复用作为国产替代的竞争条件，并标明华邦合并收入已含新唐，新唐含服务器、电池管理等产品，不可重复加总或把其全部收入当成 MCU 销量。中芯 12 月 29 日转载附件的股数与港交所原件一致，仍未取得上交所该条直链，未再次增版。
- 项目 Python 3.12 运行 `tmp/dec30-peer.py` 通过。研究连接提交 `research-20261230-gigadevice-mcu-comparison-v1`，北京时间 10:06:39 兆易 v9→v10，保存和导出均成功。按回执、全文与模拟结果三方比对通过。执行 `tmp/dec28-audit.py peers30 fc3f846…`、`tmp/dec30-live-context.py fc3f846… peers` 和 `tmp/release-v7-status.py fc3f846…`，三家依次为 v10、v10、v8，共 124 个来源锚点，生产数据库查询只读，13 组新闻的更新前后检查通过，最大摘录 15867 字节。备份仅一份且校验有效。仍保留历史资料缺口，下次实际定时提交另验。

## 2026-12-31 原任务三家公司自动提交实跑验收

- 回读原云端任务，计划北京时间 05:00，05:00:52 启动、05:01:54 完成，耗时约 62 秒。报告逐家列出的新编号与生产 `research_get_snapshot`、`research_get_run_status` 一一匹配。无模拟写入或人工补交。
- 05:01:15 兆易创新 v10，`daily-gigadevice-0a5a4ff5af2baafb277ab1be1a6a42e5`。05:01:24 阿里巴巴 v10，`daily-alibaba-4c35367cc395f93202c2b462df286d83`。05:01:34 中芯国际 v8，`daily-smic-a31b05d0646f4cf05265f8f54e2bd758`。三条均为 `daily_kind=checked`、`check_recorded=true`、错误为空。核查对象分别为兆易境内置换公告、阿里 Form 4 和中芯港股翌日披露表，已在前一日档案中记录。三份检查均成功，未重复增版或重新导出。
- `./.venv/Scripts/python.exe tmp/dec28-audit.py next31 fc3f846…` 对照前一日，12 月研究台账从 25 项增至 28 项，全部历史档案仍为 33 个版本，三家当前指纹、导出、就绪状态一致，队列无挂起，完整性通过。`./.venv/Scripts/python.exe tmp/dec31-verify.py fc3f846… peers` 只读核对三份检查的成功来源、核查记录、页面收件与检查时间、最近实质更新时间、历史覆盖起点、124 个证据锚点及 13 组新闻前后选版。另查发行人 SEC 目录及港交所三家公司目录，所见最新记录未提供需要重复增版的新事实。
- 本轮 `incomplete` 表示历史资料尚未完整覆盖。12 月 31 日所核材料没有需要新发布的变化，因此本次定时实跑覆盖了自动提交核查记录的路径。实质新增、保存和导出路径由 12 月 30 日的真实提交验证。原任务简报仍将 `incomplete` 放在标题，已仅将正文最后一段改为优先区分已发布、已核查无新增、缺失链接和实际错误。其余执行步骤逐字不变，回读确认与 `docs/RESEARCH_DAILY_PROMPT.md` 一致，任务 ID、连接、启用状态、时区和工作日 05:00 均未改变。新措辞尚未经历下一次定时输出。

## 2026-12-31 核查成功与覆盖水位分离

- 复核三家 05:01 生产回执，旧简式把核查无新增和缺失登记都转成 `INCOMPLETE`，唯一的续查日期又要求全历史无缺口。结果是本次已查但下轮还要从 12 月 1 日或 11 月 11 日重新开始。
- 日常 `covered_through/window_from` 依据正式检查回执，下一次简式在这个日期续查，仍回看七天。按公司从已落库的旧简式恢复处理进度，保留原回执和第 7 版数据库结构。旧检查表的截止值继续表示 `verified_through`，允许从 `verified_from` 分段补核。未实际查源、窗口断档、试运行和冲突不推进。只登记缺失说明可以成功但不抬高日期。
- 无新增和实际缺失分别回执 `completed / success=true / checked` 与 `completed / success=true / missing`，无新版本及导出。补核单项可用 `resolved_gaps` 逐字销项，来源失败、并发新增缺口和过期提交均有保护。网页分列执行结果及两种日期。同步接口文档及原任务正文，未新增调度。
- 真实命令 `./.venv/Scripts/python.exe -m pytest -q tests/test_research_updates.py tests/test_research_mcp.py tests/test_research_http.py tests/test_research_update_worker.py tests/test_dashboard_data.py tests/test_dashboard_views.py --tb=short` 165 通过、1 跳过。全量 `./.venv/Scripts/python.exe -m pytest -q --tb=short` 1053 通过、10 项 Windows 平台限制跳过，均为离线测试。初次运行旧用例有 11 项与旧状态及覆盖定义相关的预期差异，已逐项更新并增加独立回归。
- 待验证 Linux、生产三组件运行版本、原云端任务正文回读、真实核查和下一轮原任务自动运行。

## 2026-12-31 核查与水位生产验收

- 主分支 `27547407042276f018482934c65acad982f43751` 经 `git push origin main` 触发 [运行 52890512711](https://github.com/qinyinxiaoyun/stockWatcher/actions/runs/52890512711)。`./.venv/Scripts/python.exe tmp/github-ops.py jobs 52890512711` 与 `test-evidence 163741107689` 确认 Linux 离线 1063 项通过，镜像、部署均成功。
- `./.venv/Scripts/python.exe tmp/dec28-audit.py waterrelease 2754740…` 对照 05:01 后快照，原研究记录、配置、结构均相同。执行 `./.venv/Scripts/python.exe tmp/sync-research-gateway-image.py sync 2754740…`。切换中有一次连接中断与一次三组件状态检查未通过，切换后重新执行 `./.venv/Scripts/python.exe tmp/release-v7-status.py 2754740…` 确认三组件均为该版本且健康，监控开关、权限与环境保持不变，唯一受管备份通过双重摘要和文件头校验。
- 经 `research_get_snapshot` 和 `research_get_run_status` 验证旧三条回执仍为原始 `incomplete`，日常进度根据三条已登记记录恢复到北京时间 05:01，未改写历史。仅更改原任务 `Automation_532af7615fa0819195d8f04b69954f17` 的正文。经 `automations_update`、`automations_peek` 回读，与任务文件正文逐字一致，原会话、连接、状态、时区及工作日 05:00 不变。
- 本次按实际核查经 `research_submit_update` 提交 3 条，初次为排队，再逐条查终态和快照。**三条均 `completed`、`success=true`、`check_recorded=true`，无增版和导出。** 兆易 v10 核对境内行动方案 `daily-gigadevice-53de6c929d8d383975969b9db71d9b90`，11:10:27 无新增。阿里 v10 复核 4 份 Form 4 `daily-alibaba-ad604523f51ee8ccf2190fc5f8a5e843`，11:10:38 无新增。中芯 v8 核对香港原件及境内同文，独立 IR 和境内原件未能读取，按常规 `MISSING` 登记 `review-smic-20261231031026`，日常覆盖至 11:10:26。上述时间均为北京时间。
- `./.venv/Scripts/python.exe tmp/dec28-audit.py waterafter 2754740…` 及 `./.venv/Scripts/python.exe tmp/dec31-water-verify.py 2754740… peers` 只读确认每家实际窗口从 05:01 续查，原 33 份版本指纹、导出和 6 项旧缺口保留。完整核验日期分别为 12 月 1 日、11 月 11 日、11 月 11 日。概览及详情均出现正确状态与双日期，124 个来源锚点与 13 组新闻前后选版均通过，无挂起检查。原任务下一轮自动运行待实测。
