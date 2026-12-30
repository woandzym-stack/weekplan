# 家庭目标管理 App — V1 产品需求文档（PRD）

**版本：** V1.0  
**日期：** 2026-08-20

> **一句话定位**  
> 先给 Goal Owner 足够的自主空间；当目标执行不稳定时，由人手动把目标从“周”拆成“半周”，再拆成“天”；执行稳定后，也可以逐步恢复更大的自主粒度。

> **V1 核心：** 共同定目标 → 自主执行 → 必要时拆细 → 数字复盘 → 制定下一周

# 1. 背景与问题

家庭中已经存在一种真实而高频的目标管理方式：周末共同制定下一周目标，Goal Owner 在一周内自行安排完成，Coach 不一定每天检查；只有当周目标没有完成时，才进一步把目标拆成半周目标，仍无法完成时再拆成日目标。

现有待办、打卡和家长监督类产品通常默认“每天任务 + 每天提醒 + 每天检查”，容易把管理做得过细，也无法体现“能力稳定时少管、执行失控时再收紧”的过程。

> **V1 要解决的核心问题**  
> 让目标的管理粒度可以根据真实执行情况人工调整，并保留完整的目标、拆分、进度和历史数据，使周末复盘与下一周规划更简单。

# 2. 产品目标与非目标

## 2.1 V1 产品目标

- 支持 Goal Owner 与 Coach 共同制定长期、阶段和周目标。

- 以 Weekly Goal 为 V1 的核心执行单位，不强制把所有目标拆成每天任务。

- 支持由人手动把 Weekly Goal 拆为 Half-week，再拆为 Daily；拆分时同步重新分配目标量。

- 支持 Goal Owner 自报完成情况，部分目标可要求 Coach 确认或上传证据。

- 周末自动生成客观数字总结，并方便直接继承、调整和制定下一周目标。

- 保留目标粒度与完成历史，为未来的 AI 建议和自主管理趋势分析积累数据。

## 2.2 V1 明确不做

- 不让 AI 自动改变目标、检查频率或拆分方式。

- 不做 AI 原因分析、AI 周总结建议或自动生成完整下周计划。

- 不要求 Goal Owner 写周复盘或回答反思问题。

- 不做积分商城、宠物、排行榜、社交社区、屏幕时间控制、番茄钟、甘特图、企业 OKR。

# 3. 用户与角色

| **角色**   | **定义**                                                       | **V1 主要能力**                                                             |
|------------|----------------------------------------------------------------|-----------------------------------------------------------------------------|
| Goal Owner | 真正负责实现目标的人；亲子场景中通常是孩子                     | 查看/创建目标；记录进度；提交需要确认的成果；查看本周结果                   |
| Coach      | 帮助 Goal Owner 制定、检查和调整目标的人；亲子场景中通常是家长 | 共同制定目标；查看进度；确认成果；手动拆分/调整粒度；查看周总结；可填写备注 |

底层角色名称使用 Goal Owner / Coach，不把数据模型写死为 Parent / Child，方便未来扩展到 Student + Teacher、Athlete + Coach、Founder + Mentor 等场景。

# 4. Workspace 与权限

目标属于 Workspace，而不是直接属于某个用户。一个 Workspace 可以只有一个人，也可以包含 Goal Owner、Coach 及未来的其他协作者。

| **对象**   | **V1 规则**                                                                                       |
|------------|---------------------------------------------------------------------------------------------------|
| Workspace  | 保存成员、目标、周计划、进度、确认记录和周总结                                                    |
| Goal Owner | 至少 1 人；目标必须指定主要 Owner                                                                 |
| Coach      | 可选 1 人或多人；V1 UI 优先按单 Coach 设计                                                        |
| 权限       | Owner 可更新自己的进度；Coach 可查看、确认及修改被授权目标；目标创建者和 Owner/Coach 权限需可配置 |

# 5. 目标模型

| **层级**       | **用途**                     | **示例**              |
|----------------|------------------------------|-----------------------|
| Long-term Goal | 长期方向，不直接参与每日执行 | 提高英语能力          |
| Stage Goal     | 某一阶段希望达到的结果       | 本学期提升英语写作    |
| Weekly Goal    | V1 核心执行单位              | 本周完成 3 篇英语作文 |
| Action / Task  | 只有需要时才拆出的具体行动   | 周二完成 Task 2 一篇  |

