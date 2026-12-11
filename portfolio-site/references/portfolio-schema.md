# 结构化个人网站 JSON 规范（供 `scripts/render_portfolio.py` 使用）

`render_portfolio.py` 将一份结构化 `portfolio.json` 渲染为中英双语个性化电子简历网站（输出多文件静态站或 `--single-file` 单文件 HTML），支持 5 套高辨识度主题与 5 种可选互动特效，且内置 `--audit-only` 安全审计门禁。

> 下方示例使用 100% 虚构人物与经历，且仅包含 `🟢` 公开事实。

## 双语字段约定

支持双语展示的文本字段均可使用以下两种格式之一：
- **双语对象**：`{"zh": "中文文案", "en": "English copy"}`（推荐，点击右上角 `中 / EN` 即时切换）。
- **纯字符串**：`"ShiftPilot"`（中英文共用同一文本，例如专有名词、邮箱、网址或纯数字）。

行内加粗：在段落或 bullet 中可使用 `**关键词**` 标出核心结论，渲染器会自动转义 HTML 并转换为 `<strong>关键词</strong>`。

## 顶层结构示例

```json
{
  "theme": "editorial-warm",
  "default_lang": "zh",
  "effects": ["pull-lamp", "slot-machine"],
  "effects_config": {
    "slot_items": [
      { "zh": "一线约束建模", "en": "Frontline Constraint Modeling" },
      { "zh": "SQL & Python 归因", "en": "SQL & Python Analytics" },
      { "zh": "轻量全栈原型", "en": "Full-Stack Prototyping" }
    ],
    "stamp_text": "LM · 2026",
    "lamp_default": "light"
  },
  "meta": {
    "title": { "zh": "林明｜产品与数据分析作品集", "en": "Lin Ming — Product & Analytics Portfolio" },
    "description": { "zh": "聚焦业务痛点拆解与轻量效率工具搭建的个人电子简历。", "en": "Bilingual editorial resume focusing on workflow abstraction and lightweight tools." },
    "monogram": "LM",
    "brand_text": { "zh": "林明", "en": "Lin Ming" }
  },
  "hero": {
    "eyebrow": { "zh": "软件工程 · 运营产品 · 数据分析", "en": "SOFTWARE ENGINEERING / PRODUCT / ANALYTICS" },
    "status": { "zh": "开放 2026 实习与全职机会", "en": "OPEN TO 2026 OPPORTUNITIES" },
    "headline": { "zh": "把一线痛点做成*可验证的工具*", "en": "Turning frontline friction into *verifiable tools*" },
    "name": { "zh": "林明", "en": "Lin Ming" },
    "role": { "zh": "运营产品与商业数据分析", "en": "Operations Product & Business Analytics" },
    "summary": { "zh": "从真实门店与运营流程出发，用 SQL、Python 与轻量 Web 原型把模糊需求拆成可落地的闭环。", "en": "Translating operational bottlenecks into measurable constraints and lightweight web prototypes." },
    "actions": [
      { "label": { "zh": "查看代表经历", "en": "View Experience" }, "href": "#experience", "style": "primary" },
      { "label": { "zh": "代表项目", "en": "Featured Project" }, "href": "#projects", "style": "secondary" }
    ],
    "stats": [
      { "count": 45, "suffix": "", "label": { "zh": "开源项目种子用户", "en": "Seed Users Reached" } },
      { "count": 300, "suffix": "+", "label": { "zh": "数据工作坊参与人次", "en": "Workshop Attendees" } }
    ],
    "portrait": "",
    "portrait_note": { "zh": "基于公开事实库生成 · 🟢 Public Edition", "en": "Compiled from Verified Public Facts · 🟢" },
    "ribbon": [
      { "zh": "需求抽象", "en": "Problem Framing" },
      { "zh": "SQL & Python", "en": "SQL & Python" },
      { "zh": "轻量全栈原型", "en": "Full-Stack Prototyping" }
    ]
  },
  "about": {
    "eyebrow": { "zh": "01 / 关于与教育", "en": "01 / ABOUT & EDUCATION" },
    "title": { "zh": "先理解一线业务，*再写第一行代码*", "en": "Understand the floor, *then ship the tool*" },
    "greeting": { "zh": "你好，我是林明。", "en": "Hello, I'm Lin Ming." },
    "note_kicker": { "zh": "工作方法", "en": "WORKING PRINCIPLE" },
    "note_quote": { "zh": "先验证约束，*再谈规模化*。", "en": "Verify constraints *before scaling*." },
    "paragraphs": [
      { "zh": "擅长从一线业务痛点切入，把模糊的需求拆成可量化的约束规则，并用数据工具或轻量原型快速验证闭环。", "en": "I start from frontline operational pain points, distill ambiguous workflows into measurable rules, and validate quickly with data tools or lightweight prototypes." }
    ],
    "education": [
      {
        "school": { "zh": "某理工大学", "en": "Sample University of Technology" },
        "logo": "",
        "logo_bg": "#ffffff",
        "degree": { "zh": "软件工程 · 本科", "en": "B.Eng. in Software Engineering" },
        "period": "2022/09 — 2026/06",
        "details": [
          { "zh": "GPA 3.72 / 4.0（专业前 8%） · 英语六级 590", "en": "GPA 3.72 / 4.0 (Top 8%) · CET-6 590" },
          { "zh": "荣誉：校级一等奖学金 2 次 · 省大学生程序设计竞赛二等奖", "en": "Honors: 2x First-Class University Scholarship · Provincial Programming Contest 2nd Prize" }
        ]
      }
    ]
  },
  "experience": {
    "eyebrow": { "zh": "02 / 经历时间轴", "en": "02 / EXPERIENCE TIMELINE" },
    "title": { "zh": "在真实场景里*做过什么*", "en": "What I built *in practice*" },
    "lead": { "zh": "以下仅收录可公开的方法论、个人角色与独立作品成果。", "en": "Includes only public methodologies, personal roles, and independent project outcomes." },
    "items": [
      {
        "org": { "zh": "星云咖啡", "en": "Nebula Coffee" },
        "org_short": { "zh": "星云", "en": "NC" },
        "logo": "",
        "logo_bg": "#ffffff",
        "brand_color": "#b7432b",
        "featured": true,
        "role": { "zh": "运营数字化实习生", "en": "Operations Digitalization Intern" },
        "period": "2025/06 — 2025/09",
        "location": { "zh": "上海", "en": "Shanghai" },
        "summary": { "zh": "针对连锁门店手工排班与早高峰出杯瓶颈，搭建规则原型并协助提出错峰排布建议。", "en": "Built a rule-based scheduling prototype and helped diagnose morning-rush bottlenecks." },
        "impact": [
          { "value": "L3", "label": { "zh": "原型独立搭建", "en": "Independent Prototype" } },
          { "count": 2, "suffix": "", "label": { "zh": "试点反馈迭代轮次", "en": "Pilot Feedback Iterations" } }
        ],
        "bullets": [
          { "zh": "针对连锁门店手工排班耗时长且高峰易缺岗的痛点，访谈一线店长梳理排班约束规则，独立使用 Python 与表格脚本搭建接入客流预测曲线的排班生成原型。", "en": "Interviewed store managers to structure scheduling constraints and independently built a Python & spreadsheet prototype connected to hourly traffic curves." },
          { "zh": "结合门店时段订单数据定位早高峰出杯瓶颈，协助运营团队形成高峰人员错峰排布建议。", "en": "Analyzed hourly order timestamps to pinpoint morning-rush bottlenecks and supported staggered staffing recommendations." }
        ],
        "tags": ["Python", "POS 数据分析", "约束建模", "原型试点"]
      }
    ]
  },
  "skills": {
    "eyebrow": { "zh": "03 / 能力结构", "en": "03 / CAPABILITIES" },
    "kicker": { "zh": "方法与工具栈", "en": "TOOLKIT & CRAFT" },
    "display_title": { "zh": "从数据洞察到*轻量上线*", "en": "From Data Insight to *Live Prototype*" },
    "summary": { "zh": "具备 SQL/Python 数据分析与轻量全栈原型能力，明确界定自身边界，用合适工具解决具体问题。", "en": "Combining SQL/Python analytics with pragmatic full-stack prototyping." },
    "index_notes": [
      { "num": "01", "label": { "zh": "拆解约束", "en": "Frame Constraints" } },
      { "num": "02", "label": { "zh": "口径优先", "en": "Verify Metrics" } },
      { "num": "03", "label": { "zh": "快速闭环", "en": "Iterate Fast" } }
    ],
    "categories": [
      {
        "title": { "zh": "数据分析", "en": "Data & Analytics" },
        "description": { "zh": "独立完成指标拆解、漏斗归因与实验复盘。", "en": "Metric decomposition, funnel attribution, and experiment review." },
        "tags": ["SQL", "Python (Pandas)", "Excel", "BI 看板"]
      }
    ]
  },
  "projects": {
    "eyebrow": { "zh": "04 / 独立作品与 AI 问答", "en": "04 / PROJECTS & AI Q&A" },
    "title": { "zh": "把经验沉淀为*公开工具*", "en": "Turning lessons into *public tools*" },
    "lead": { "zh": "独立开源项目与基于公开素材库构建的按需 AI 问答入口。", "en": "Independent open-source tools and an on-demand Q&A assistant backed by public facts." },
    "items": [
      {
        "title": { "zh": "ShiftPilot 轻排班助手", "en": "ShiftPilot — Lightweight Shift Scheduler" },
        "period": "2025/10 — Present",
        "role": { "zh": "独立开发者", "en": "Solo Developer" },
        "summary": { "zh": "面向独立咖啡馆与小型餐饮店长的开源轻量排班 Web 工具。", "en": "Open-source web scheduler built for independent cafés and small restaurants." },
        "metrics": [
          { "count": 45, "suffix": "", "label": { "zh": "首月种子用户", "en": "First-Month Seed Users" } },
          { "count": 18, "suffix": "", "label": { "zh": "有效用户反馈", "en": "Actionable Feedback Items" } },
          { "count": 3, "suffix": "", "label": { "zh": "公开迭代版本", "en": "Public Iterations" } }
        ],
        "bullets": [
          { "zh": "使用 React + TypeScript + Python 独立完成前后端开发与部署，支持自定义 4 类班次模板、工时冲突自动告警与 CSV 一键导出。", "en": "Built and deployed full-stack with React, TypeScript, and Python, supporting 4 shift templates, conflict alerts, and CSV export." }
        ],
        "tags": ["React", "TypeScript", "Python"],
        "links": [
          { "label": { "zh": "访问线上工具", "en": "Live Demo" }, "href": "https://shiftpilot.example.com" }
        ]
      }
    ],
    "ai_assistant": {
      "title": { "zh": "问问公开版「AI 经历助手」", "en": "Ask the Public AI Resume Assistant" },
      "description": { "zh": "知识源仅由 export_public_kb.py --mode public 白名单导出，只含可公开的方法、项目与教育经历，不包含任何雇主内部数据。", "en": "Powered exclusively by allow-listed public facts exported via export_public_kb.py --mode public." },
      "iframe_url": "",
      "launch_label": { "zh": "点击启动 AI 对话", "en": "Launch AI Q&A" },
      "sample_questions": [
        { "zh": "你在 ShiftPilot 里是怎么抽象排班约束的？", "en": "How did you generalize scheduling constraints in ShiftPilot?" },
        { "zh": "做数据分析时如何排查指标异常波动？", "en": "How do you diagnose sudden drops in funnel metrics?" }
      ]
    }
  },
  "gallery": [],
  "contact": {
    "eyebrow": { "zh": "05 / 联系与合作", "en": "05 / CONTACT" },
    "title": { "zh": "欢迎交流*具体问题*", "en": "Good things start *with a conversation*" },
    "summary": { "zh": "欢迎沟通产品实习、数据分析合作或开源工具交流。", "en": "Happy to connect on product internships, analytics projects, or open-source tools." },
    "availability": { "zh": "可随时到岗 · 每周 4–5 天 · 可持续 4 个月以上", "en": "Available immediately · 4–5 days/week · 4+ months" },
    "links": [
      { "label": { "zh": "邮箱", "en": "Email" }, "value": "linming@example.com", "href": "mailto:linming@example.com" },
      { "label": { "zh": "个人主页", "en": "Website" }, "value": "linming.example.com", "href": "https://linming.example.com" },
      { "label": { "zh": "代表项目", "en": "ShiftPilot" }, "value": "shiftpilot.example.com", "href": "https://shiftpilot.example.com" }
    ]
  },
  "footer": {
    "note": { "zh": "本页面所有事实均通过公开白名单校验 · 🟢 Public Facts Only", "en": "Verified against public allow-list · 🟢 Public Facts Only" }
  }
}
```

