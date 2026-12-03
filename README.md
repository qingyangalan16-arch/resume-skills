# resume-skills

两个面向 AI Agent（Claude Code / Antigravity / Codex 等）的求职与个人知识库 skill：**一次建好唯一事实源，同时支撑「按 JD 生成可溯源单页简历」「进面自述与行为面准备」「个人网站 AI 问答知识包」三种用途。**

核心原则：**简历与问答里的每个数字与动词都能追到来源，既不编造夸大，也不过度删减核心亮点；公网导出默认白名单，未明确标注公开的内容不会外流。**

---

## 包含的 Skills

| Skill | 做什么 | 内置脚本 |
|---|---|---|
| [`experience-library`](experience-library/SKILL.md) | 从简历、工作文件、会议纪要、个人网站和口述中抽取事实，按“问题”拆成模块卡片并标注三把尺子（证据 `A/B/C/P` × 保密 `🟢🟡🔴` × 动词 `L1/L2/L3`）；维护跨赛道叙事总控卡（`00b_职业叙事与边界.md`）、作品集与职业照资产，并主动追问高价值缺失经历 | [`export_public_kb.py`](experience-library/scripts/export_public_kb.py)：公网 AI 问答白名单编译器 + 私密模拟面试导出 + 留存审计报告 |
| [`jd-resume`](jd-resume/SKILL.md) | 四层拆解 JD，高杠杆缺失主动追问，按赛道有选择地挑经历、排顺序、改写中/英文 bullet；自动按赛道路由职业照（外企/英文默认无照片、金融咨询正装、互联网/AI 轻松职业照，缺照可引导 AI 辅助生成）；输出可编辑 `.docx` + 单页 `.pdf` + 覆盖/溯源底稿、本版专属面试自述并登记投递台账（纯定位咨询走轻量模式直接回答） | [`check_numbers.py`](jd-resume/scripts/check_numbers.py)：逐处数字、量级单位与红线溯源校验<br>[`render_resume.py`](jd-resume/scripts/render_resume.py)：单页 `.docx`/`.pdf`/PNG 渲染、双行居中表头、纯黑可点击超链接与单页硬闸门 |

## 架构：单源三用

```text
               ┌──▶ jd-resume        ──▶ 差异化单页 .docx / .pdf + 覆盖/溯源底稿 + 投递台账
经历素材库      ├──▶ 00b 叙事总控卡    ──▶ 分赛道自我介绍、动机逻辑、反定位边界、行为面索引
（唯一事实源）  └──▶ export_public_kb ──▶ 白名单编译的公网 AI 问答包 / 私密模拟面试包
```

## 目录结构

```text
resume-skills/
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
├── examples/                # 100% 虚构示例素材库与简历，可直接跑通全部三条脚本
│   ├── sample-library/
│   ├── sample-resume.json
│   ├── sample-resume-draft-with-errors.md
│   └── sample-resume-draft.md
├── requirements.txt
├── CHANGELOG.md
└── LICENSE
```

> 两个 skill 目录下各自保留一份独立的 `references/conventions.md`，确保只安装其中任意一个 skill 时也能独立工作。

## 安装

### 1. 安装 Skill（推荐软链接，更新仓库即生效）

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -s "$(pwd)/experience-library" ~/.claude/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.claude/skills/jd-resume
```

**Antigravity（全局生效）：**
```bash
mkdir -p ~/.gemini/config/skills
ln -s "$(pwd)/experience-library" ~/.gemini/config/skills/experience-library
ln -s "$(pwd)/jd-resume" ~/.gemini/config/skills/jd-resume
```

其他支持 `SKILL.md` 的 Agent 客户端同理，将 `experience-library/` 与 `jd-resume/` 链接或复制到对应 skills 目录即可。

### 2. 安装脚本依赖（按需）

- `export_public_kb.py`：仅需 Python 3.9+ 标准库。
- `check_numbers.py`：校验 `.md / .txt / .docx` 仅需标准库；校验 `.pdf` 需 `PyMuPDF`（或系统自带 `pdftotext`）。
- `render_resume.py`：生成 `.docx` 需 `python-docx`；自动转单页 `.pdf` 需 LibreOffice（`soffice`）；页数/超链接/纵向填充率验收与 PNG 预览推荐安装 `PyMuPDF` + `Pillow`。

```bash
pip install -r requirements.txt

# macOS 安装 LibreOffice（用于 .docx -> .pdf 与视觉预览）
brew install --cask libreoffice
```

## 快速试用（基于虚构 `examples/`）

克隆仓库后，可直接用内置的 100% 虚构示例数据跑通全部三条脚本：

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
```

对你自己的素材库首次使用时，先生成白名单配置模板：

```bash
python3 experience-library/scripts/export_public_kb.py 你的经历素材库/ --init-config
```

## 隐私与安全边界

- **本仓库不含任何真实个人数据**：所有示例、模板和测试用例均为 100% 虚构；用户自己的真实经历素材库、简历母版、证件照与敏感词配置（`公开导出配置.json` 的 `redact_terms`）应放在**本仓库之外**的本地目录中管理。
- **公网导出白名单原则**：`--mode public` 只允许明确配置在 `open` 中的公开文件，以及 `restricted` 文件里显式标注 `🟢` 或 `**公开版（🟢）：**` 的段落进入公网包；上线前仍建议本人通读导出文件并搜索关键敏感词与内部数字。

## License

[MIT](LICENSE)

---

**English Summary:** Two agent skills built around a Single Source of Truth **experience library**: tailor verified one-page Chinese/English resumes (`.docx` + `.pdf` + clickable links + automated number/red-line auditing + single-page visual verification + application tracker), maintain track-specific interview narratives, and compile an allow-list public knowledge base for a personal-site AI assistant.
