# 示例经历素材库（100% 虚构）

本目录用于演示 `experience-library` 与 `jd-resume` 的标准目录结构，并可直接作为三条内置脚本的本地跑通测试输入。所有人物、学校、公司、项目、网址与数字均为完全虚构示例。

## 快速试用

在仓库根目录执行：

```bash
# 1. 白名单导出公网 AI 问答包与审计报告
python3 experience-library/scripts/export_public_kb.py examples/sample-library -o /tmp/sample_public_kb.md --mode public --audit /tmp/sample_audit.md

# 2. 对简历底稿跑数字与红线溯源校验
python3 jd-resume/scripts/check_numbers.py examples/sample-resume-draft.md examples/sample-library

# 3. 渲染单页 .docx / .pdf 与预览 PNG
python3 jd-resume/scripts/render_resume.py examples/sample-resume.json -o /tmp/sample_resume.docx --no-photo
```
