---
name: portfolio-site
description: 把旧简历（PDF/Word/纯文本）、作品链接与口述，或「经历素材库」里标为 🟢 的公开事实渲染为中英双语 Editorial 个人电子简历与作品集网站（纯 Python 标准库零依赖生成多文件静态站或单文件 HTML，支持双套克制社论风配色、连续时间轴、按需加载 AI 问答嵌入与打印样式）。支持零前置独立使用，也支持联动 experience-library；渲染前默认自动执行基础公网安全审计（拦住 🔴/🚫、未授权手机号及 --redact 自定义敏感词），传入 --audit-library 时叠加素材库全量数字与敏感词溯源。Builds a bilingual Editorial portfolio & electronic resume site standalone from raw resumes/notes or linked to an experience-library, with built-in public-safety auditing.
---

# 双语 Editorial 电子简历网站（独立建站 / 联动素材库双模式）

本 Skill 支持**零前置单独安装使用**，也支持与 `experience-library` 联动，将可公开事实渲染为可直接部署的静态中英双语个人网站（支持多文件 `index.html + styles.css + app.js` 与 `--single-file` 单文件模式）。

## 先判断：独立模式还是联动素材库

- **模式 A｜独立模式（无素材库，零前置直接建站）**：用户只提供了旧简历（PDF / Word / 纯文本）、个人作品链接、照片或口述补充，没有建立 `experience-library`。
  - 直接读取用户给的所有材料，**在整理为 `portfolio.json` 前先行脱敏降级**：把雇主内部业绩（GMV、毛利、达成率、未公开营收/门店数据、同事与客户姓名、未公开方案）降级为公开方法描述，剥离未证实估算与个人手机号；若关键链接、定位或可公开成果缺失且拿不准，向用户确认 1–2 个边界问题。
  - 直接运行 `python3 scripts/render_portfolio.py portfolio.json -o ./dist`（可用 `--redact` 追加雇主内部代号等敏感词），脚本**默认自动执行基础公网安全审计**（拦截 `🔴`/`🚫`、未授权手机号及 `--redact` 词）。
- **模式 B｜联动模式（已有 `experience-library`）**：用户本地已有结构化经历素材库。
  - 若环境里同时安装了 `experience-library`，可先跑白名单导出查看可公开范围；随后读取 `09_教育与技能.md`、`00b_职业叙事与边界.md` 与 `🟢` 事实写入 `portfolio.json`，并带上 `--audit-library <素材库目录>` 运行 `render_portfolio.py`，叠加 `公开导出配置.json`（`redact_terms` / `drop_patterns`）与一手卡片禁写数字红线溯源。

## 开始前先读

- `references/conventions.md`：三把尺子（证据等级 A/B/C/P、保密分级 🟢🟡🔴、动词力度 L1/L2/L3），独立模式下也用它来判定哪些经历能进公网。
- `references/portfolio-schema.md`：网站结构化 JSON（`portfolio.json`）的完整字段规范。
- （仅联动模式）用户素材库的 `09_教育与技能.md`、`00b_职业叙事与边界.md` 与白名单公开导出结果，确保网页文本与公网问答口径同源一致。

## 核心原则：只用可公开（🟢）事实，手机号默认不上公网

1. **严禁越界泄密**：网站只放公开信息（官网/开源项目/公开发布数据）、纯方法论描述与本人独立作品数据。雇主内部经营业绩（🔴）、未公开方案、同事/客户姓名、C/P 级待核或目标估算值一律不进网站。
2. **雇主实习只讲公开版与方法**：引用实习经历时，只写“本人做了什么、用了什么方法、角色边界是什么”，不把内部规模细节或未公开门店/项目代号写进网页。
3. **手机号默认不上公网**：公开网站默认不放个人手机号（优先放邮箱、个人主页、GitHub/作品链接与到岗意向）。只有用户明确要求展示公开工作电话时，才在运行脚本时显式传入 `--allow-phone`。
4. **动词与阶段阶梯对齐**：不把 L2 参与写成 L3 主导，不把 Demo / 小范围试点写成全面上线。

## 6 段式 Editorial 双语网页架构

`scripts/render_portfolio.py` 生成以下 6 个语义清晰、桌面与移动端自适应的版块：

1. **Hero（首屏）**：中英切换器、品牌简标、状态标签、Editorial 衬线主标题（英文）+ 中文简洁副标题、核心一句话定位、关键可公开数字条（支持视口触发 `data-count` 动效）、主/次行动按钮，以及人像框或无图时的几何简标卡片。可选下方能力横幅（Discipline Ribbon）。
2. **About & Education（关于与教育）**：个人自述与核心方法论旁注，搭配教育背景卡片（学校、专业、时间、GPA、核心课程与荣誉）。
3. **Experience Timeline（经历时间轴）**：连续垂直时间轴，支持按机构自定义节点色 `--timeline-color`、重点经历深色反白卡片（`featured: true`）、3 栏关键结果条（Impact Strip）、要点列表与技能标签。
4. **Skills（核心能力矩阵）**：社论式排版导语（Kicker + Display Headline + 方法论索引）配合多栏分类技能标签网格。
5. **Projects & On-Demand AI Q&A（代表作品、可选按需 AI 问答与画廊）**：
   - 代表项目卡片（支持角色、时间、亮点与安全外链）。
   - **按需加载 AI 问答区（`data-demo-launch`）**：支持接入 Dify / Coze / 自建对话机器人的 `iframe_url`。默认仅展示轻量引导卡片与示例提问，**仅当用户点击“启动问答”时才注入 `iframe.src`**，兼顾首屏性能与第三方隐私；未配置 `iframe_url` 时自动渲染公开问答说明卡片。
   - **可选 Showcase 画廊**：配置 `gallery` 时展示作品/视觉图集，并附带支持 `Esc` 键与遮罩点击关闭的无障碍 Lightbox。