> **重要规则**  
> Weekly Goal 不必须拆成 Daily Task。能自主完成时，只保留周目标；只有执行困难或人为需要更细管理时，才继续拆。

## 5.1 Goal 度量类型

| **类型**  | **数据方式**        | **例子**                                 |
|-----------|---------------------|------------------------------------------|
| Boolean   | 完成 / 未完成       | 完成一篇指定阅读                         |
| Count     | actual / target     | HKOI 3 / 5 题                            |
| Duration  | 分钟/小时累计       | 运动 120 / 180 min                       |
| Frequency | 完成次数 / 目标次数 | 跑步 2 / 3 次                            |
| Checklist | 若干子项完成状态    | Grammar / Vocabulary / Writing / Reading |

# 6. 核心机制：人工调整目标粒度

每个 Weekly Goal 都有一个管理粒度（Granularity / Check-in Level）。V1 所有升级、降级和重新拆分都由人手动发起，系统只提供清晰的操作入口和重新分配目标量的辅助。

| **粒度**  | **含义**                                                   | **典型使用方式**                |
|-----------|------------------------------------------------------------|---------------------------------|
| Weekly    | 一周只关注最终目标；Owner 自行安排                         | 本周完成 6 道题                 |
| Half-week | 一周拆为两个阶段；默认 Mon–Wed / Thu–Sun，也允许手动改日期 | 前半周 3 道，后半周 3 道        |
| Daily     | 将剩余目标拆到具体日期                                     | 周四 1 道、周五 1 道、周六 1 道 |

## 6.1 拆分必须同时改变“目标量”

从 Weekly → Half-week / Daily 不是单纯增加提醒次数，而是建立新的 GoalPeriod，并把未完成的目标量重新分配到新的周期。

| **步骤**           | **例子**                                             |
|--------------------|------------------------------------------------------|
| 原始周目标         | 本周 HKOI 6 题                                       |
| 调整为 Half-week   | Mon–Wed 3 题；Thu–Sun 3 题                           |
| 若前半周仍未完成   | 根据已完成量计算剩余量，例如剩 5 题                  |
| 进一步调整为 Daily | 由 Coach / Owner 手动把剩余 5 题分配到接下来具体日期 |

## 6.2 粒度可双向调整

V1 支持 Daily → Half-week → Weekly 的人工恢复。系统保留每次调整的时间、调整前后粒度、目标量变化和操作者，方便未来分析自主管理趋势。

# 7. 核心业务流程

| **阶段**      | **主要动作**                                          | **系统行为**                                              |
|---------------|-------------------------------------------------------|-----------------------------------------------------------|
| A. 周末计划   | Owner + Coach 查看上周数据，制定/继承/修改下周目标    | 展示上周数字结果；提供复制上周目标和编辑入口              |
| B. 一周执行   | Owner 自主安排并更新进度                              | 只显示当前周期应关注的目标，不强迫每天打卡                |
| C. 必要时调整 | 人判断目标执行不理想，手动 Weekly → Half-week → Daily | 创建新的 GoalPeriod；辅助重新分配剩余目标量；记录调整历史 |
| D. 成果确认   | 需要验证的目标由 Owner 提交，Coach Confirm / Return   | 生成待确认项；更新状态与进度                              |
| E. 周末复盘   | 查看客观数字；Coach 可选写一句备注                    | 自动汇总完成率、目标状态和趋势；不要求 Owner 写复盘       |
| F. 下一周     | 继承、删除、调整或新建目标                            | 支持快速复制上周目标并修改 target / granularity           |

# 8. V1 页面与功能需求

## 8.1 Home — 本周总览

- 显示本周总体完成率、Completed / Behind / Missed 数量。

- 按 Goal 展示 target、actual、status、当前 granularity。

- Needs Attention 仅展示临近截止、明显未推进或待确认事项；不做 AI 原因解释。

- 显示 Next Check-in / 下一周期截止点。

## 8.2 Goals — 目标树

- 查看 Long-term / Stage / Weekly / Action 的父子关系。

- 创建、编辑、暂停、完成或归档目标。

- 周目标可设置度量类型、target、unit、起止日期、Owner、Coach、verification、granularity。

- 显示完整拆分历史和当前 GoalPeriod。

## 8.3 Today — 今天

