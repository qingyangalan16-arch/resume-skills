---
name: portfolio-site
description: 把旧简历（PDF/Word/纯文本）、作品链接与口述，或「经历素材库」里标为 🟢 的公开事实渲染为个性化的中英双语电子简历与作品集网站（纯 Python 标准库零依赖支持 5 套高辨识度视觉风格与 5 种可选互动特效，内置公网安全审计；亦支持 --audit-only 单独门禁以便 Agent 手工定制独一无二的 HTML/CSS/JS）。支持零前置独立使用，也支持联动 experience-library。Builds a personalized bilingual portfolio & electronic resume site (5 distinct themes, 5 signature interactive effects, discovery-first workflow, and built-in or --audit-only public-safety auditing).
---

# 个性化双语电子简历与作品集网站（独立建站 / 联动素材库 / 手工定制三模式）

本 Skill 支持**零前置单独安装使用**，也支持与 `experience-library` 联动，将可公开事实转化为**高度个性化、视觉各异**的中英双语个人网站（支持多文件 `index.html + styles.css + app.js` 与 `--single-file` 单文件模式）。

核心原则：**拒绝千篇一律的模板复制**。动笔前必须先完成 4 维风格与互动访谈，再决定直接用 `render_portfolio.py` 组合 5 大风格 + 5 种互动特效快速出站，还是由 Agent 手工精雕专属 HTML/CSS/JS 并通过 `--audit-only` 跑通公网隐私审计门禁。

## Step 0（动笔前必做）：4 维风格与互动访谈（Creative Discovery Brief）

在整理 `portfolio.json` 或编写任何 HTML/CSS/JS 之前，**必须先向用户发起简明清晰的 4 维访谈**（仅当用户已经在首条指令里明确指定了风格、素材资产和互动特效时，才可跳过对应维度）：

1. **视觉风格（Aesthetic Direction）**：让用户从 5 套内置高辨识度风格中选一，或提供自定义色板 / 参考站点截图与链接：
   - `editorial-warm`（暖纸杂志：米白暖纸 `#f5f1e9` + 朱砂红 + 衬线大标题 + 拱门人像框）
   - `editorial-sage`（鼠尾草极简：暖石白 `#fafaf9` + 森林墨绿 + 鼠尾草绿 + 柔和圆角卡片）
   - `studio-noir`（暗房美术馆：深炭黑画廊底 `#0e0f12` + 暖象牙字 + 琥珀金 + 锐利美术馆框线）
   - `swiss-bento`（瑞士网格 Bento 卡片：纯白/浅灰画布 + 国际蓝 `#1d4ed8` + 现代无衬线与模块化 Bento 网格）
   - `playful-zine`（独立 Zine 拼贴撞色：奶油点阵底 + 电光珊瑚红/钴蓝/明黄贴纸标签 + 硬核偏移黑框阴影）
   - *自定义方向*：若用户想要赛博霓虹、建筑蓝图、复古终端或指定参考站，记录其色调、字体与版式偏好，准备走「Agent 手工定制 + `--audit-only` 审计」路线。
2. **照片与内容板块（Assets & Modules）**：
   - 询问用户手头有哪些视觉素材可放入网站：个人肖像（`portrait`）、摄影/海报/项目截图（`gallery`）、机构或个人 Logo，或走纯排版无图路线（几何简标 `monogram`）。
   - **公司 / 高校 Logo 自动搜集指引**：若用户未自带公司/高校 Logo，确认是否由 Agent 自动搜集官方素材——可从企业官网、高校视觉识别/校徽页或 Simple Icons 抓取官方 SVG/PNG Logo 或高清 Favicon，优先下载保存到本地 `images/logos/`（并附带 `images/logos/SOURCES.md` 来源说明），避免依赖脆弱的外部热链；若某机构暂无法确认或获取官方徽标，则留空 `logo`，自动优雅回退为 `org_short` 文字徽标。
   - 确认语言形态：中英双语切换（推荐，默认中文或英文）还是纯单语展示。
   - 确认开启哪些内容板块：关于与教育（About/Edu）、经历时间轴（Timeline）、核心能力矩阵（Skills）、代表作品（Projects）、按需加载 AI 问答（`iframe_url`）、作品画廊（Gallery）及可选个人兴趣/阅读清单。