6. **Contact & Footer（联系与页脚）**：公开联系入口（邮箱、主页、GitHub/LinkedIn 等）、求职/合作状态说明与精简页脚。

### 排版、动效与打印特性

- **中英文即时切换与字体分离**：右上角切换 `zh-CN` / `en`（即时更新 `document.documentElement.lang`、`document.title` 并持久化到 `localStorage`）。中文模式下自动切换干净的无衬线字体（`Inter, 'Noto Sans SC', sans-serif`）保证信息可读性；英文展示标题与核心数字保留 Editorial 衬线体（`'Cormorant Garamond', Georgia, serif`）。
- **两套内置社论配色**：`editorial-warm`（暖纸米白 `#f5f1e9` + 墨紫黑 `#29202d` + 朱砂红 `#b7432b`）与 `editorial-sage`（暖石白 `#fafaf9` + 森林墨绿 `#29362a` + 鼠尾草绿 `#526546`）。
- **克制且无障碍的动效**：`data-count` 数字递增在 `prefers-reduced-motion: reduce` 下自动退化为静止终值，且同时提供屏幕阅读器可读文本（`.motion-sr-only`）。
- **移动端与 `@media print`**：移动端自动将导航切换为底部悬浮胶囊栏并折叠为单栏卡片；浏览器打印或导出 PDF 时自动隐藏导航、语言开关、嵌入框与画廊，还原为高对比度黑白可打印简历。

## 工作流程

### 1. 盘点并清洗可公开事实
- **独立模式**：直接读取用户发来的旧简历、作品链接和口述补充，对照 `references/conventions.md` 标出可公开事实与需脱敏的雇主内部数据；若有不能上公网的内部代号/项目名，记下来供第 3 步传 `--redact` 兜底拦截。
- **联动模式**（可选，当存在 `experience-library` 时）：可先用其导出脚本确认白名单公网范围，再汇总 `🟢` 事实（如 `export_public_kb.py <素材库目录> -o /tmp/public_kb.md --mode public --audit /tmp/public_audit.md`）。

### 2. 整理 `portfolio.json`
对照 `references/portfolio-schema.md`，把已脱敏的公开事实、教育背景、项目链接与双语文案写入 `portfolio.json`（中英双语字段使用 `{"zh": "...", "en": "..."}`）。不要把 `🔴` 内部业绩、未证实口径或个人手机号写入 JSON。

### 3. 运行安全审计门禁并渲染网站

`render_portfolio.py` **默认必跑基础公网安全审计**（拦截 `🔴`/`🚫`、未传 `--allow-phone` 时的中国大陆 11 位手机号，以及 `--redact` 指定的敏感词）；若传 `--audit-library`，会额外叠加素材库全量敏感词与禁用数字核验。任一阻断项命中即以退出码 `1` 中止生成：

```bash
# 模式 A｜独立模式（零前置，默认自动跑基础公网安全审计；可用 --redact 追加敏感词）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist \
  --theme editorial-warm \
  --redact 内部代号A --redact 某实验店

# 模式 B｜联动素材库模式（叠加素材库 redact_terms / drop_patterns / 禁用数字审计）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist \
  --theme editorial-warm \
  --audit-library <素材库目录>

# 单文件自包含模式（适合直接发预览链接或单文件托管，同样默认执行安全审计）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist/portfolio.html \
  --single-file
```

### 4. 部署上线
- **GitHub Pages**：将多文件输出目录（`index.html`、`styles.css`、`app.js` 及本地图片资源）推送到 `gh-pages` 分支或仓库 `docs/` 目录开启 Pages。
- **Vercel / Netlify**：直接将输出目录作为静态站点根目录部署（无需构建命令，零外部依赖）。
- **单文件分享**：使用 `--single-file` 生成单个 `.html` 文件，可直接本地打开或上传至静态对象存储。

## 容易出错的地方

- **直接把旧简历全文搬上公网而不脱敏**：独立模式下很容易把旧简历里的手机号、内部营收或估算百分比直接写进 `portfolio.json`；务必在建站前先把雇主内部业绩降级为公开方法，并用 `--redact` 兜底敏感词。
- **把 🟡 内部规模约数当成公网事实**：公开网站面向所有人（含前雇主和竞品），雇主实习优先只讲方法、角色与公开口径；联动模式下务必传 `--audit-library` 做全量红线复核。
- **未经点击就自动加载第三方 AI iframe**：会拖慢首屏加载并触发不必要的第三方网络请求；务必保留 `data-demo-launch` 按需加载机制。
- **在中文模式下强行使用高反差衬线体作正文/长标题**：会导致中文屏幕阅读发虚；务必保持中文信息排版使用无衬线字体。