Today 不是固定的 Todo List。只有当目标已拆到 Daily，或今天存在明确截止 Action 时，才显示为“今天必须处理”。未拆到 Daily 的 Weekly Goal 放在 This Week 区域中作为进度参考。

| **区域**           | **内容**                                          |
|--------------------|---------------------------------------------------|
| Today              | 今天明确需要完成或提交的目标/任务                 |
| This Week          | 仍在进行中的 Weekly / Half-week Goal 及当前进度   |
| Waiting for Review | Owner 已提交、等待 Coach 确认的内容（Owner 视角） |

## 8.4 Check — Coach 待处理

- 默认只展示 Waiting for Review，不要求 Coach 每天巡查全部目标。

- 支持查看备注、图片/文件证据。

- 操作：Confirm / Return；Return 可填写简短说明。

- 若没有待处理内容，显示 No reviews needed。

## 8.5 Planning — 周计划

- 自动带出上周 Goal、target、actual、completion rate、granularity。

- 支持一键复制到下周，再修改 target、日期、粒度或删除。

- 支持新增 Weekly Goal，并关联 Stage / Long-term Goal。

- 支持共同确认后 Start Week。

## 8.6 Weekly Review — 周数字复盘

V1 删除 Goal Owner 周复盘问答。页面只保留系统生成的数字结果和可选的 Coach 备注。

| **模块**     | **内容**                                                             |
|--------------|----------------------------------------------------------------------|
| 总体         | Goals 数、Completed、Partially Completed、Missed、Overall Completion |
| 按目标       | target、actual、completion rate、status、granularity                 |
| 趋势         | 最近 4 周总体完成率；按领域/Goal/粒度的完成率                        |
| Coach 备注   | 可选；允许写一句或完全不写                                           |
| 进入下周计划 | 直接复制/调整目标，形成下一周计划                                    |

# 9. 状态、进度与确认规则

## 9.1 Goal Status

| **状态**    | **V1 判定原则**                                                        |
|-------------|------------------------------------------------------------------------|
| Not Started | 周期已开始但 actual = 0，且尚未满足其他状态                            |
| On Track    | 当前进度达到或超过按时间比例计算的参考进度；仅作数字状态，不做 AI 判断 |
| Behind      | 当前进度低于参考进度                                                   |
| Completed   | actual 达到或超过 target，或 Boolean 已完成                            |
| Missed      | 周期结束且未达到 target                                                |
| Paused      | 人工暂停                                                               |

## 9.2 Verification

| **模式**          | **规则**                                                            |
|-------------------|---------------------------------------------------------------------|
| Self Report       | Owner 更新进度即生效                                                |
| Coach Confirm     | Owner 提交后状态为 Waiting for Review；Coach Confirm 后计入确认完成 |
| Evidence Optional | 可上传图片、文件、备注，但不强制                                    |
| Evidence Required | 必须上传至少一项证据后才能提交                                      |

# 10. 数据统计

V1 以客观数字为主，不输出“为什么没完成”的智能解释。

- 本周总体完成率。

- 每个 Goal 的 target、actual、completion rate。

- 最近 4 周总体完成率。

- 按领域（如学习/运动/个人项目）完成率。

- 按 Goal 完成率。

- 按粒度 Weekly / Half-week / Daily 的完成率。

- 当前各 Goal 的 granularity，用于观察哪些领域需要更细管理。

> **自主管理趋势的 V1 表达**  
> V1 不计算复杂 Autonomy Score，只展示“当前粒度 + 历史粒度变化”。未来可以据此分析某类目标能否从 Daily 恢复到 Half-week / Weekly。

# 11. 通知策略

通知必须克制，不能把产品变成高频催促工具。

| **对象**   | **建议通知**                                                                          |
|------------|---------------------------------------------------------------------------------------|
| Goal Owner | Daily Goal 当天未完成；Half-week 周期临近结束仍有剩余量；Weekly Goal 临近周末仍未完成 |
| Coach      | 有新成果等待确认；Weekly Review 已生成                                                |
| 默认不通知 | 不默认每天向 Coach 推送所有未完成项；不因为 Weekly Goal 尚未完成就每天催促            |

# 12. 核心数据模型（V1）