3. **互动特效菜单（Signature Interactive Effects — 建议选 1–3 个，宁缺毋滥）**：
   - `slot-machine`（🎰 老虎机 / 翻牌滚轮：首屏标签或代表亮点滚动停驻，支持点击「摇一摇 / Spin」重新抽取）
   - `custom-cursor`（✨ 定制鼠标光标：桌面端平滑跟随圆环，悬停作品卡片显示 `VIEW`，悬停按钮/链接高亮吸附；自动避让触屏设备）
   - `pull-lamp`（🏮 物理拉绳拉灯：右上角垂下可点击/下拉的拉绳开关，一拉切昼/夜氛围并带暖光晕）
   - `stamp`（💮 专属印章：角落印章按钮 + 点击画布/卡片可盖下专属旋转红印/个人签章，支持一键清空）
   - `polaroid-gallery`（🎞️ 拍立得/胶片画廊：带相纸白边、微倾角、手写风编号与悬停微抬的互动作品墙）
   - *定制特效*：用户也可提出这 5 项之外的专属互动创意（如视差胶片条、命令行彩蛋、交互式能力雷达等），由 Agent 手工实现。
4. **公网隐私边界**：
   - 确认哪些雇主内部数字、未公开营收/客户/项目代号必须脱敏并写入 `--redact`（或联动 `--audit-library` 拦截）。
   - 确认个人手机号默认不上公网（仅当用户明确要求公开工作电话时才加 `--allow-phone`）。

## 先判断：建站路径与数据来源

- **路径 A｜快速生成（`render_portfolio.py` 5 风格 × 5 特效组合出站）**：
  - 适合希望开箱即用、可重复维护 JSON 数据的用户。把脱敏后的内容与选定的 `theme` / `effects` / `effects_config` 写入 `portfolio.json`，直接用 `render_portfolio.py` 渲染并自动执行隐私安全审计。
- **路径 B｜手工精雕 + `--audit-only` 硬门禁（Bespoke Hand-Crafted）**：
  - 当用户指定了 5 套之外的定制视觉风格、自定义布局或原创交互动画时，**先整理并脱敏 `portfolio.json`（或草稿）跑 `render_portfolio.py --audit-only`** 通过隐私与数字硬门禁，再由 Agent 手工编写独一无二的 HTML/CSS/JS（并在产出前复检静态文本不含敏感词与未授权手机号）。
- **数据来源（独立模式 vs 联动素材库）**：
  - **独立模式（无素材库，零前置）**：直接读取旧简历（PDF / Word / 纯文本）、作品链接、照片与口述补充，先按 `references/conventions.md` 降级雇主内部指标为公开方法描述、剥离手机号，并把内部代号传给 `--redact`。
  - **联动模式（已有 `experience-library`）**：读取白名单导出结果、`09_教育与技能.md`、`00b_职业叙事与边界.md` 与 `🟢` 事实，并传 `--audit-library <素材库目录>` 叠加 `公开导出配置.json` 与一手卡片禁写数字红线溯源。

## 开始前先读

- `references/conventions.md`：三把尺子（证据等级 A/B/C/P、保密分级 🟢🟡🔴、动词力度 L1/L2/L3），独立模式下也用它来判定哪些经历能进公网。
- `references/portfolio-schema.md`：网站结构化 JSON（`portfolio.json`）的完整字段规范（含 5 套 `theme`、`effects` 与 `effects_config`）。
- （仅联动模式）用户素材库的 `09_教育与技能.md`、`00b_职业叙事与边界.md` 与白名单公开导出结果，确保网页文本与公网问答口径同源一致。

## 核心原则：只用可公开（🟢）事实，手机号默认不上公网

