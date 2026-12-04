---
name: portfolio-site
description: 把「经历素材库」里标为 🟢 的公开事实渲染为中英双语 Editorial 个人电子简历与作品集网站（纯标准库生成静态 HTML/CSS/JS 或单文件 HTML，支持双套克制社论风配色、连续时间轴、按需加载 AI 问答嵌入与打印样式），并在生成前强制执行隐私与数字红线审计（拦住 redact_terms、drop_patterns、🔴/🚫、未授权手机号及禁用数字）。用户想把素材库做成个人主页、电子简历网站、双语作品集网页、或为网站接入 `export_public_kb.py --mode public` 生成的 AI 问答入口时使用。Builds a bilingual Editorial portfolio & electronic resume site from public (🟢) experience-library facts with an automated privacy/number audit gate.
---

# 素材库 → 双语 Editorial 电子简历网站（一库四用的第 4 出口）

把 `experience-library` 里**明确可公开（🟢）**的事实渲染成可直接部署的静态中英双语个人网站（支持多文件 `index.html + styles.css + app.js` 与 `--single-file` 单文件模式），并与 `export_public_kb.py --mode public` 导出的网站 AI 问答助手联动。

## 开始前先读

- `references/conventions.md`：三把尺子（证据等级 A/B/C/P、保密分级 🟢🟡🔴、动词力度 L1/L2/L3）。
- `references/portfolio-schema.md`：网站结构化 JSON（`portfolio.json`）的完整字段规范。
- 用户素材库的 `09_教育与技能.md`（公开主页/作品链接、教育与技能、官方英文名）、`00b_职业叙事与边界.md`（跨赛道通用内核与阶段阶梯）以及 `export_public_kb.py --mode public` 的输出（网站文本内容必须与公网知识包保持同源、同口径）。

## 核心原则：只用 🟢 公开事实，手机号默认不上公网

1. **严禁越界泄密**：网站内容只能取材于素材库中明确标为 `🟢`（或位于 `公开导出配置.json` `open` 列表且已剔除 `🔴`/`🟡` 分句）的事实。雇主内部经营数据（🔴）、未公开方案、同事/客户姓名、C/P 级待核或目标估算值一律不进网站。
2. **雇主实习只讲公开版与方法**：引用实习经历时，优先使用卡片中的 `**公开版（🟢）：**` 段落与纯方法描述；不把内部规模细节或未公开门店/项目代号写进网页。
3. **手机号默认不上公网**：`09_教育与技能.md` 中标为“不进公网包”的手机号默认不放进网站联系方式（公开网站优先放邮箱、个人主页、GitHub/作品链接与到岗意向）。只有用户明确要求展示公开工作电话时，才在审计时显式传 `--allow-phone`。
4. **动词与阶段阶梯对齐**：不把 L2 参与写成 L3 主导，不把 Demo / 小范围试点写成全面上线。

## 6 段式 Editorial 双语网页架构

`scripts/render_portfolio.py` 生成以下 6 个语义清晰、桌面与移动端自适应的版块：

1. **Hero（首屏）**：中英切换器、品牌简标、状态标签、Editorial 衬线主标题（英文）+ 中文简洁副标题、核心一句话定位、关键可公开数字条（支持视口触发 `data-count` 动效）、主/次行动按钮，以及人像框或无图时的几何简标卡片。可选下方能力横幅（Discipline Ribbon）。
2. **About & Education（关于与教育）**：个人自述与核心方法论旁注，搭配教育背景卡片（学校、专业、时间、GPA、核心课程与荣誉）。
3. **Experience Timeline（经历时间轴）**：连续垂直时间轴，支持按机构自定义节点色 `--timeline-color`、重点经历深色反白卡片（`featured: true`）、3 栏关键结果条（Impact Strip）、要点列表与技能标签。
4. **Skills（核心能力矩阵）**：社论式排版导语（Kicker + Display Headline + 方法论索引）配合多栏分类技能标签网格。
5. **Projects & On-Demand AI Q&A（代表作品、可选按需 AI 问答与画廊）**：
   - 代表项目卡片（支持角色、时间、亮点与安全外链）。
   - **按需加载 AI 问答区（`data-demo-launch`）**：支持接入 Dify / Coze / 自建对话机器人的 `iframe_url`（由 `export_public_kb.py --mode public` 导出的知识库驱动）。默认仅展示轻量引导卡片与示例提问，**仅当用户点击“启动问答”时才注入 `iframe.src`**，兼顾首屏性能与第三方隐私；未配置 `iframe_url` 时自动渲染公开问答说明卡片。
   - **可选 Showcase 画廊**：配置 `gallery` 时展示作品/视觉图集，并附带支持 `Esc` 键与遮罩点击关闭的无障碍 Lightbox。
