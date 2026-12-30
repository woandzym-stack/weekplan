# 周计 WeekPlan — 最小版本需求

**日期：** 2026-12-30
**名称：** 周计（谐音“周记”）；App Store 名称 `周计 WeekPlan`，副标题 `和孩子一起定每周目标`，主屏幕显示 `周计`
**形态：** iOS 原生 App（SwiftUI）+ 自建后端（FastAPI，香港/海外云服务器）
**发布：** 先 TestFlight 家用，稳定后公开上架 App Store（暂不含中国大陆区）

## 1. 背景

每周末家长和孩子一起制定下周内容：

- **每周目标：** 例如微信读书 150 分钟、英文写作 1800XP、aops 第 11 章、英语听力 4 篇、一套奥数题、HKOI 10 道、挑战（连续 3 小时不用手机电脑）。
- **每日任务：** 每天固定的英文写作、英文听力、看书；考试期间按天安排的学科复习。

微信读书时长、写作 XP 等已有工具记录，周末一查即可。

App 要解决的事：
1. **平时：** 孩子在自己手机上勾选每天的任务是否完成。
2. **周末：** 家长和孩子一起检查每周目标是否达成，并快速制定下一周。

## 2. 角色与设备

| 角色 | 设备 | 登录方式 | 能做什么 |
|---|---|---|---|
| 家长 | 家长 iPhone | Sign in with Apple | 创建孩子、制定计划、周末检查、随时查看孩子进度、管理设备、删除账号 |
| 孩子 | 孩子 iPhone | 输入 6 位配对码绑定 | 查看今天/本周任务，勾选完成 |

- 同一个 App，首次打开选择"我是家长"或"我是孩子"。
- 孩子端不用 Apple 登录：13 岁以下儿童 Apple 账号不能用 Sign in with Apple 注册第三方账号，配对码可以绕开这个限制，也天然区分了家长和孩子的权限。
- V1 一个家庭一位家长；数据模型支持多个孩子，UI 先按一个孩子设计。

## 3. 内容模型

### 3.1 每日任务（DailyTask）

某一天要做的事，孩子平时唯一要操作的内容，只有勾选。

| 分组 | 例子 | 说明 |
|---|---|---|
| 日常 | 英文写作、英文听力、看书 | 通常周一到周五重复 |
| 学科 | 中国历史、物理、地理…… | 考试期间临时安排，可以没有 |

### 3.2 每周目标（WeeklyGoal）

- 一段文字，例如"HKOI 10 道题"，不拆目标值和单位。
- 平时只展示，孩子不录入、不勾选。
- 周末由家长标记结果：完成 / 部分完成 / 未完成，可选备注（如"1500 / 1800XP"）。

### 3.3 周的状态

| 状态 | 含义 | 孩子端 |
|---|---|---|
| draft | 家长正在制定 | 不可见 |
| published | 家长点了"开始本周" | 可见；可勾选今天及本周之前的日期，不能勾未来日期 |
| reviewed | 家长完成周末检查 | 只读 |

- "今天"按孩子设置的时区计算（默认 Asia/Hong_Kong），周一为一周开始。
- 状态只由家长操作推进，不依赖定时任务。
- 家长可把 reviewed 重新打开为 published，用于修正检查结果；只有 draft 可以删除。

## 4. 页面

### 4.1 孩子端

- **今天（首页）：** 今天的每日任务，点一下打勾/取消；下方折叠显示本周目标文字。
- **本周：** 7 天 × 每日任务网格，可补勾本周之前漏记的日期。

### 4.2 家长端

- **概览：** 孩子本周每日任务完成情况（网格），本周目标列表。
- **周末检查：**
  - 每条周目标标记结果和备注。
  - 自动统计每日任务完成数，例如"英文写作 5/5、看书 4/5"。
  - 点"完成检查"后本周变为 reviewed。
- **制定下周：**
  - 一键"复制本周"：周目标和每日任务按星期平移 7 天，生成 draft。
  - 编辑目标文字，增删每日任务（支持"周一到周五重复"快速添加）。
  - 点"开始本周"变为 published。
- **预览孩子视图：** 用家长身份打开孩子端的"今天"和"本周"页面，界面与孩子手机一致。
  - 可以勾选，方便家长代勾（如孩子忘带手机）和审核人员在单台设备上体验孩子端。
  - 家长代勾会记录 `done_by = parent`，周末检查时可区分。