1. **严禁越界泄密**：网站只放公开信息（官网/开源项目/公开发布数据）、纯方法论描述与本人独立作品数据。雇主内部经营业绩（🔴）、未公开方案、同事/客户姓名、C/P 级待核或目标估算值一律不进网站。
2. **雇主实习只讲公开版与方法**：引用实习经历时，只写“本人做了什么、用了什么方法、角色边界是什么”，不把内部规模细节或未公开门店/项目代号写进网页。
3. **手机号默认不上公网**：公开网站默认不放个人手机号（优先放邮箱、个人主页、GitHub/作品链接与到岗意向）。只有用户明确要求展示公开工作电话时，才在运行脚本时显式传入 `--allow-phone`。
4. **动词与阶段阶梯对齐**：不把 L2 参与写成 L3 主导，不把 Demo / 小范围试点写成全面上线。

## 6 段式双语网页架构与排版特性

`scripts/render_portfolio.py` 生成以下 6 个语义清晰、桌面与移动端自适应的版块：

1. **Hero（首屏）**：中英切换器、品牌简标、状态标签、主标题与一句话定位、可选 `slot-machine` 滚轮高亮条、关键可公开数字条（支持视口触发 `data-count` 动效）、主/次行动按钮，以及人像框或无图时的几何简标卡片。可选下方能力横幅（Discipline Ribbon）。
2. **About & Education（关于与教育）**：个人自述与核心方法论旁注，搭配教育背景卡片（学校、专业、时间、GPA、核心课程与荣誉）。
3. **Experience Timeline（经历时间轴）**：连续垂直时间轴，支持按机构自定义节点色 `--timeline-color`、重点经历反白卡片（`featured: true`）、关键结果条（Impact Strip）、要点列表与技能标签。
4. **Skills（核心能力矩阵）**：排版导语（Kicker + Display Headline + 方法论索引）配合多栏分类技能标签网格。
5. **Projects & On-Demand AI Q&A（代表作品、可选按需 AI 问答与画廊）**：
   - 代表项目卡片（支持角色、时间、亮点与安全外链）。
   - **按需加载 AI 问答区（`data-demo-launch`）**：支持接入 Dify / Coze / 自建对话机器人的 `iframe_url`。默认仅展示轻量引导卡片与示例提问，**仅当用户点击“启动问答”时才注入 `iframe.src`**，兼顾首屏性能与第三方隐私；未配置 `iframe_url` 时自动渲染公开问答说明卡片。
   - **可选 Showcase / Polaroid 画廊**：配置 `gallery` 时展示作品/视觉图集（叠加 `polaroid-gallery` 可升级为拍立得相纸画廊），并附带支持 `Esc` 键、遮罩点击关闭与当前语言独占显示的无障碍 Lightbox。
6. **Contact & Footer（联系与页脚）**：公开联系入口（邮箱、主页、GitHub/LinkedIn 等）、求职/合作状态说明与精简页脚。

### 排版、动效与打印特性

- **5 套高辨识度内置风格**：`editorial-warm`、`editorial-sage`、`studio-noir`、`swiss-bento`、`playful-zine`，在配色、字体气质、圆角边框、阴影质感、Bento/Zine 布局上各有鲜明识别度；顶部 `.site-header` 自带磨砂玻璃底栏，滚动时不穿字。
- **5 种可组合零依赖特效**：`slot-machine`、`custom-cursor`、`pull-lamp`、`stamp`、`polaroid-gallery`，均使用纯原生 CSS/JS 实现，自动适配 `prefers-reduced-motion: reduce` 与触屏设备。
- **中英文即时切换与字体分离**：右上角切换 `zh-CN` / `en`（即时更新 `document.documentElement.lang`、`document.title` 并持久化到 `localStorage`）。中文模式确保清晰无衬线正文字体可读性；英文展示标题按主题风格匹配衬线或现代几何无衬线字体。
- **移动端与 `@media print`**：移动端自动将导航切换为底部悬浮胶囊栏并折叠为单栏卡片；浏览器打印或导出 PDF 时自动隐藏导航、语言开关、嵌入框、画廊与全部 5 项互动特效（包括印章、拉绳、滚轮与定制光标），还原为高对比度黑白可打印简历。

## 工作流程

### 1. 完成 Step 0 访谈并盘点公开事实
- 按 Step 0 完成 4 维 Creative Discovery Brief，确定视觉风格（5 选 1 或手工定制）、素材资产、1–3 个互动特效及隐私脱敏词。
- **独立模式**：读取旧简历、作品链接和口述补充，对照 `references/conventions.md` 标出可公开事实与需脱敏的雇主内部数据，记下内部代号供 `--redact` 拦截。
- **联动模式**（可选，当存在 `experience-library` 时）：先跑白名单导出查看公网范围（如 `export_public_kb.py <素材库目录> -o /tmp/public_kb.md --mode public --audit /tmp/public_audit.md`），再汇总 `🟢` 事实。

