# interview-architect

> 面向实习、校招、社招与研究生/商学院招生面试的**证据驱动型面试架构师 Skill**。  
> 从面试官决策视角反推能力要求、项目证据卡、口述答案、业务场景题、模拟面试与多轮复盘迭代。

![interview-architect 面试准备概览](../docs/images/interview-architect.jpg)

---

## 核心特性

1. **7 种按需执行模式**：
   - `full`：完整面试准备包（目标研究、证据矩阵、E-ID 证据卡、Q-ID 题库、追问、训练计划与待确认清单）。
   - `sprint`：临阵冲刺（明日/数小时内面试，直出 P0 必答题、最强故事与短时演练计划）。
   - `deep-dive`：简历深挖（按“事实→个人执行→方法判断→指标验证→权衡局限→反思迁移”六层递进追问）。
   - `mock`：一次一题模拟面试（自适应追问，结束后按行为锚定表给出可操作反馈，不把未观察项判零分）。
   - `debrief`：一面/二面复盘迭代（记录真实被问原题，保留历史 ID，标出 `NEW` / `UPDATED` / `ARCHIVED` 与变更日志）。
   - `admissions`：研究生 / 商学院招生面试适配（项目培养目标、课程与就业核验、Why School / Why Now / Plan B）。
   - `targeted`：单题或单模块定向打磨，不重复生成无关模块。

![模拟面试与实时反馈示意](../docs/images/mock-interview.jpg)

*注：配图右侧终端画面为工作流示意；`interview-architect` 为纯 Markdown Skill，零脚本依赖，安装后即可在对话中直接触发。*

2. **与 `experience-library` / `jd-resume` 无缝联动**：
   - 若已建好经历素材库或投递版简历，直接读取 `export_public_kb.py --mode interview` 导出的私密面试包、`00b_职业叙事与边界.md` 与投递底稿，保证面试口径与简历 100% 同源一致；也可零基础独立使用。
3. **严格防幻觉与信息四分法**：
   - 全程区分 `CONFIRMED`（用户确认）、`VERIFIED`（外部核验）、`INFERRED`（推断）、`MISSING`（缺失待核）。
   - 不编造经历、不夸大个人归属、不虚构指标与“必考真题概率”，缺失数据先给 `[待确认：...]` 与真实安全口述版本。

## 目录结构

```text
interview-architect/
├── SKILL.md                         # 核心工作流、7 种模式与交付验收规范
├── README.md                        # 本说明文档
├── assets/
│   ├── intake-template.md           # 可选轻量输入模板
│   └── prep-pack-template.md        # 完整面试准备包输出模板
├── references/
│   ├── evidence-and-stories.md      # E-ID 证据卡、六层深挖与 STAR+Learning 串题库
│   ├── question-design.md           # Q-ID 题库规范、来源分类、题型骨架与时长估算
│   ├── domain-playbooks.md          # 产品/增长/策略/数据/治理/AI 商业化/研发等差异化框架
│   ├── mock-and-debrief.md          # 模拟面试评分量表与一面→二面复盘迭代规范
│   └── admissions.md                # 研究生/商学院招生面试专项适配指南
└── evals/
    └── scenarios.md                 # 12 个行为验收测试用例
```

## 独立安装

本 Skill 仅包含纯 Markdown 指令与参考模板，**零外部脚本依赖**，既可作为 `resume-skills` 的第 4 个 Skill 联动使用，也可单独安装：

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -s "$(pwd)/interview-architect" ~/.claude/skills/interview-architect
```

**Antigravity：**
```bash
mkdir -p ~/.gemini/config/skills
ln -s "$(pwd)/interview-architect" ~/.gemini/config/skills/interview-architect
```

参见 [SKILL.md](SKILL.md) 了解触发词与完整执行契约。

## 设计原则与适用边界

- **只做真实可辩护的准备**：所有建议基于候选人已有证据或显式缺口补救方案；不替候选人编造故事，不把经验帖传闻当官方题库。
- **隐私与合规边界**：真实简历、录音、内部数据与准备包应在本地/当前会话中使用，不提交到公开仓库；遵守招聘/招生机构对实时辅助与材料保密的规定，不协助任何绕过测评规则的行为。
- **能力边界透明**：无法联网检索或缺失公司/项目内部信息时明确标注 `MISSING` 与核验限制；通用技术规划不替代垂直方向的系统性刷题与代码训练。

## License

[MIT](../LICENSE)
