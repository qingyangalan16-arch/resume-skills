#!/usr/bin/env python3
"""核对简历里的每个数字在素材库里有没有可信出处。

用法：
    python3 check_numbers.py <简历.md|.txt|.docx|.pdf> <素材库目录> [--all] [--strict]

说明：
- 如果 Markdown 文件里有标题含"简历正文"的一节（jd-resume 交付格式），默认只检查该节；加 --all 检查全文。
- 逐次独立检查简历中每一处数字（不做全文合并，防止不同语境下的同数字互相掩护）。
- 同时校验量级单位（% / 万 / 亿 / 倍 / 成 / k / m / bn），防止 12.5 亿写成 12.5 万被放行。
- 优先检索一手经历卡片。00_经历总览 / 00b_职业叙事 / 10_JD_适配索引 / 11_来源索引 / README 等二次汇总文件
  只作旁证（命中时报 CHECK），简历草稿/ / 导出问答包/ / outputs/ / 模板/ 等产出目录完全不读，
  避免"用自己生成的东西证明自己"。
- 表格行按单元格分句：同一行里别的单元格写着"不再写某数字"，不会连累本单元格的数字。
- 同模块/同节内针对该数字的禁用或高风险声明（🔴、不外用、不再写、以后简历不写、禁止误写、
  未测量估算、P 级目标等）具有一票否决权：哪怕同卡片另一行没标风险词，也会报 WARN。

判定结果：
  MISSING  一手卡片中找不到该数字，或量级单位不匹配（退出码 1）
  WARN     命中了禁止/保密/估算/目标类红线（🔴 / 不再写 / 估算 / P 等）（退出码 1）
  CHECK    找到同数字，但上下文较弱、处于待确认口径（C / 待核 / 需核验），或仅见于汇总索引（加 --strict 时退出码 1）
  OK       一手卡片中上下文匹配、单位一致、无红线或待核风险

依赖：.md / .txt / .docx 仅使用 Python 标准库；.pdf 优先使用 PyMuPDF (fitz)，不可用时回退 pdftotext。
"""
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# 硬红线（一票否决 → WARN）：注意不把"估算模型"当成禁令，只抓"是估算/估算值/不再写/🔴/🚫/P目标"
HARD_BAN = re.compile(
    r'🔴|不外用|不再写|以后简历不写|简历不写|不再使用|不要使用|禁止误写|禁止使用|🚫'
    r'|用户已否定|不能写成已达成|不能写成结果|没有测量记录'
    r'|是当时的估算|估算出来|纯估算|估算值|（P）|\(P\)|\bP｜|目标值'
)
# 软提示（需人工确认 → CHECK）
SOFT_CAUTION = re.compile(
    r'待核|待确认|待本人确认|需核验|需确认|待补|未证实|尚未找到|暂未找到|口径待|口径冲突|（C）|\(C\)|\bC｜|自报'
)

# 英语/专业等级考试代码（避免 CET-6 / TEM-8 中的级别数字被当成业务指标）
EXAM_LEVEL = re.compile(r'\b(?:CET|TEM)[-\s]?(?:4|6|8)(?:/[468])?\b', re.I)