## 关键字段说明

- `theme`：支持以下 5 套视觉风格底座（命令行 `--theme` 或 `--preferences` 可覆盖此值）：
  - `"editorial-warm"`（默认）：暖纸米白 `#f5f1e9` + 墨紫黑 `#29202d` + 朱砂红 `#b7432b`，衬线大标题 + 拱门人像框。
  - `"editorial-sage"`：暖石白 `#fafaf9` + 森林墨绿 `#29362a` + 鼠尾草绿 `#526546`，柔和圆角卡片。
  - `"studio-noir"`：暗房美术馆深炭黑 `#0e0f12` + 暖象牙白 `#f3efe6` + 琥珀金 `#e2a857`，高对比细边框与矩形哑光画廊卡。
  - `"swiss-bento"`：瑞士网格 Bento 卡片（纯白/浅灰画布 `#f4f5f7` + 国际蓝 `#1d4ed8` + 现代无衬线几何字体与紧凑圆角网格）。
  - `"playful-zine"`：独立 Zine 拼贴撞色（奶油点阵纸底 `#fffaf0` + 珊瑚红/钴蓝/明黄贴纸标签 + 硬核偏移黑框阴影与微倾拼贴张力）。
- `design_tokens`（可选对象）：支持直接在 `portfolio.json` 中定义，或由 `preference_ui.py` 生成的 `preferences.json` 通过 `--preferences` 传入覆盖，打破 5 套固定预设限制：
  - `palette`：自定义 6 色十六进制调色板 `{"background", "surface", "text", "accent", "accent_secondary", "muted"}`。渲染器会依据 `background` 亮度自动计算明暗边框线（`--line` / `--line-strong`）、卡片区分底色（`--bg-card`）、柔和高亮底（`--accent-soft` / `--bg-accent-soft`）以及按钮文字高对比反色（`--btn-primary-text`），确保自定义浅色与深色色板都清晰可读。
  - `typography`：`"editorial-serif"` | `"swiss-sans"` | `"mono-tech"` | `"zine-display"`。
  - `radius`：`0`–`28` 整数像素值，同时推导 `--radius-card`、`--radius-btn` 与人像框圆角。
  - `surface_style`：`"minimal"` | `"elevated"` | `"bordered"` | `"brutalist"`（控制卡片边框与阴影质感）。
  - `density`：`"compact"` | `"balanced"` | `"airy"`（控制区段上下留白与卡片内边距）。
  - `layout`：`"editorial"` | `"bento"` | `"zine"` | `"minimal"`（独立于 `theme` 切换版式骨架）。