| **实体**          | **关键字段**                                                                                                                                                                                                                 |
|-------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| User              | id, name, avatar, locale, timezone                                                                                                                                                                                           |
| Workspace         | id, name, type, week_start_day, timezone                                                                                                                                                                                     |
| WorkspaceMember   | workspace_id, user_id, role, permissions                                                                                                                                                                                     |
| Goal              | id, workspace_id, owner_id, coach_id, parent_goal_id, title, description, goal_type, target_value, actual_value, unit, category, start_date, due_date, status, granularity, verification_type, evidence_required, created_by |
| GoalPeriod        | id, goal_id, granularity, start_date, end_date, target_value, actual_value, status, sequence                                                                                                                                 |
| GranularityChange | id, goal_id, from_level, to_level, remaining_value_before, changed_by, changed_at, note                                                                                                                                      |
| ProgressRecord    | id, goal_id, goal_period_id, user_id, delta/value, timestamp, note, evidence_ref                                                                                                                                             |
| Verification      | id, goal_id/period_id, submitted_by, submitted_at, status, reviewed_by, reviewed_at, comment                                                                                                                                 |
| WeeklyReview      | id, workspace_id, week_start, week_end, completion_rate, stats_json, coach_comment, created_at                                                                                                                               |

# 13. 关键验收标准

| **编号** | **验收场景**       | **通过条件**                                                                                       |
|----------|--------------------|----------------------------------------------------------------------------------------------------|
| AC-01    | 创建周目标         | 可创建 Count/Duration/Frequency/Boolean/Checklist 周目标并指定 Owner、Coach、target 和 granularity |
| AC-02    | Weekly → Half-week | 用户可手动拆成两个 GoalPeriod，并编辑两段 target；合计可与剩余目标量校验                           |
| AC-03    | Half-week → Daily  | 用户可把剩余量拆到具体日期，系统记录拆分历史                                                       |
| AC-04    | 反向恢复粒度       | 可手动 Daily → Half-week → Weekly，且不丢失历史进度                                                |
| AC-05    | 自主周目标         | Weekly Goal 未拆 Daily 时，Today 不强制生成每日任务                                                |
| AC-06    | 完成记录           | Owner 可直接完成、更新数字、填写实际值、上传证据                                                   |
| AC-07    | Coach 确认         | Coach Confirm 后更新确认状态；Return 后 Owner 可再次提交                                           |
| AC-08    | 周数字复盘         | 周末可看到总体、各 Goal、最近 4 周和按粒度统计；无 Owner 反思问答                                  |
| AC-09    | 下周继承           | 可一键复制上周 Goal 到下周并修改 target / granularity / dates                                      |
| AC-10    | 通知克制           | Weekly Goal 不产生每日强制提醒；Coach 只在需要确认或周总结生成时收到默认通知                       |

# 14. V2 预留方向

- AI 根据连续几周数字表现提出“是否从 Weekly 调整为 Half-week / Daily”的建议，但仍由人确认。

- AI 分析未完成可能与时间安排、目标难度、频繁拖延等因素的关系。

- AI 根据历史数据提出下一周 target 和拆分建议。

- 建立 Autonomy Trend / 自主管理趋势，观察不同 Goal 从 Daily → Half-week → Weekly 的恢复过程。

- 扩展个人、夫妻、导师/学生、教练/学员等 Workspace 模式。

# 15. V1 产品验证指标

1. 周末制定计划是否比现有纸面、聊天或临时记录方式更快、更少遗漏。

2. Coach 是否减少了平日主动询问“做了没有”的次数。

3. 当 Weekly Goal 执行不好时，人工拆成 Half-week / Daily 后，完成率是否明显改善。

4. 执行恢复稳定后，是否能重新从 Daily / Half-week 回到 Weekly，而不是永久停留在高监督状态。

5. 连续使用 4–8 周后，家庭是否愿意继续使用该闭环，而不是因为维护成本过高而放弃。

# 16. V1 最终闭环

> **产品闭环**  
> 共同制定 Goal → Owner 自主执行 → 记录真实进度 → 需要时 Coach 确认 → 执行不好则由人手动拆细目标（Weekly → Half-week → Daily）→ 周末看数字结果 → Coach 可选备注 → 直接制定下一周 → 新一轮执行。

V1 的成功标准不是把所有目标都变成 Daily，而是让系统能支持“先放手、必要时收紧、稳定后再放手”的真实管理方式。