# 日期、年份、财年、时间戳（不作为指标核对）
DATE = re.compile(
    r'(?<!\d)(?:19|20)\d{2}\s*[./／\-年]\s*\d{1,2}(?:\s*[./／\-月]\s*\d{1,2})?(?!\d)'
    r'|(?<!\d)(?:19|20)\d{2}(?=\s*(?:年|—|–|-|～|~|/|$|\s|届|级|起))'
    r'|(?<!\d)\d{1,2}\s*[-/]\s*\d{1,2}(?=\s*(?:会议|周会|汇报|送审|上线|结束|离职|前|后|起|—|–|~))'
    r'|\bFY\s?\d{2,4}\b'
    r'|\b\d{1,2}:\d{2}(?::\d{2})?\b',
    re.I,
)
CONTACT = re.compile(
    r'(?:手机|电话|邮箱|微信|到岗|主页|个人网站|作品集|Tel|Phone|Email|Availability|Website|Portfolio|GitHub)\s*[:：]|[\w.+-]+@[\w-]+\.\w+',
    re.I,
)
ZERO_TO_ONE = re.compile(r'(?<!\d)0\s*(?:到|至|-|—|–|→|->)\s*1(?!\d)')
IGNORE_EXACT = {'985', '211'}
SKIP_DIRS = {'简历草稿', 'drafts', 'outputs', '模板', 'templates', '导出问答包', 'exports', '__pycache__'}
DERIVED_INDEX_NAMES = {'README.md', '00_经历总览.md', '10_JD_适配索引.md', '11_来源索引.md'}
DERIVED_PREFIXES = ('00b_',)  # 职业叙事/面试总控卡：从一手卡片汇总而来，不能反过来给数字作证


def is_derived_name(name: str) -> bool:
    return name in DERIVED_INDEX_NAMES or name.startswith(DERIVED_PREFIXES)

SECTION_RESET = re.compile(
    r'^(?:#+\s*)?(?:\*\*)?(?:[\u4e00-\u9fffA-Za-z0-9\s/·&]{0,12}'
    r'(?:经历|背景|技能|荣誉|奖项|研究|竞赛|论文|活动)|'
    r'(?:Education|Experience|Work\s+Experience|Internship|Projects|Research|'
    r'Publications|Skills|Honors|Awards|Activities|Leadership))(?:\*\*)?$',
    re.I,
)

CN_MAP = {'二': '2', '两': '2', '三': '3', '四': '4', '五': '5', '六': '6', '七': '7', '八': '8', '九': '9', '十': '10'}

CJK = re.compile(r'[\u4e00-\u9fff]+')
EN_WORD = re.compile(r'[A-Za-z][A-Za-z0-9_+#-]{2,}')

# 阿拉伯数字 + 可选紧邻量级单位（避免误抓 3C / 3D / v4 / Q4 / S14）
NUM_TOKEN = re.compile(
    r'(?<![A-Za-z\d.])'
    r'(\d+(?:,\d{3})*(?:\.\d+)?)'
    r'(\+)?'
    r'(?:\s*(%|％|亿元|亿美元|亿|万元|万人次|万人|万|千|倍|bn|mn|m|k|w)(?![A-Za-z])(\+)?)?'
    r'(?![A-Za-z\d]|\.\d)',
    re.I,
)
CN_RATIO = re.compile(r'([二两三四五六七八九十]+)(成|倍)')
CN_COUNT = re.compile(r'([二两三四五六七八九十]+)(?:余)?(人|款|篇|套|家|项|期|次)')

STOP_BIGRAMS = {
    '新增', '提升', '下降', '增长', '完成', '实现', '进行', '通过', '基于', '相关',
    '主要', '核心', '产品', '项目', '用户', '数据', '分析', '系统', '内容', '支持',
    '以上', '其中', '以及', '方面', '工作', '能力', '经验', '管理', '设计', '开发',
    '运营', '问题', '方法', '结果', '情况', '参与', '负责', '独立', '团队', '公司',
    '业务', '流程', '功能', '需求', '搭建', '梳理', '优化', '推动', '结合', '面向',
    '使用', '应用', '包括', '提供', '形成', '输出', '累计', '共计', '合计', '平均',
    '一个', '多个', '不同', '关键', '重要', '有效', '持续', '全面', '深度', '基础',
    '模型', '指标', '平台', '方案', '机制', '策略', '研究', '报告', '材料', '文件',
    '后台', '账号', '直播',
}


@dataclass
class ResumeOcc:
    line_no: int
    display: str          # 原文展示，如 "35%" / "12.5亿" / "七成" / "三人"
    core: str             # 归一化数字，如 "35" / "12.5" / "70" / "3"
    unit: str             # 归一化量级单位："" | "%" | "万" | "亿" | "千" | "倍" | "m" | "bn" | "k"
    cn_classifier: str    # 仅中文计数词有值，如 "人" / "款"，用于防止 "3日" 误配 "三人"
    line_text: str
    local_ctx: Set[str]
    entry_ctx: Set[str]


