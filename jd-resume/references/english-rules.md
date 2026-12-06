# 英文简历专项规范（English Resume Rules）

当 JD 为英文、外企、港新或海外岗位时，在遵循 `conventions.md` 三把尺子的基础上，叠加以下规则：

## 1. 版式与视觉

- **默认不放证件照**：`render_resume.py` 在 `"lang": "en"` 时自动关闭照片（除非用户明确要求 `--photo`）。
- **字体与符号**：全篇使用 `Times New Roman`；职位/角色副标题用斜体；bullet 用标准 `• ` + 悬挂缩进；顶部联系方式居中对齐。
- **零中文全角标点**：禁止混入 `，。；：（）“”【】、`，日期区间统一用 en-dash `–`（如 `Jun 2026 – Aug 2026` 或 `2026/06 – 2026/08`，全文风格统一）。

## 2. 动词时态与力度映射

- **已结束经历**：一律一般过去时（`Built`, `Analyzed`, `Supported`）。
- **进行中经历**（`Present`）：一般现在时（`Build`, `Iterate`）或已完成的里程碑用过去时（`Launched`）。
- **严格按 L 级别选词，绝不跨级拔高**：
  - **L3（负责 / 独立完成）**：`Built`, `Designed`, `Developed`, `Launched`, `Created`, `Authored`, `Formulated`（仅在确实拍板决策时用 `Led` / `Drove`）。
  - **L2（参与 / 协作 / 撰写部分）**：`Supported`, `Contributed to`, `Assisted with`, `Mapped`, `Analyzed`, `Prepared`, `Co-authored`, `Evaluated`。
  - **L1（了解）**：不单独写成经历 bullet，仅可作为技能栏或面试业务认知。

## 3. 句式与 ATS 友好度

- 每条 bullet 尽量 **1–2 行（18–32 词）**，以强动作动词开头，不出现 `I / My / Responsible for`。
- 公司名、学校名、学位名使用素材库 `09_教育与技能.md` 中确认的官方英文全称（避免同一公司不同版本叫法不一）。
- 金额与单位用标准英文缩写并保持与素材库一致：`$1.5M`, `€200K`, `50+`, `~15`, `20–30%`（不要把人民币直接去掉币种写成美元）。
- 避免复杂多栏文本框和图片文字，确保 ATS 解析出的纯文本顺序与阅读顺序完全一致（`render_resume.py` 输出的单栏无表框段落结构天然 ATS 友好）。

## 4. 英文投递自荐话术（Cover Note / Cold Email）

- 控制在 **100–160 词**（LinkedIn / 微信短版 50–80 词），开篇 1 句交代身份、目标岗位与可用时长，中间用 2–3 条简短 bullet 将 JD 核心需求直接映射到本版简历中的可证产出（保持同样 L 级动词与已核验数字），末尾附个人网站/作品集链接。
- 避免陈词滥调（如 `"I am writing to express my passionate interest..."` / `"I am a fast learner and team player"`），以具体事实与商业关联度开场。