6. **Contact & Footer（联系与页脚）**：公开联系入口（邮箱、主页、GitHub/LinkedIn 等）、求职/合作状态说明与精简页脚。

### 排版、动效与打印特性

- **中英文即时切换与字体分离**：右上角切换 `zh-CN` / `en`（即时更新 `document.documentElement.lang`、`document.title` 并持久化到 `localStorage`）。中文模式下自动切换干净的无衬线字体（`Inter, 'Noto Sans SC', sans-serif`）保证信息可读性；英文展示标题与核心数字保留 Editorial 衬线体（`'Cormorant Garamond', Georgia, serif`）。
- **两套内置社论配色**：`editorial-warm`（暖纸米白 `#f5f1e9` + 墨紫黑 `#29202d` + 朱砂红 `#b7432b`）与 `editorial-sage`（暖石白 `#fafaf9` + 森林墨绿 `#29362a` + 鼠尾草绿 `#526546`）。
- **克制且无障碍的动效**：`data-count` 数字递增在 `prefers-reduced-motion: reduce` 下自动退化为静止终值，且同时提供屏幕阅读器可读文本（`.motion-sr-only`）。
- **移动端与 `@media print`**：移动端自动将导航切换为底部悬浮胶囊栏并折叠为单栏卡片；浏览器打印或导出 PDF 时自动隐藏导航、语言开关、嵌入框与画廊，还原为高对比度黑白可打印简历。

## 工作流程

### 1. 准备公开事实输入
先对用户的素材库跑一次白名单导出并查看审计报告，确认所有拟上网站的事实均为 `🟢` 且不触碰 `redact_terms`：

```bash
python3 ../experience-library/scripts/export_public_kb.py <素材库目录> \
  -o /tmp/public_kb.md --mode public --audit /tmp/public_audit.md
```

### 2. 整理 `portfolio.json`
对照 `references/portfolio-schema.md`，把 `🟢` 公开事实、教育背景、项目链接与双语文案写入 `portfolio.json`（中英双语字段使用 `{"zh": "...", "en": "..."}`）。不要把 `🔴` 内部业绩、未证实口径或个人手机号写入 JSON。

### 3. 运行强制隐私/数字门禁并渲染网站

在发布或交付前，**必须**带上 `--audit-library` 运行 `render_portfolio.py`：

```bash
# 多文件静态站模式（推荐用于 GitHub Pages / Vercel / Netlify）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist \
  --theme editorial-warm \
  --audit-library <素材库目录>

# 单文件自包含模式（适合直接发预览链接或单文件托管）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist/portfolio.html \
  --single-file \
  --audit-library <素材库目录>
```

`--audit-library` 会执行三项强制门禁（任一命中即以退出码 `1` 阻断发布）：
1. 检查素材库 `公开导出配置.json` 中的 `redact_terms` 与 `drop_patterns`；
2. 检查可见文案中是否残留 `🔴` / `🚫` 标记，以及未经 `--allow-phone` 明确放行的中国大陆 11 位手机号；
3. 检查可见文案里的数字是否命中一手卡片中被标为硬禁令（`🔴` / `🚫` / `不再写` / `估算` / `P` 目标）的数字，并打印逐项审计报告。

### 4. 部署上线
- **GitHub Pages**：将多文件输出目录（`index.html`、`styles.css`、`app.js` 及本地图片资源）推送到 `gh-pages` 分支或仓库 `docs/` 目录开启 Pages。
- **Vercel / Netlify**：直接将输出目录作为静态站点根目录部署（无需构建命令，零外部依赖）。
- **单文件分享**：使用 `--single-file` 生成单个 `.html` 文件，可直接本地打开或上传至静态对象存储。

## 容易出错的地方

- **把简历里的 🟡 约数原封不动搬上公网**：公开网站面向所有人（含前雇主和竞品），雇主实习优先只讲方法、角色与 `**公开版（🟢）：**` 口径。
- **跳过 `--audit-library` 直接部署**：很容易把旧稿里的 `redact_terms`、内部项目代号或手机号顺手发上网。
- **未经点击就自动加载第三方 AI iframe**：会拖慢首屏加载并触发不必要的第三方网络请求；务必保留 `data-demo-launch` 按需加载机制。
- **在中文模式下强行使用高反差衬线体作正文/长标题**：会导致中文屏幕阅读发虚；务必保持中文信息排版使用无衬线字体。