@dataclass
class LibLine:
    rel_path: str
    line_no: int
    section_id: Tuple[str, int]
    section_heading: str
    text: str
    is_derived: bool
    is_pending_file: bool


def normalize_unit(raw_unit: Optional[str]) -> str:
    if not raw_unit:
        return ''
    u = raw_unit.lower().strip()
    if u in {'%', '％', '成'}:
        return '%'
    if u.startswith('亿'):
        return '亿'
    if u.startswith('万') or u == 'w':
        return '万'
    if u == '千':
        return '千'
    if u == '倍':
        return '倍'
    if u in {'m', 'mn'}:
        return 'm'
    if u == 'bn':
        return 'bn'
    if u == 'k':
        return 'k'
    return u


def read_text(path: Path) -> str:
    suf = path.suffix.lower()
    if suf == '.docx':
        with zipfile.ZipFile(path) as z:
            xml_bytes = z.read('word/document.xml')
        root = ET.fromstring(xml_bytes)
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        lines = []
        for p in root.findall('.//w:p', ns):
            parts = []
            for node in p.iter():
                tag = node.tag.split('}')[-1]
                if tag == 't' and node.text:
                    parts.append(node.text)
                elif tag == 'tab':
                    parts.append('  ')
                elif tag == 'br':
                    parts.append('\n')
            txt = ''.join(parts).strip()
            if txt:
                lines.append(txt)
        return '\n'.join(lines)
    if suf == '.pdf':
        try:
            import fitz  # type: ignore
            doc = fitz.open(str(path))
            return '\n'.join(page.get_text('text') for page in doc)
        except ImportError:
            pdftotext = shutil.which('pdftotext')
            if pdftotext:
                res = subprocess.run([pdftotext, str(path), '-'], capture_output=True, text=True, check=True)
                return res.stdout
            raise RuntimeError('读取 PDF 需要安装 PyMuPDF (fitz) 或 pdftotext，也可以直接传入 .docx / .md 文件。')
    return path.read_text(encoding='utf-8', errors='ignore')


def extract_resume_body(text: str) -> Tuple[str, bool]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r'^(#+)\s.*简历正文', line)
        if m:
            level, body = len(m.group(1)), []
            for l2 in lines[i + 1:]:
                h = re.match(r'^(#+)\s', l2)
                if h and len(h.group(1)) <= level:
                    break
                body.append(l2)
            return '\n'.join(body), True
    return text, False


def extract_words(snippet: str) -> Set[str]:
    words: Set[str] = {w.lower() for w in EN_WORD.findall(snippet)}
    for run in CJK.findall(snippet):
        for i in range(len(run) - 1):
            bg = run[i:i + 2]
            if bg not in STOP_BIGRAMS:
                words.add(bg)
    return words


