# resume-skills

[![CI](https://github.com/qingyangalan16-arch/resume-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/qingyangalan16-arch/resume-skills/actions/workflows/ci.yml)

![resume-skills：一个经历素材库，每个岗位一份可溯源的简历](docs/images/hero@2x.png)

**English:** Three agent skills for Claude Code (and other `SKILL.md`-compatible agents). Turn your internships and projects into a sourced **experience library** once, then let the agent tailor a one-page resume for each job description (with every number traced back to its source), generate mock-interview prep, compile an allow-listed public Q&A pack, and render a bilingual Editorial portfolio & electronic resume site.

**中文：** 三个给 AI Agent 用的求职与个人主页 skill。把实习和项目经历整理成一个**带出处的经历素材库**，之后「一库四用」：按 JD 挑经历改写成可溯源单页简历、生成面试追问与动机口径、按白名单导出网站 AI 问答知识包，以及直接生成通过隐私审计的中英双语 Editorial 电子简历网站。

---

## 为什么做这个

找实习、找工作的时候，下面几件事几乎每个人都会遇到：

- **岗位越来越要"垂直经历"。** 投 AI 产品、战略咨询、行研，面试官想看的是同一段实习里**不同的侧面**。一套 bullet 投所有岗位，哪个都不够贴。
- **每投一个岗位都亲手改简历，太累，也容易改坏。** 改到第十版，数字越写越"漂亮"，自己都忘了哪个是真实测过的、哪个是当时随口估的，哪个是公司内部不能外传的。
- **经历散落在各处。** 简历、周报、会议纪要、聊天记录、几版申请文书各写各的，每次都要从头翻，说法还前后不一致。
- **面试准备跟简历脱节。** 简历上写了什么、面试官会怎么追问、为什么想做这个方向，往往是临时现想。

## 它怎么解决

```text
            ┌──▶ jd-resume         按 JD 挑经历、改写、核对数字 ──▶ 单页 .docx / .pdf + 改动说明
            ├──▶ 面试准备           本版简历的追问清单、1 分钟自我介绍、动机口径
经历素材库  ├──▶ portfolio-site    读取 🟢 公开事实 + 隐私审计 ──▶ 中英双语 Editorial 电子简历网站
（只建一次）└──▶ export_public_kb   白名单导出 ──▶ 个人网站"问问 AI 版的我"知识包
```

1. **先建一个"经历数据仓库"（`experience-library`）。** AI 读你给的简历、工作文件和口述，把每段经历按"解决了什么问题"拆成模块卡片。每条事实标三样东西：
   - **证据等级** A/B/C/P：有文件、有口述、说法冲突、还是只是估算或目标；
   - **保密级别** 🟢🟡🔴：能公开、简历里只写约数、绝对不外用；
   - **动词力度** L1/L2/L3：了解、参与、负责，防止把"参与"写成"主导"。
2. **每次投递只要贴 JD（`jd-resume`）。** AI 拆解岗位要求，从库里挑最贴的模块、排顺序、改写 bullet，渲染成单页简历，同时给出：
   - 覆盖表：JD 的每条要求用了哪段经历，哪些是缺口；
   - 面试追问清单 + 只围绕这版简历的自我介绍和动机口径；
   - 投递台账：接到面试时能立刻找到当时投的是哪一版。
3. **数字过一道自动核对（`check_numbers.py`）。** 简历里每个数字都要在库里找到一手出处，单位也要对得上；写了禁用的估算值或保密数据会直接报警（见上图）。
4. **同一个库还能导出个人网站的 AI 问答包与双语电子简历网站（`portfolio-site`）。** 白名单导出只收明确标为 `🟢` 可公开的内容；`render_portfolio.py` 生成 6 段式 Editorial 中英双语网页（支持按需加载 AI 问答嵌入与打印版式），并在输出前强制审计 `redact_terms`、未授权手机号及禁用数字。

## 装好以后怎么用

不需要记命令，直接对 Agent 说：

| 你说 | 它做 |
|---|---|
| "把这几份简历和实习材料整理成经历素材库" | 建库、拆模块、标注三把尺子，并追问缺的关键信息 |
| "这是一份 JD，按这个岗位出一版投递简历" | 完整流程：拆 JD → 选经历 → 改写 → 核对数字 → 单页 PDF + 改动说明 |
| "这个岗位我该突出什么？" | 轻量模式：直接在对话里给建议，不生成文件 |
| "根据这版简历，给我列面试官可能追问的问题" | 面试追问清单 + 回答要点 |
| "我为什么想做 AI 产品？帮我理一下动机" | 只基于你说过的经历整理动机口径，不替你编 |
| "导出个人网站用的公开问答包" | 白名单导出 + 审计报告，告诉你哪些内容没放出去 |
| "把素材库做成中英双语个人主页 / 电子简历网站" | 只读取 `🟢` 公开事实并跑隐私与禁写数字审计，生成 6 段式 Editorial 双语网页与按需 AI 问答入口 |

## 示例效果

下图由 `examples/` 里的**完全虚构**数据生成：`render_resume.py` 渲染的单页简历，其中 31 个数字全部能在示例素材库里找到出处。

<img src="docs/images/sample-resume.png" alt="示例单页简历" width="560">

## 包含的 Skills

| Skill | 做什么 | 内置脚本 |
|---|---|---|
| [`experience-library`](experience-library/SKILL.md) | 从简历、工作文件、会议纪要、个人网站和口述中抽取事实，拆成模块卡片并标注三把尺子；维护跨赛道叙事与面试总控卡（`00b_职业叙事与边界.md`），主动追问高价值的缺失经历 | [`export_public_kb.py`](experience-library/scripts/export_public_kb.py)：公网问答包白名单导出 + 私密模拟面试包 + 审计报告 |
| [`jd-resume`](jd-resume/SKILL.md) | 四层拆解 JD，按赛道挑经历、排顺序、改写中/英文 bullet；输出可编辑 `.docx` + 单页 `.pdf` + 覆盖/溯源底稿、本版专属面试准备，并登记投递台账；简单问题走轻量模式 | [`check_numbers.py`](jd-resume/scripts/check_numbers.py)：逐处数字、单位与红线溯源<br>[`render_resume.py`](jd-resume/scripts/render_resume.py)：单页 `.docx`/`.pdf`/PNG 渲染与单页检查 |
| [`portfolio-site`](portfolio-site/SKILL.md) | 只读取 `🟢` 公开事实与 `09_教育与技能.md` 公开链接，生成 6 段式 Editorial 中英双语个人电子简历与作品集网站（支持暖纸/鼠尾草双主题、连续时间轴、按需 AI 问答 iframe 与打印排版） | [`render_portfolio.py`](portfolio-site/scripts/render_portfolio.py)：零依赖生成多文件或 `--single-file` 静态站 + `--audit-library` 隐私与禁用数字门禁 |

## 目录结构

```text
resume-skills/
├── .github/workflows/
│   └── ci.yml               # 4 条内置脚本正/负例回归测试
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
│       └── render_portfolio.py
├── docs/                    # README 用图与生成主视觉的 hero.html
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

> 三个 skill 目录下各自保留一份独立的 `references/conventions.md`，确保只安装其中任意一个 skill 时也能独立工作。

## 安装

### 1. 安装 Skill（推荐软链接，更新仓库即生效）

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -s "$(pwd)/experience-library" ~/.claude/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.claude/skills/jd-resume
ln -s "$(pwd)/portfolio-site" ~/.claude/skills/portfolio-site
```

**Antigravity（全局生效）：**
```bash
mkdir -p ~/.gemini/config/skills
ln -s "$(pwd)/experience-library" ~/.gemini/config/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.gemini/config/skills/jd-resume
ln -s "$(pwd)/portfolio-site" ~/.gemini/config/skills/portfolio-site
```

其他支持 `SKILL.md` 的 Agent 客户端同理，将 `experience-library/`、`jd-resume/` 与 `portfolio-site/` 链接或复制到对应 skills 目录即可。

### 2. 安装脚本依赖（按需）

- `export_public_kb.py`：仅需 Python 3.9+ 标准库。
- `render_portfolio.py`：仅需 Python 3.9+ 标准库。
- `check_numbers.py`：校验 `.md / .txt / .docx` 仅需标准库；校验 `.pdf` 需 `PyMuPDF`（或系统自带 `pdftotext`）。
- `render_resume.py`：生成 `.docx` 需 `python-docx`；自动转单页 `.pdf` 需 LibreOffice（`soffice`）；页数/超链接/纵向填充率验收与 PNG 预览推荐安装 `PyMuPDF` + `Pillow`。

```bash
pip install -r requirements.txt

# macOS 安装 LibreOffice（用于 .docx -> .pdf 与视觉预览）
brew install --cask libreoffice
```

## 快速试用（基于虚构 `examples/`）

克隆仓库后，可直接用内置的 100% 虚构示例数据跑通全部四条脚本：

```bash
# 1. 白名单导出公网 AI 问答知识包 + 脱敏留存审计报告
python3 experience-library/scripts/export_public_kb.py examples/sample-library \
  -o /tmp/sample_public_kb.md --mode public --audit /tmp/sample_audit.md

# 2. 对简历底稿跑逐处数字、量级与保密红线校验
python3 jd-resume/scripts/check_numbers.py examples/sample-resume-draft.md examples/sample-library

# 2b. 看它怎么报警：故意写错的底稿（禁写目标、保密数据、单位写错）应得到 2 WARN + 1 MISSING
python3 jd-resume/scripts/check_numbers.py examples/sample-resume-draft-with-errors.md examples/sample-library

# 3. 渲染单页 .docx / .pdf / 预览 PNG（含双行居中表头与可点击超链接）
python3 jd-resume/scripts/render_resume.py examples/sample-resume.json \
  -o /tmp/sample_resume.docx --no-photo

# 4. 渲染中英双语 Editorial 电子简历网站（先过隐私与禁写数字审计）
python3 portfolio-site/scripts/render_portfolio.py examples/sample-portfolio.json \
  -o /tmp/sample_portfolio --audit-library examples/sample-library
```

对你自己的素材库首次使用时，先生成白名单配置模板：

```bash
python3 experience-library/scripts/export_public_kb.py 你的经历素材库/ --init-config
```

## 隐私与安全边界

- **本仓库不含任何真实个人数据**：所有示例、模板和测试用例均为 100% 虚构；用户自己的真实经历素材库、简历母版、证件照与敏感词配置（`公开导出配置.json` 的 `redact_terms`）应放在**本仓库之外**的本地目录中管理。
- **公网导出白名单原则**：`--mode public` 只允许明确配置在 `open` 中的公开文件，以及 `restricted` 文件里显式标注 `🟢` 或 `**公开版（🟢）：**` 的段落进入公网包；上线前仍建议本人通读导出文件并搜索关键敏感词与内部数字。

## 共创作者 / Co-Creators

- **[@qingyangalan16-arch](https://github.com/qingyangalan16-arch)** — 共同作者；主导 `experience-library` 与 `jd-resume` 工作流设计、三把尺子规范、`export_public_kb.py` / `check_numbers.py` / `render_resume.py` 核心脚本与仓库维护。
- **[@ChrissyLing](https://github.com/ChrissyLing)** — 共同作者；参与求职工作流共创，沉淀双语 Editorial 电子简历网站方案（`portfolio-site` Skill、`render_portfolio.py` 隐私审计与静态站渲染）及 GitHub Actions CI 回归测试体系。

## License

[MIT](LICENSE)