- **设置：** 孩子信息（名字、时区）、生成配对码、已绑定设备列表（可解绑）、隐私政策、删除账号。

## 5. 账号与认证

### 5.1 家长登录

1. App 调用 Sign in with Apple，拿到 `identityToken` 和 `authorizationCode`。
2. 后端校验 `identityToken`（Apple 公钥、`iss`、`aud` = Bundle ID、过期时间），取 `sub` 作为家长唯一标识。
3. 后端用 `authorizationCode`（5 分钟内有效、一次性）向 Apple 换取 refresh token，**加密保存**，删除账号时用于撤销。
4. 后端签发自己的访问令牌给 App。

### 5.2 孩子配对

1. 家长在设置里生成配对码：6 位数字，10 分钟有效，一次性；生成新码后旧码立即失效。
2. 孩子端输入配对码，后端校验后签发孩子设备令牌（只有勾选权限）。
3. 配对接口限流，防止暴力猜码。
4. 家长可在设备列表中解绑，令牌立即失效。

### 5.3 删除账号（App Store 硬性要求）

1. 家长在 App 内发起删除并二次确认。
2. 后端调用 Apple `auth/revoke` 撤销 refresh token。
3. 删除家长、孩子、设备令牌和全部计划数据。

## 6. 数据模型

| 实体 | 字段 |
|---|---|
| Parent | id, apple_sub（唯一）, email（可能是 Apple 中转邮箱，可空）, apple_refresh_token_enc, created_at |
| Child | id, parent_id, name, timezone, created_at |
| PairingCode | id, child_id, code_hash, expires_at, used_at |
| AuthToken | id, token_hash, role（parent / child）, parent_id, child_id（孩子令牌必填）, device_name, created_at, last_seen_at, revoked_at |
| Week | id, child_id, start_date（周一）, status（draft / published / reviewed）, note；唯一约束 (child_id, start_date) |
| WeeklyGoal | id, week_id, title, sort, result（pending / done / partial / missed）, result_note, checked_at |
| DailyTask | id, week_id, date, title, group（routine / subject）, done, done_at, done_by（parent / child）, sort |

- 令牌只存哈希，不存明文。
- 勾选接口用"设置为完成/未完成"的幂等写法，不用"切换"，网络重试不会把状态改反。
- 家长编辑计划与孩子勾选可能同时发生：任务被删除后孩子勾选返回 404，客户端刷新即可。
- V1 需要联网才能勾选，不做离线队列。

## 7. 上架准备清单

| 项目 | 说明 |
|---|---|
| Apple Developer Program | 个人身份，每年 99 美元 |
| Bundle ID | 开启 Sign in with Apple 能力；生成 SIWA 私钥（.p8）给后端用 |
| 域名与 HTTPS | 香港/海外服务器，无需 ICP 备案；iOS 要求 HTTPS |
| 隐私政策、支持页面 | 放在自己服务器上，App Store Connect 填网址 |
| 隐私标签 | 收集：孩子名字、Apple 邮箱、用户内容（任务）；不用于追踪 |
| 分类与年龄分级 | 选"效率"类，不进"儿童"类别 |
| 加密出口合规 | 只用 HTTPS，`ITSAppUsesNonExemptEncryption = NO` |
| 审核说明 | 说明家长/孩子两种模式和配对流程；指引审核人员用"预览孩子视图"体验孩子端 |
| 发布地区 | 不选中国大陆 |

## 8. 不做

- 屏幕时间（由手机系统管理）。
- 数字录入、读数同步。
- 家长确认、证据上传、积分奖励、推送通知。
- 多位家长、离线勾选、iPad/Mac 适配、安卓版。

## 9. 实施步骤

1. **后端：** FastAPI + SQLite（Poetry 管理），实现认证、配对、计划和勾选接口；部署到云服务器并配好 HTTPS。
2. **iOS：** SwiftUI，先做孩子端（最简单），再做家长端和 Apple 登录。
3. **TestFlight：** 家里实际使用 2–3 周，修问题。
4. **上架：** 准备第 7 节材料，提交审核。

## 10. 待确认

1. **名称占用：** 在 App Store Connect 创建 App 记录时确认 `周计 WeekPlan` 未被占用；备选 `周计 - 每周目标`。
2. **TestFlight 安装：** 孩子的 Apple ID 如果是 13 岁以下儿童账号，能否安装 TestFlight 需要实际验证；不行的话在孩子手机上临时用家长 Apple ID 登录 App Store 安装。
