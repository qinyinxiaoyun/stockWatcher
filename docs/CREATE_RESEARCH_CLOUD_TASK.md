# 维护既有三家公司云端研究任务

现有任务 `Automation_532af7615fa0819195d8f04b69954f17` 在北京时间每周一至周五 05:00 运行。只更新这一条任务的提示词，保留名称、启用状态、连接、时区 Asia/Shanghai、模型和执行计划。

1. 先确认生产 app、worker 及研究网关均运行已验收的版本，已认证的 `research_get_snapshot(full=false)` 返回 `server_time`、各家 `brief`、`daily_key` 和 `update_contract.daily_shortcut`。先在离线副本通过回执与重试验证。
2. 采用 [RESEARCH_DAILY_PROMPT.md](RESEARCH_DAILY_PROMPT.md) 中「可直接使用的任务正文」标题之后的全部文字，去掉首尾空白。该文件是唯一任务正文，避免两处副本产生差异。
3. 回读保存正文并逐字比较，确认任务 ID、状态和下次执行时刻。查运行历史时，同时查服务器 `last_attempt` 和本身份的 `research_get_run_status`。平台运行完成只说明该轮聊天结束。
4. 按公司核对提交、执行、发布、覆盖四项结果。无新增和资料缺失登记都应返回 `completed` 与 `success=true`。再核对 `outcome`、`covered_through`、`verified_through` 和未解决缺口。只有实质更新需要入库新版本并导出。遇到提交失败，按 [接口合同](RESEARCH_CLOUD_API.md) 查该项诊断并修复。发布与次日定时实测分开记录在 [进度](PROGRESS.md)。