- `--preferences <preferences.json>`（CLI 集成）：自动读取 `preference_ui.py` 导出的确认单，应用 `theme_base`（除非 `--theme` 显式覆盖）、深度合并 `design_tokens`、应用 `effects`（除非 `--effects` 显式覆盖）、`language.mode`（`bilingual` / `zh-only` / `en-only`，单语模式自动隐藏 `.lang-switch`）与 `default_lang`、`modules` / `assets` 显隐开关，并将 `assets.uploaded`（个人肖像、画廊照片与机构 Logo）自动复制至输出目录 `images/uploaded/` 并写入相对路径，同时将 `privacy.redact_terms` 与 `privacy.allow_phone` 并入安全审计。
- `default_lang`：`"zh"`（页面初始为 `zh-CN`）或 `"en"`（初始为 `en`）。访客切换后会记录在 `localStorage`。
- `effects`（可选字符串数组）：开启 1–3 个交互特效（命令行 `--effects` 逗号分隔列表可覆盖此值）。可选值（共 10 种）：
  - `"slot-machine"`：首屏机械老虎机 / 翻牌滚轮展示亮点标签，带「摇一摇 / Spin」按钮。
  - `"custom-cursor"`：桌面端平滑跟随定制圆环光标（悬停作品卡提示 `VIEW`，自动在触屏端与 `prefers-reduced-motion` 下隐藏）。
  - `"pull-lamp"`：右上角物理拉绳拉灯开关，一键切换昼/夜工作室氛围并伴随暖光晕。
  - `"stamp"`：右下角专属印章模式按钮，点击画布/卡片可盖下随机微倾角红印签章，支持一键清空。
  - `"polaroid-gallery"`：将 `gallery` 升级为带相纸白边、微倾角与手写风编号的拍立得互动作品墙。
  - `"scroll-progress"`：顶部极细阅读进度光带 + 左下角实时滚动百分比胶囊。
  - `"card-tilt"`：桌面端悬停经历/作品卡片与相框时的 3D 磁吸视差微倾（仅细指针桌面端生效）。
  - `"magnetic-buttons"`：桌面端 `.btn-primary` / `.btn-secondary` / `.lang-switch` 轻吸附指针与弹性回弹微动效。
  - `"typewriter-headline"`：首屏动态打字机标语（支持 `effects_config.typewriter_items`，省略时回退至 `hero.role` 与 `hero.ribbon`）。
  - `"confetti-contact"`：联系区一键复制联系方式 + 品牌色 DOM/CSS 礼花粒子迸发。
