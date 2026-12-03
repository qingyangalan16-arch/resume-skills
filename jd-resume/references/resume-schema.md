# 结构化简历 JSON 规范（供 `scripts/render_resume.py` 使用）

`render_resume.py` 把一份结构化 JSON 渲染为内置紧凑单页风格的 `.docx` + `.pdf` + 预览 PNG，避免手工反复调 Word 边距或意外跨页破版。

> 下方示例为完全虚构的人物与经历。

## 顶层字段

```json
{
  "lang": "zh",
  "density": "normal",
  "header": {
    "name": "林明",
    "contacts": [
      ["手机：13800000000", "邮箱：linming@example.com"],
      ["个人网站：linming.example.com", "到岗：可实习 4 个月以上，每周 4–5 天"]
    ]
  },
  "sections": [
    {
      "title": "教育经历",
      "type": "education",
      "schools": [
        { "school": "某理工大学", "degree": "软件工程（本科）", "date": "2021/09 - 2025/06" }
      ],
      "details": [
        { "label": "绩点与课程", "text": "3.70/4.0（Top 8%）；核心课：数据结构(95)、数据库原理(94)、概率统计(92)" },
        { "label": "语言与荣誉", "text": "英语六级 580 | 校级奖学金 3 次 | 省大学生程序设计竞赛二等奖" }
      ]
    },
    {
      "title": "实习经历",
      "type": "entries",
      "entries": [
        {
          "title": "某咖啡连锁品牌",
          "date": "2024/06 - 2024/09",
          "role": "运营数字化实习生",
          "meta": "上海",
          "bullets": [
            { "label": "门店排班工具", "text": "访谈 6 位店长梳理排班约束规则，独立搭建接入小时客流的排班原型，在 **3 家门店试点两周**，排班耗时由约半天降至约 1 小时。" }
          ]
        }
      ]
    },
    {
      "title": "核心技能",
      "type": "skills",
      "items": [
        { "label": "数据与工程", "text": "熟练使用 SQL、Python、Excel 与 BI 看板；具备 Web 全栈原型开发与测试能力。" }
      ]
    }
  ]
}
```

## 字段说明

- `lang`：`"zh"` 或 `"en"`。
  - `"zh"`：宋体正文 + 楷体经历标题 + Times New Roman 英文/数字；传入 `--template` 或 `--photo` 时默认放置右上角证件照。
  - `"en"`：全篇 Times New Roman + 斜体职位副标题 + 标准 `• ` 悬挂缩进 bullet；默认**不放证件照**；自动检查是否误混入中文全角标点；可配合 `--page-size letter` 输出北美 Letter 纸张。
- `density`：`"relaxed"` / `"normal"` / `"compact"` / `"tight"`，默认 `"normal"`。刚好溢出 1–3 行时优先删冗余字，其次切 `"compact"`。
- 行内加粗：在任意 `text` 里用 `**加粗词**` 标注结论或数字，每条 bullet 最多加粗 1 处。
- `header.contacts`：支持单行平铺列表（`["手机：...", "邮箱：..."]`）或**双行居中分层列表**（`[["手机：...", "邮箱：..."], ["个人网站：...", "到岗：..."]]`）。双行模式默认在姓名正下方居中排版；带右上角证件照且信息较多时优先用双行，视觉重心更稳、个人网站更醒目。
- 职业照选用：用 `--photo <路径>` 按赛道指定正装照或轻松职业照；英文/外企/海外岗默认 `--no-photo`；若缺少对应风格的职业照，可引导用户补充或按真实相貌约束借助 AI 辅助生成。
- 可点击超链接：`header.contacts` 中的网址/域名项（如 `"个人网站：example.com"` 或 `"https://example.com"`）以及经历 `meta` 中的产品官网/仓库域名，会自动渲染为纯黑无下划线的 Word/PDF 原生可点击链接。
- `sections` 顺序完全由 JSON 决定，可以按 JD 自由切换“项目在前”或“实习在前”。