### 2. 整理 `portfolio.json`
对照 `references/portfolio-schema.md`，把已脱敏的公开事实、教育背景、项目链接、`theme`、`effects` 与 `effects_config` 写入 `portfolio.json`（中英双语字段使用 `{"zh": "...", "en": "..."}`）。不要把 `🔴` 内部业绩、未证实口径或个人手机号写入 JSON。

**公司 / 高校 Logo 自动搜集指引**：
- 若用户未提供公司或高校 Logo，可从机构官网、高校官方校徽/VI 页面或 Simple Icons 获取官方 SVG/PNG Logo（或高清 Favicon），统一保存至站点输出目录下的本地 `images/logos/`（写入相对路径如 `"images/logos/<slug>.svg"`），并在 `images/logos/SOURCES.md` 记录来源链接与归属说明，不要直接引用易失效或防盗链的第三方热链。
- 透明底深色 Logo 默认使用 `logo_bg: "#ffffff"`（或按浅色/深色反白 Logo 设为对应十六进制品牌底色），确保在 `studio-noir`、`pull-lamp` 夜间模式与 `featured` 卡片中清晰可见；无法稳定获取官方 Logo 时，直接留空 `logo` 并保留 `org_short` 实现无破图优雅回退。

### 3. 运行安全审计门禁并渲染网站（或手工定制 + `--audit-only`）

`render_portfolio.py` **默认必跑基础公网安全审计**（拦截 `🔴`/`🚫`、未传 `--allow-phone` 时的中国大陆 11 位手机号，以及 `--redact` 指定的敏感词）；若传 `--audit-library`，会额外叠加素材库全量敏感词与禁用数字核验。任一阻断项命中即以退出码 `1` 中止生成：

```bash
# 模式 A｜独立模式：指定主题与 1–3 个互动特效
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist \
  --theme swiss-bento \
  --effects pull-lamp,slot-machine,custom-cursor \
  --redact 内部代号A --redact 某实验店

# 模式 B｜联动素材库模式（叠加素材库 redact_terms / drop_patterns / 禁用数字审计）
python3 scripts/render_portfolio.py portfolio.json \
  -o ./dist \
  --theme studio-noir \
  --effects pull-lamp,stamp \
  --audit-library <素材库目录>

# 模式 C｜只跑审计门禁（--audit-only，不输出文件；适合 Agent 手工定制 HTML/CSS/JS 前做硬门禁校验）
python3 scripts/render_portfolio.py portfolio.json \
  --audit-only \
  --redact 内部代号A \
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

- **跳过 Step 0 直接套默认暖色模板**：导致每位用户的个人主页长相雷同、缺少个人审美与互动记忆点；务必先访谈确定风格、资产与 1–3 个特效。
- **同时堆满 5 个互动特效**：老虎机 + 印章 + 拉绳 + 定制光标 + 拍立得一起上会喧宾夺主；默认建议精选 **1–3 个**与人物气质契合的特效即可。
- **直接把旧简历全文搬上公网而不脱敏**：独立模式下很容易把旧简历里的手机号、内部营收或估算百分比直接写进 `portfolio.json`；务必在建站前先把雇主内部业绩降级为公开方法，并用 `--redact` 兜底敏感词（手工定制 HTML 路线也应先过 `--audit-only`）。
- **把 🟡 内部规模约数当成公网事实**：公开网站面向所有人（含前雇主和竞品），雇主实习优先只讲方法、角色与公开口径；联动模式下务必传 `--audit-library` 做全量红线复核。
- **未经点击就自动加载第三方 AI iframe**：会拖慢首屏加载并触发不必要的第三方网络请求；务必保留 `data-demo-launch` 按需加载机制。
- **在中文模式下强行使用高反差衬线体作正文/长标题**：会导致中文屏幕阅读发虚；务必保持中文信息排版使用无衬线字体。