- `effects_config`（可选对象）：用于细粒度定制各交互特效参数：
  - `slot_items`：字符串或双语对象数组（如 `[{"zh": "一线约束建模", "en": "Constraint Modeling"}]`）；省略时自动从 `hero.ribbon`、`skills` 标签与 `hero.role` 抽取填充。同样会经过公网隐私与禁用数字审计。
  - `typewriter_items`：字符串或双语对象数组，用于 `typewriter-headline` 循环打印；省略时自动使用 `hero.role` 与 `hero.ribbon`。同样会经过公网隐私与禁用数字审计。
  - `stamp_text`：短签章文字（支持字符串或双语对象，如 `"HG · 2026"` 或 `"LIN MING"`）；省略时默认使用 `meta.monogram` 与品牌名组合。同样会经过公网隐私审计。
  - `lamp_default`：`"light"` 或 `"dark"`（`pull-lamp` 的初始昼夜状态；省略时 `studio-noir` 默认为 `"dark"`，其余 4 套主题默认为 `"light"`）。
- `hero.portrait`：本地相对路径或 `https://` 图片地址；留空 `""` 时自动渲染纯排版几何简标卡片，不会出现破图。
- `about.education[].logo`（可选）：高校校徽/Logo 的本地相对路径（推荐保存在 `images/logos/`）或 `https://` 图片地址（经 `sanitize_url` 校验，拒绝 `javascript:` 等危险协议）；配置后会在教育卡片头部渲染 `44px × 44px` 徽标，留空或省略时保持纯文字头部。
- `about.education[].logo_bg`（可选）：高校 Logo 容器底色（合法 CSS 十六进制色值，默认 `"#ffffff"`），确保深色或透明底 Logo 在暗色主题、`data-lamp="dark"` 下清晰可读。
- `experience.items[].logo`（可选）：公司/机构 Logo 的本地相对路径（推荐保存在 `images/logos/`）或 `https://` 图片地址（经 `sanitize_url` 校验）；配置且有效时渲染 `<img loading="lazy">` 徽标容器（`.exp-brand-logo`），留空或无效时优雅回退为 `org_short` 简称圆标。
- `experience.items[].logo_bg`（可选）：机构 Logo 容器底色（合法 CSS 十六进制色值，默认 `"#ffffff"`），兼容浅色、暗色模式、`featured` 反白卡与打印样式。
- `experience.items[].brand_color`：每段经历时间轴节点与悬浮高亮的主题色（合法 CSS 十六进制色值，如 `"#b7432b"`）。
- `experience.items[].featured`：`true` 时该卡片以深色/重点聚光反白视觉突出展示；打印时自动恢复为白底黑字。
- `projects.ai_assistant.iframe_url`：填入 Dify / Coze / 自定义 Web Chat 的 `https://` 嵌入地址后，页面会渲染按需点击加载按钮（`data-demo-launch`）；留空则渲染说明卡片与示例提问，不产生无效空白 iframe。
- `gallery`：可选作品图集数组（`[{"src": "...", "alt": {...}, "caption": {...}, "number": "01"}]`），非空时自动渲染图集网格（启用 `"polaroid-gallery"` 时呈拍立得相纸墙）与支持 `Esc` 关闭的无障碍 Lightbox。
- `contact.links`：默认仅放邮箱、主页、GitHub/LinkedIn 等公开渠道；请勿在公开网站放入未脱敏的个人手机号。
- `hero.stats` / `experience.items[].impact` / `projects.items[].metrics` 中的 `value` 与 `suffix` 均支持纯字符串或双语对象（例如 `"value": {"zh": "20W+", "en": "200K+"}` 或 `"suffix": {"zh": "W+", "en": "0K+"}`），同时完全向后兼容纯字符串写法。