def is_entry_header(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 95:
        return False
    if re.match(r'^(?:[-*•]\s*)?(?:\*\*)?[\u4e00-\u9fffA-Za-z0-9\s/（）()]{2,14}[：:]', s):
        return False
    if s.startswith(('- ', '* ', '• ')):
        return False
    if any(k in s for k in (
        '｜', '|', '202', '201', '至今', 'Present', 'App', '大学', 'University', '学院',
        '公司', '集团', '科技', '实验室', '研究所', '事务所', '证券', '银行', '实习', '项目',
        'Inc', 'Ltd', 'Corp', 'Lab',
    )):
        return True
    return False


def extract_occurrences(text: str) -> List[ResumeOcc]:
    """逐行逐处抽取简历中的数字，不做跨处合并。"""
    occs: List[ResumeOcc] = []
    current_entry_ctx: Set[str] = set()

    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        if CONTACT.search(line):
            continue
        if SECTION_RESET.match(line):
            current_entry_ctx = set()
            continue
        if is_entry_header(line):
            current_entry_ctx = extract_words(line)

        clean = DATE.sub(lambda m: ' ' * len(m.group(0)), line)
        clean = ZERO_TO_ONE.sub(lambda m: ' ' * len(m.group(0)), clean)
        clean = EXAM_LEVEL.sub(lambda m: ' ' * len(m.group(0)), clean)

        line_hits: List[Tuple[int, int, str, str, str, str]] = []
        occupied: List[Tuple[int, int]] = []

        for m in NUM_TOKEN.finditer(clean):
            core = m.group(1).replace(',', '')
            plus = m.group(2) or ''
            raw_unit = m.group(3) or ''
            post_plus = m.group(4) or ''
            unit = normalize_unit(raw_unit)
            if not core or core in IGNORE_EXACT:
                continue
            if core in {'0', '1'} and not unit:
                continue
            if core.isdigit() and len(core) >= 7:
                continue
            if m.start() == 0 and line[m.end():m.end() + 1] in {'.', '、'}:
                continue
            display = f'{core}{plus}{raw_unit}{post_plus}'
            line_hits.append((m.start(), m.end(), display, core, unit, ''))
            occupied.append((m.start(), m.end()))

        for m in CN_RATIO.finditer(clean):
            if any(a <= m.start() < b for a, b in occupied):
                continue
            cn_num, suf = m.group(1), m.group(2)
            if cn_num not in CN_MAP:
                continue
            if suf == '成':
                core, unit = CN_MAP[cn_num] + '0', '%'
            else:
                core, unit = CN_MAP[cn_num], '倍'
            line_hits.append((m.start(), m.end(), m.group(0), core, unit, ''))
            occupied.append((m.start(), m.end()))

        for m in CN_COUNT.finditer(clean):
            if any(a <= m.start() < b for a, b in occupied):
                continue
            cn_num, clf = m.group(1), m.group(2)
            if cn_num not in CN_MAP:
                continue
            line_hits.append((m.start(), m.end(), m.group(0), CN_MAP[cn_num], '', clf))
            occupied.append((m.start(), m.end()))

        line_hits.sort(key=lambda x: x[0])
        for start, end, display, core, unit, clf in line_hits:
            win = line[max(0, start - 20):min(len(line), end + 20)]
            occs.append(ResumeOcc(
                line_no=line_no,
                display=display,
                core=core,
                unit=unit,
                cn_classifier=clf,
                line_text=line,
                local_ctx=extract_words(win),
                entry_ctx=set(current_entry_ctx),
            ))
    return occs


def load_library(lib: Path) -> Tuple[List[LibLine], Dict[Tuple[str, int], List[LibLine]]]:
    md_files = [
        f for f in sorted(lib.rglob('*.md'))
        if not f.name.startswith('._') and not (SKIP_DIRS & set(f.relative_to(lib).parts[:-1]))
    ]
    has_primary = any(
        not is_derived_name(f.name) and '待确认' not in f.name
        for f in md_files
    )

    all_lines: List[LibLine] = []
    sections: Dict[Tuple[str, int], List[LibLine]] = {}
    for f in md_files:
        rel = str(f.relative_to(lib))
        is_derived = has_primary and is_derived_name(f.name)
        is_pending = '待确认' in f.name
        sec_idx = 0
        sec_heading = f.stem
        for i, line in enumerate(f.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            if re.match(r'^#{1,3}\s+', line):
                sec_idx += 1
                sec_heading = re.sub(r'^#+\s+', '', line).strip()
            sid = (rel, sec_idx)
            ll = LibLine(
                rel_path=rel,
                line_no=i,
                section_id=sid,
                section_heading=sec_heading,
                text=line,
                is_derived=is_derived,
                is_pending_file=is_pending,
            )
            all_lines.append(ll)
            sections.setdefault(sid, []).append(ll)
    return all_lines, sections


def build_search_regex(occ: ResumeOcc) -> re.Pattern:
    """构造在素材库中查找指定数字的正则；支持千分位逗号、全半角百分号和同义中文表达。"""
    int_part, *dec_part = occ.core.split('.')
    if len(int_part) >= 4 and int_part.isdigit():
        rev = int_part[::-1]
        chunks = [rev[i:i + 3][::-1] for i in range(0, len(rev), 3)][::-1]
        num_pat = ',?'.join(chunks) + (r'\.' + re.escape(dec_part[0]) if dec_part else '')
    else:
        num_pat = re.escape(occ.core)

    alts = [r'(?<![\d.])' + num_pat + r'(?![\d]|\.\d)']
    if occ.unit == '%' and len(occ.core) == 2 and occ.core.endswith('0'):
        rev_cn = {v: k for k, v in CN_MAP.items() if k != '两'}
        if occ.core[0] in rev_cn:
            alts.append(rev_cn[occ.core[0]] + '成')
    elif occ.cn_classifier and occ.core in set(CN_MAP.values()):
        # 仅当简历写的是中文计数词（如 "三人"）时，兼容匹配 "三人" 或 "3 人"
        cn_chars = ''.join(k for k, v in CN_MAP.items() if v == occ.core)
        alts.append(f'[{cn_chars}](?:余)?{re.escape(occ.cn_classifier)}')
    return re.compile('|'.join(alts))


def unit_matches_in_line(occ: ResumeOcc, line: str, pat: re.Pattern) -> Tuple[bool, bool]:
    """返回 (数字是否出现, 单位是否兼容)。"""
    matches = list(pat.finditer(line))
    if not matches:
        return False, False
    if not occ.unit:
        return True, True
    for m in matches:
        tail = line[m.end():m.end() + 10]
        if m.group(0).endswith('成') and occ.unit == '%':
            return True, True
        if m.group(0).endswith('倍') and occ.unit == '倍':
            return True, True
        um = re.match(r'^\+?\s*(%|％|亿元|亿美元|亿|万元|万人次|万人|万|千|倍|bn|mn|m|k|w)(?![A-Za-z])', tail, re.I)
        lib_unit = normalize_unit(um.group(1)) if um else ''
        if lib_unit == occ.unit:
            return True, True
        # 兼容区间或斜杠合并写法：如 "30%—45%" 或 "30/45%"
        if occ.unit == '%' and re.search(r'^\s*[—–\-/~～]\s*\d+(?:\.\d+)?\s*[%％]', tail):
            return True, True
    return True, False


def score_match(occ: ResumeOcc, ll: LibLine, sections: Dict[Tuple[str, int], List[LibLine]]) -> Tuple[int, int]:
    """返回 (总相关度分, 本行局部命中词数)。"""
    sec_lines = sections[ll.section_id]
    idx = next((k for k, x in enumerate(sec_lines) if x.line_no == ll.line_no), 0)
    neighbor_text = ' '.join(
        x.text for x in sec_lines[max(0, idx - 1):min(len(sec_lines), idx + 2)]
    ).lower()
    heading_text = (ll.section_heading + ' ' + ll.rel_path).lower()
    line_low = ll.text.lower()

    local_line_hits = sum(1 for w in occ.local_ctx if w in line_low)
    local_neigh_hits = sum(1 for w in occ.local_ctx if w in neighbor_text)
    entry_hits = sum(1 for w in occ.entry_ctx if w in heading_text or w in neighbor_text)
    total = local_line_hits * 3 + local_neigh_hits + entry_hits * 2
    return total, local_line_hits


def clause_ban_hit(line: str, pat: re.Pattern) -> Optional[str]:
    """按分句（；/。/表格单元格 |）检查与数字同分句的硬禁令，避免同行另一半的 🔴 误伤 🟢 项。"""
    # 如果整行以 🚫 / 🔴 / **🚫 开头且没有 🟢 分句，整行生效
    stripped = line.lstrip('-*• \t')
    if re.match(r'^(?:\*\*)?(?:🚫|🔴)', stripped) and '🟢' not in line:
        m = HARD_BAN.search(line)
        return m.group(0) if m else None
    for clause in re.split(r'[；;。|]', line):
        if pat.search(clause):
            m = HARD_BAN.search(clause)
            if m:
                return m.group(0)
    return None


def section_has_ban_for_number(occ: ResumeOcc, ll: LibLine, pat: re.Pattern,
                               sections: Dict[Tuple[str, int], List[LibLine]]) -> Optional[Tuple[int, str]]:
    """检查同一节内是否有针对该数字的硬禁令（即使本行没写风险词）。"""
    hit = clause_ban_hit(ll.text, pat)
    if hit:
        return ll.line_no, hit
    if HARD_BAN.search(ll.section_heading):
        return sections[ll.section_id][0].line_no, HARD_BAN.search(ll.section_heading).group(0)
    for other in sections[ll.section_id]:
        if other.line_no == ll.line_no:
            continue
        if pat.search(other.text):
            other_hit = clause_ban_hit(other.text, pat)
            if other_hit:
                return other.line_no, other_hit
    return None


def section_has_caution(ll: LibLine, pat: re.Pattern,
                        sections: Dict[Tuple[str, int], List[LibLine]]) -> Optional[Tuple[int, str]]:
    if SOFT_CAUTION.search(ll.text) and '✅' not in ll.text:
        return ll.line_no, SOFT_CAUTION.search(ll.text).group(0)
    hm = SOFT_CAUTION.search(ll.section_heading)
    if hm and '✅' not in ll.section_heading and '✅' not in ll.text:
        return sections[ll.section_id][0].line_no, hm.group(0)
    for other in sections[ll.section_id]:
        if other.line_no == ll.line_no or '✅' in other.text:
            continue
        if pat.search(other.text) and SOFT_CAUTION.search(other.text):
            return other.line_no, SOFT_CAUTION.search(other.text).group(0)
    return None


def check_pending_conflict(occ: ResumeOcc, pat: re.Pattern, pending_lines: List[LibLine],
                           sections: Dict[Tuple[str, int], List[LibLine]]) -> Optional[Tuple[str, int]]:
    """检查该数字是否在 12_待确认口径.md 的未解决项中被提及（跳过行首题号，要求本行局部上下文直接命中）。"""
    for pl in pending_lines:
        if '✅' in pl.text:
            continue
        # 去掉行首有序列表题号（如 "9. 示例事项…"），避免题号被当成指标数字误撞
        body_text = re.sub(r'^\s*\d+[.、]\s*', '', pl.text)
        found, unit_ok = unit_matches_in_line(occ, body_text, pat)
        if not (found and unit_ok):
            continue
        total, local_hits = score_match(occ, pl, sections)
        if local_hits >= 1 and total >= 4:
            return pl.rel_path, pl.line_no
    return None


def evaluate(occ: ResumeOcc, primary_lines: List[LibLine], derived_lines: List[LibLine],
             pending_lines: List[LibLine], sections: Dict[Tuple[str, int], List[LibLine]]):
    pat = build_search_regex(occ)

    unit_matched: List[Tuple[int, int, LibLine]] = []
    unit_mismatched: List[LibLine] = []

    for ll in primary_lines:
        found, unit_ok = unit_matches_in_line(occ, ll.text, pat)
        if not found:
            continue
        if unit_ok:
            total, local_hits = score_match(occ, ll, sections)
            unit_matched.append((total, local_hits, ll))
        else:
            unit_mismatched.append(ll)

    unit_matched.sort(key=lambda x: (x[0], x[1]), reverse=True)
    relevant = [item for item in unit_matched if item[0] >= 3 and item[1] >= 1]
    if not relevant:
        relevant = [item for item in unit_matched if item[0] >= 4]

    if relevant:
        best_sc = relevant[0][0]
        # 只在最相关的候选（得分不低于最高分的 65%，且归属同卡片优先）里执行一票否决
        top_candidates = [item for item in relevant if item[0] >= max(3, int(best_sc * 0.65))]
        for _, _, ll in top_candidates:
            ban = section_has_ban_for_number(occ, ll, pat, sections)
            if ban:
                ban_line, ban_kw = ban
                return 'WARN', f'{ll.rel_path}:{ban_line}（{ban_kw}）'

        best_ll = relevant[0][2]
        caut = section_has_caution(best_ll, pat, sections)
        if caut:
            c_line, c_kw = caut
            return 'CHECK', f'{best_ll.rel_path}:{c_line}（{c_kw}）'
        pend = check_pending_conflict(occ, pat, pending_lines, sections)
        if pend:
            return 'CHECK', f'{best_ll.rel_path}:{best_ll.line_no}（见 {pend[0]}:{pend[1]}）'
        return 'OK', f'{best_ll.rel_path}:{best_ll.line_no}'

    if unit_matched:
        _, _, ll = unit_matched[0]
        ban = section_has_ban_for_number(occ, ll, pat, sections)
        if ban:
            return 'WARN', f'{ll.rel_path}:{ban[0]}（{ban[1]}）'
        return 'CHECK', f'{ll.rel_path}:{ll.line_no}（上下文弱，需人工核对）'

    if unit_mismatched:
        best_mm = max(unit_mismatched, key=lambda l: score_match(occ, l, sections)[0])
        if score_match(occ, best_mm, sections)[0] >= 2:
            return 'MISSING', f'单位不符（参考 {best_mm.rel_path}:{best_mm.line_no}）'

    for dl in derived_lines:
        found, unit_ok = unit_matches_in_line(occ, dl.text, pat)
        if found and unit_ok and score_match(occ, dl, sections)[0] >= 3:
            return 'CHECK', f'{dl.rel_path}:{dl.line_no}（仅见于汇总索引，缺一手卡片）'

    return 'MISSING', '—'


def main():
    flags = {a for a in sys.argv[1:] if a.startswith('--')}
    pos = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(pos) != 2:
        print(__doc__)
        sys.exit(2)

    resume_path, lib_path = Path(pos[0]), Path(pos[1])
    try:
        raw_text = read_text(resume_path)
    except Exception as e:
        print(f'读取简历失败：{e}', file=sys.stderr)
        sys.exit(2)

    if '--all' not in flags:
        text, extracted = extract_resume_body(raw_text)
        if extracted:
            print('（只检查"简历正文"一节；加 --all 检查全文）\n')
    else:
        text = raw_text

    all_lines, sections = load_library(lib_path)
    primary_lines = [l for l in all_lines if not l.is_derived and not l.is_pending_file]
    derived_lines = [l for l in all_lines if l.is_derived]
    pending_lines = [l for l in all_lines if l.is_pending_file]

    occs = extract_occurrences(text)
    rows = []
    for occ in occs:
        status, where = evaluate(occ, primary_lines, derived_lines, pending_lines, sections)
        rows.append((status, occ.display, f'L{occ.line_no}', where, occ.line_text[:42]))

    order = {'MISSING': 0, 'WARN': 1, 'CHECK': 2, 'OK': 3}
    rows.sort(key=lambda r: (order[r[0]], int(r[2][1:])))

    print('| 状态 | 数字 | 行号 | 素材库出处 | 简历上下文 |')
    print('|---|---|---|---|---|')
    for r in rows:
        print('| ' + ' | '.join(x.replace('|', '/') for x in r) + ' |')

    counts = {k: sum(r[0] == k for r in rows) for k in ('OK', 'CHECK', 'WARN', 'MISSING')}
    summary = '，'.join(f'{counts[k]} {k}' for k in ('OK', 'CHECK', 'WARN', 'MISSING'))
    print(f'\n共 {len(rows)} 处数字：{summary}')

    fail = counts['MISSING'] + counts['WARN'] + (counts['CHECK'] if '--strict' in flags else 0)
    sys.exit(1 if fail > 0 else 0)


if __name__ == '__main__':
    main()
