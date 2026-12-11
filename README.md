# resume-skills

[![CI](https://github.com/qingyangalan16-arch/resume-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/qingyangalan16-arch/resume-skills/actions/workflows/ci.yml)

![resume-skills：一个经历素材库，每个岗位一份可溯源的简历](docs/images/hero@2x.png)

**English:** Four composable agent skills for Claude Code, Antigravity, and other `SKILL.md`-compatible agents covering the full career & admissions loop: **Experience Library → Tailored One-Page Resume & Self-Mkt Pitch → Bilingual Editorial Portfolio Site & AI Q&A Pack → Evidence-Based Interview Architect**. Every skill can also be installed and used **standalone with zero prerequisites**.

**中文：** 一套覆盖 **「沉淀经历 → 定制简历与自荐话术 → 电子简历网站 → 面试备战与复盘」** 全流程的 4 个 Agent Skills（支持 Claude Code、Antigravity 及所有 `SKILL.md` 兼容客户端）。既可以建一次经历底座「一库四用」，也**全部支持零前置单独安装、独立调用**（例如只装 `portfolio-site` 即可直接把旧简历做成双语个人主页）。

---

## 一、10 秒看懂全链路（一库四用）

```text
                       ┌──▶ 2. jd-resume           按 JD 挑经历、改写、数字溯源 ──▶ 单页 .docx / .pdf + 岗位自荐话术 + 底稿
1. experience-library  ├──▶ 3. portfolio-site      读取 🟢 公开事实 + 隐私审计 ──▶ 中英双语 Editorial 电子简历网站
（只建一次事实底座）   ├──▶    export_public_kb    白名单编译                 ──▶ 网站 "AI 问答助手" 公开知识包
                       └──▶ 4. interview-architect 反推能力矩阵、深挖、模拟与复盘 ──▶ 证据卡 + 题库 + 多轮面试演练
```

| 阶段 | Skill | 核心输入 | 关键产出 | 适用场景 |
|---|---|---|---|---|
| **阶段 1** | [`experience-library`](experience-library/SKILL.md) | 历史简历、周报、会议纪要、口述 | 模块化事实卡片 + 跨赛道叙事卡 `00b` + 问答知识包 | 盘点经历、统一口径、建唯一事实源 |
| **阶段 2** | [`jd-resume`](jd-resume/SKILL.md) | 经历库 + 一份岗位 JD | 单页 `.docx` / `.pdf` + 岗位自荐话术（Self-Mkt）+ 溯源底稿 + 台账 | 垂直赛道投递、快速出单页简历与自荐 |
| **阶段 3** | [`portfolio-site`](portfolio-site/SKILL.md) | 经历库 `🟢` 公开事实 + `portfolio.json` | 交互式偏好与素材上传工作室 `preference_ui.py` + 5 风格/自定义 `design_tokens` × 10 特效双语站 + 隐私审计门禁 | 个人主页、电子简历链接、按需 AI 问答 |
| **阶段 4** | [`interview-architect`](interview-architect/SKILL.md) | JD / 招生官网 + 经历库 / 简历 / 面经 | 证据矩阵、E-ID/Q-ID 题库、一次一题模拟、二面复盘 | 实习/校招/社招/研究生招生面试备战 |

---

## 二、你到底能拿它做什么？

### 1. 建一次「经历数据仓库」（`experience-library`）
- **解决什么痛点**：经历散落在多版简历、周报和聊天记录里，每次投递都要从头翻，数字越改越记不清哪条实测过、哪条涉及公司机密。
- **给 AI 什么 → 直接得到什么产出**：丢给 AI 你的旧简历、工作文件和口述补充 → 得到按“解决了什么问题”拆好的模块卡片、跨赛道总控卡 `00b_职业叙事与边界.md`、`12_待确认口径.md`（P0/P1/P2 追问清单）以及一键编译的公网/私密问答知识包。
- **直接对 AI 说什么**：
  - *"把这几份简历、周报和项目链接整理成经历素材库，标清楚证据等级和保密边界。"*

### 2. 每投一个岗位，按 JD 定制单页简历与自荐话术（`jd-resume`）
- **解决什么痛点**：投 AI 产品、战略咨询、数据分析看的是同一段实习的不同侧面，一套 bullet 投所有岗位命中率低；手动调 Word 容易跨页、字体混乱、底部留白过多或意外带入禁用估算值；投递时还得反复重想 Boss/邮件自荐话术。
- **给 AI 什么 → 直接得到什么产出**：贴入一条岗位 JD → 得到四层 JD 拆解、匹配覆盖表、严丝合缝的单页 `.docx` + `.pdf` + 预览 PNG（原生宋体/楷体/Times 分级、4 字标题规整、≥95% 版面饱满度、可点击超链接与分赛道职业照选型）、数字溯源报告、可直接复制发送的两档**岗位自荐话术（Self-Mkt：打招呼短版 + 邮件正文版）**，并自动记入 `00_投递台账.md`（仅问方向或只写自荐时走轻量对话模式）。
- **直接对 AI 说什么**：
  - *"这是一份运营产品实习 JD，从素材库挑经历出一版中文单页投递简历。"*
  - *"这个岗位我适不适合？我该突出哪几段经历？帮我写一段打招呼自荐话术。"*（轻量模式）

### 3. 动笔前先做风格与互动访谈，生成个性化双语电子简历网站（`portfolio-site` + `export_public_kb`）
- **解决什么痛点**：普通建站模板千人一面、想放个人主页链接给面试官或嵌入“问问 AI 版的我”，又担心把雇主内部业绩（🔴）、未证实估算（P）或个人手机号顺手发上公网。
- **给 AI 什么 → 直接得到什么产出**：
  - **Step 0 交互式设计偏好与素材上传工作室（`preference_ui.py`）**：默认启动纯标准库本地工作室网页，候选人可一边看实时 Mini-Portfolio 预览，一边从 AI 量身定制提案或 5 套预设起点出发，自由调校 6 色调色板（含 WCAG 对比度实时检测）、字体、版式骨架、表面质感、圆角、**10 种署名互动特效**（`slot-machine`、`custom-cursor`、`pull-lamp`、`stamp`、`polaroid-gallery`、`scroll-progress`、`card-tilt`、`magnetic-buttons`、`typewriter-headline`、`confetti-contact`），并直接拖拽上传个人肖像/作品集照片/机构 Logo，确认后一键回传 `preferences.json`。
  - **独立模式（零前置）**：直接把现有简历与项目链接发给 AI → 脱敏整理成结构化 `portfolio.json`，用 `render_portfolio.py --preferences preferences.json` 零依赖渲染出个性化双语电子简历网站（或先用 `--audit-only` 跑通门禁再由 Agent 手工精雕专属页面）。
  - **联动模式（已有素材库）**：叠加 `--audit-library` 校验全量数字与敏感词，并可用 `export_public_kb.py --mode public` 导出公网 AI 问答知识包与审计报告。
- **直接对 AI 说什么**：
  - *"这是我的旧简历和几个作品链接，帮我做个个性化双语电子简历网站，先跟我确认风格和互动特效。"*（零前置独立模式）
  - *"基于素材库里的 🟢 公开事实，用 swiss-bento 风格 + pull-lamp 和 slot-machine 特效生成网站，并跑全量隐私与禁用数字审计。"*（联动模式）

### 4. 从简历深挖、模拟面试到多轮复盘（`interview-architect`）
- **解决什么痛点**：常规 Prompt 只会吐出空泛“常见问题与模板化漂亮答案”，一遇到面试官按简历层层追问指标口径、或一面结束要紧接着备战二面就立刻露怯。
- **给 AI 什么 → 直接得到什么产出**：给 AI 目标岗位 JD（或研究生招生项目官网）+ 简历/素材库（可选直接读取 `export_public_kb.py --mode interview` 导出包）→ 按 **7 种模式**按需交付：`full`（完整备战包）、`sprint`（明天面试冲刺）、`deep-dive`（六层递进简历深挖）、`mock`（一次一题自适应模拟 + 行为锚定评分）、`debrief`（保留原 `Q-ID` 的一面→二面复盘迭代）、`admissions`（研究生/商学院招生适配）或 `targeted`（单题精修）。
- **直接对 AI 说什么**：
  - *"我拿到了青岚科技商业分析一面，请读取我的素材库和投递简历，出完整准备包。"*
  - *"明天上午面试，走 sprint 冲刺模式；或者现在开始一次一题的 mock 模拟面试。"*
  - *"一面刚结束，这是我记下的 4 道真题和回答，帮我做 debrief 复盘并迭代二面题库。"*

---

## 三、为什么比普通 Prompt 更可靠？（三道硬门禁）

1. **事实与保密双层治理**：
   - **建库与写简历阶段**：用“三把尺子”严格标注每条事实——**证据等级** `A/B/C/P`（区分多源实证与待核/目标估算）、**保密分级** `🟢/🟡/🔴`（公开/约数/内部红线）、**动词力度** `L1/L2/L3`（了解/参与/负责）。
   - **面试备战阶段**：全程区分 `CONFIRMED / VERIFIED / INFERRED / MISSING` 四类信息，不编造假故事，不把经验帖传闻包装成官方必考概率，缺失口径先标 `[待确认]` 并附真实安全口述版。
2. **确定性 Python 脚本校验（不靠模型肉眼自检）**：
   - `export_public_kb.py`：公网版走**白名单**（只放行 `open` 与显式 `🟢` / `公开版` 段落），面试版走黑名单（剥离 `🔴`）。
   - `check_numbers.py`：逐处校验简历中的数字与量级单位（`%/万/亿/倍/k/m`）是否在一手卡片有出处，命中 `🔴/🚫/不再写/估算` 一票否决。
   - `render_resume.py`：严格执行 **1 页硬门禁**、**`≥95%` 最小纵向填充率**（`--min-fill 95.0`）、4 字标题规整校验、半行/孤行末行质感检测与中英文排版隔离。
   - `render_portfolio.py`：渲染网页前**默认必跑**基础公网安全审计（拦截 `🔴/🚫`、未授权手机号及 `--redact` 敏感词）；传入 `--audit-library` 时叠加 `公开导出配置.json` 与一手卡片禁用数字校验。
3. **增量迭代而不是每次推翻重来**：
   - 投递简历有 `00_投递台账.md` 追溯每家公司的投递版本；面试备战有稳定 `E-ID` / `Q-ID` 与 `NEW / UPDATED / ARCHIVED` 变更日志，多轮面试越磨越扎实。

---

## 四、效果展示与 5 分钟快速上手

### 示例单页简历效果

下图由 `examples/` 里的**完全虚构**数据生成：`render_resume.py` 渲染的单页简历（纵向填充率 95.5%、0 标题告警、0 半行/孤行），其中 44 个数字全部通过 `check_numbers.py` 溯源验证。

<img src="docs/images/sample-resume.png" alt="示例单页简历" width="560">

### 面试架构师与模拟面试示意

<img src="docs/images/interview-architect.jpg" alt="interview-architect 面试准备与能力证据矩阵" width="720">

<img src="docs/images/mock-interview.jpg" alt="interview-architect 模拟面试与结构化反馈" width="720">

*注：配图右侧终端画面为工作流示意；`interview-architect`（含内置 `mock` 模式）为纯 Markdown Skill，无需额外脚本即可直接在对话中触发。*

### 包含的 4 个 Skills 与目录结构

| Skill | 做什么 | 配套脚本 / 资产 |
|---|---|---|
| [`experience-library`](experience-library/SKILL.md) | 抽取事实拆成模块卡片，标注三把尺子；维护跨赛道叙事卡 `00b`、职业照/主页配置与高价值缺失追问 | [`export_public_kb.py`](experience-library/scripts/export_public_kb.py)：公网问答包白名单导出 + 私密模拟面试包 + 审计报告 |
| [`jd-resume`](jd-resume/SKILL.md) | 四层拆解 JD，选经历、灵活排序、改写中/英文 bullet；输出可编辑 `.docx` + 单页 `.pdf` + 岗位自荐话术（Self-Mkt）+ 溯源底稿并登记投递台账 | [`check_numbers.py`](jd-resume/scripts/check_numbers.py)：数字与红线溯源<br>[`render_resume.py`](jd-resume/scripts/render_resume.py)：单页 `.docx`/`.pdf`/PNG 渲染与 `≥95%` / 半行质感质检 |
| [`portfolio-site`](portfolio-site/SKILL.md) | 动笔前先通过交互式偏好工作室或 4 维访谈定制风格、自定义 `design_tokens` 与互动特效，生成个性化双语网站（含按需 AI 问答、打印排版） | [`preference_ui.py`](portfolio-site/scripts/preference_ui.py)：零依赖交互式设计偏好工作室 + 实时预览<br>[`render_portfolio.py`](portfolio-site/scripts/render_portfolio.py)：多文件/单文件渲染（支持 `--preferences` 与 `design_tokens`）+ `--audit-only` / `--audit-library` 门禁 |
| [`interview-architect`](interview-architect/SKILL.md) | 以面试官视角覆盖求职与申研 7 种备战模式（`full/sprint/deep-dive/mock/debrief/admissions/targeted`） | 纯 Markdown 零脚本依赖，内置 5 份方法论指南、2 份模板与 12 个评估场景（见 [`interview-architect/README.md`](interview-architect/README.md)） |

```text
resume-skills/
├── .github/workflows/
│   └── ci.yml               # 4 条脚本回归测试 + Skill 结构与 Markdown 断链检查
├── experience-library/
│   ├── SKILL.md
│   ├── references/          # conventions.md / card-template.md / narrative-template.md
│   └── scripts/
│       └── export_public_kb.py
├── jd-resume/
│   ├── SKILL.md
│   ├── references/          # conventions.md / english-rules.md / output-template.md / resume-schema.md
│   └── scripts/
│       ├── check_numbers.py
│       └── render_resume.py
├── portfolio-site/
│   ├── SKILL.md
│   ├── references/          # conventions.md / portfolio-schema.md
│   └── scripts/
│       ├── preference_ui.py # 交互式设计偏好工作室 + 实时 Mini-Portfolio 预览
│       └── render_portfolio.py
├── interview-architect/
│   ├── SKILL.md
│   ├── README.md
│   ├── assets/              # intake-template.md / prep-pack-template.md
│   ├── references/          # evidence-and-stories / question-design / domain-playbooks / mock-and-debrief / admissions
│   └── evals/               # scenarios.md
├── docs/                    # README 配图与生成主视觉的 hero.html
├── examples/                # 100% 虚构示例素材库、简历与双语网站，可直接跑通全部四条脚本
│   ├── sample-library/
│   ├── sample-portfolio.json
│   ├── sample-resume.json
│   ├── sample-resume-draft-with-errors.md
│   └── sample-resume-draft.md
├── requirements.txt
├── CHANGELOG.md
└── LICENSE
```

> **4 个 Skill 全部支持零前置单独安装、独立调用**（各自保留独立的 `references/conventions.md` 或全套配套指南，无跨目录脚本硬依赖）：例如只想做个人电子简历网站，只装 `portfolio-site` 并把现有简历发给 AI 即可直接出站；只想练面试，只装 `interview-architect` 即可直接开始。

### 安装 Skill（推荐软链接，拉取更新即生效）

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -s "$(pwd)/experience-library" ~/.claude/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.claude/skills/jd-resume
ln -s "$(pwd)/portfolio-site" ~/.claude/skills/portfolio-site
ln -s "$(pwd)/interview-architect" ~/.claude/skills/interview-architect
```

**Antigravity（全局生效）：**
```bash
mkdir -p ~/.gemini/config/skills
ln -s "$(pwd)/experience-library" ~/.gemini/config/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.gemini/config/skills/jd-resume
ln -s "$(pwd)/portfolio-site" ~/.gemini/config/skills/portfolio-site
ln -s "$(pwd)/interview-architect" ~/.gemini/config/skills/interview-architect
```

其他支持 `SKILL.md` 的 Agent 客户端同理，将需要使用的 Skill 目录链接或复制到对应 `skills` 目录即可。

### 安装脚本依赖（按需）

- `interview-architect`：纯 Markdown Skill，**零脚本依赖**，安装即用。
- `export_public_kb.py` / `preference_ui.py` / `render_portfolio.py`：仅需 **Python 3.9+ 标准库**。
- `check_numbers.py`：校验 `.md / .txt / .docx` 仅需标准库；校验 `.pdf` 需 `PyMuPDF`（或系统自带 `pdftotext`）。
- `render_resume.py`：生成 `.docx` 需 `python-docx`；转单页 `.pdf` 需 LibreOffice（`soffice`）；页数/超链接/纵向填充率验收与 PNG 预览推荐安装 `PyMuPDF` + `Pillow`。

```bash
pip install -r requirements.txt

# macOS 安装 LibreOffice（用于 .docx -> .pdf 与视觉预览）
brew install --cask libreoffice
```

### 用内置虚构示例跑通全部 4 条脚本

```bash
# 1. 白名单导出公网 AI 问答知识包 + 脱敏留存审计报告
python3 experience-library/scripts/export_public_kb.py examples/sample-library \
  -o /tmp/sample_public_kb.md --mode public --audit /tmp/sample_audit.md

# 2. 对简历底稿跑逐处数字、量级与保密红线校验
python3 jd-resume/scripts/check_numbers.py examples/sample-resume-draft.md examples/sample-library

# 2b. 看它怎么报警：故意写错的底稿（禁写目标、保密数据、单位写错）应得到 2 WARN + 1 MISSING
python3 jd-resume/scripts/check_numbers.py examples/sample-resume-draft-with-errors.md examples/sample-library

# 3. 渲染单页 .docx / .pdf / 预览 PNG（含双行居中表头、可点击超链接与 ≥95% 质感自检）
python3 jd-resume/scripts/render_resume.py examples/sample-resume.json \
  -o /tmp/sample_resume.docx --no-photo

# 4. 渲染中英双语 Editorial 电子简历网站
# 4a. 零前置独立模式（默认跑基础公网安全审计，可用 --redact 指定临时敏感词）
python3 portfolio-site/scripts/render_portfolio.py examples/sample-portfolio.json \
  -o /tmp/sample_portfolio_standalone --redact 内部代号北极星

# 4b. 联动素材库模式（叠加素材库全量敏感词与禁用数字审计）
python3 portfolio-site/scripts/render_portfolio.py examples/sample-portfolio.json \
  -o /tmp/sample_portfolio --audit-library examples/sample-library
```

对你自己的素材库首次使用时，先生成白名单配置模板：

```bash
python3 experience-library/scripts/export_public_kb.py 你的经历素材库/ --init-config
```

---

## 五、隐私边界、共创作者与开源协议

### 隐私与安全边界
- **本仓库不含任何真实个人数据**：所有示例、模板和测试用例均为 100% 虚构；用户自己的真实经历素材库、简历母版、证件照、面试准备包与敏感词配置（`公开导出配置.json` 的 `redact_terms`）应放在**本仓库之外**的本地目录中管理。
- **公网导出白名单原则**：`--mode public` 只允许明确配置在 `open` 中的公开文件，以及 `restricted` 文件里显式标注 `🟢` 或 `**公开版（🟢）：**` 的段落进入公网包；上线前仍建议本人通读导出文件并搜索关键敏感词与内部数字。

### 共创作者 / Co-Creators

- **[@qingyangalan16-arch](https://github.com/qingyangalan16-arch)** — 共同作者；主导 `experience-library` 与 `jd-resume` 核心工作流、三把尺子规范、`export_public_kb.py` / `check_numbers.py` / `render_resume.py` 核心脚本与仓库维护。
- **[@ChrissyLing](https://github.com/ChrissyLing)** — 共同作者；贡献双语 Editorial 电子简历网站方案（`portfolio-site` Skill 与 `render_portfolio.py` 隐私审计及静态站渲染）、`interview-architect` 面试架构师 Skill 与 GitHub Actions CI 回归测试体系。

### License

[MIT](LICENSE)
