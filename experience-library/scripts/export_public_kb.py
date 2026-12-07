#!/usr/bin/env python3
"""把「经历素材库」编译成 AI 问答知识包（公网网站版 / 私密模拟面试版）。

两种模式的思路相反：

- public（公网网站）：**白名单**。只有确认能公开的内容才进包，没标清楚的一律不进。
  - 素材库根目录的 `公开导出配置.json` 规定每个文件的公开级别：
      open       本人独立作品、论文、校园经历等：默认可公开，只剥离 🔴/🟡 分句、禁令行、待核行；
      restricted 雇主实习、业务视野、求职剧本等：默认不公开，只收明确标了 🟢 的小节/段落，
                 以及以 `**公开版` 开头的段落；
      exclude    整份不进包（索引、待确认、归档）。
    没在配置里列出的文件按 `public_default` 处理（默认 restricted，即"不确定就不公开"）。
  - 最后再用配置里的 `redact_terms`（门店名、未公开日期、同事称呼等）整行兜底剔除。
    这些词只放在素材库自己的配置里，不写进本脚本。
- interview（私密模拟面试）：**黑名单**。保留 🟢 + 🟡 的完整故事，只剥离 🔴、禁写估算和内部元小节。

用法：
    python3 export_public_kb.py <素材库目录> -o <公网问答包.md> --mode public --audit <审计.md>
    python3 export_public_kb.py <素材库目录> -o <面试包.md> --mode interview [--track AI产品]
    python3 export_public_kb.py <素材库目录> --init-config      # 生成一份待填写的配置

仅依赖 Python 标准库。
"""
import argparse
import fnmatch
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

CONFIG_NAME = '公开导出配置.json'
SKIP_DIRS = {'简历草稿', 'drafts', 'outputs', '模板', 'templates', '导出问答包', 'exports', '__pycache__'}
DEFAULT_EXCLUDE = ['README.md', '10_*', '11_*', '12_*', '*归档*', '*archive*']

# 内部元小节（写简历时的操作提示，不是人物事实）：两种模式都剥离
META_SECTIONS = re.compile(
    r'^(?:保密分级|待核|待确认|待你确认|不写的|表述边界|技术表述边界|使用边界|'
    r'当前简历在用的版本|推荐组合|怎么写才不过线|按\s*JD\s*快速取材|网站.*AI\s*问答|'
    r'可用写法|面试讲法|分方向写法|'
    r'其他发现|重点文件|标签)'
)
# 仅公网版跳过的小节（如求职固定配置、职业照资产或标题显式写明不进公网/不对外的小节）
PUBLIC_SKIP_SECTIONS = re.compile(r'求职固定配置|求职固定参数|求职配置|求职状态|职业照资产|不进公网|不对外|仅内部')

# 硬禁令（已否定、未测量估算等）
HARD_BAN_LINE = re.compile(
    r'🚫|禁止误写|禁止使用|以后简历不写|简历不写|不再写|不再使用|不要使用|'
    r'用户已否定|已被本人否定|是当时的估算|没有测量记录|明确写为目标，不能写成'
)
PENDING_WORDS = re.compile(
    r'待核|待确认|待本人确认|待补|需核验|需确认|未确认|口径冲突|冲突|尚未找到|暂未找到|没有找到|未找到'
)
NOT_EXTERNAL = re.compile(r'不外用|不对外|仅内部|内部使用')
# 仅公网版剔除的通用编辑注记（用户自己库里的特有说法放配置的 drop_patterns）
PUBLIC_INTERNAL_MEMO = re.compile(
    r'升为\s*[ABC]\s*级|^\*\*20\d\d-\d{2}-\d{2}\s*用户确认|用户\s*20\d\d-\d{2}-\d{2}\s*定为'
)
EXTRA_DROP: List[re.Pattern] = []  # 由 公开导出配置.json 的 drop_patterns 填充
MD_INTERNAL_LINK = re.compile(r'\[([^\]]+)\]\((?!https?://)[^)]+\.md(?:#[^)]+)?\)')
EVIDENCE_COL_HEADER = re.compile(r'^(?:本机证据|证据|证据等级|来源|来源编号)$')
USER_CONFIRM_PAREN = re.compile(r'[（(][^）)]*用户[^）)]*确认[^）)]*[）)]')
NOTE_LINE = re.compile(r'^(?:[-*]\s*)?(?:⚠️|❗|TODO)')
PENDING_PAREN = re.compile(r'[（(][^）)]*(?:待核|待确认|待补|需核|需确认|口径待)[^）)]*[）)]')
# 行尾编辑注记括号，如"（2026-12-02 起不再写 xx）"：先剥掉括号，保留前半句事实
META_BAN_PAREN = re.compile(r'[（(]\s*(?:20\d\d-\d{2}-\d{2}\s*起)?(?:不再写|以后简历不写|已确认|见上方)[^）)]*[）)]')
MARKER_PAREN = re.compile(r'[（(][^）)]*(?:🔴|🟡|🟢)[^）)]*[）)]')
SOURCE_TAG_PAREN = re.compile(r'[（(]\s*(?:来源[：:]\s*)?(?:S\d+|M\d+)\b[^）)]*[）)]')
LOCAL_PATH = re.compile(r'(?:/Volumes/[^`)\s，。；]+|/Users/[^`)\s，。；]+|~/[A-Za-z0-9_./-]+)')
BACKTICK_FILE = re.compile(r'`[^`]*(?:\.docx|\.xlsx|\.pptx|\.pdf|\.json|\.html|\.txt|\.md|/)[^`]*`')
PHONE_CN = re.compile(r'(?<!\d)1[3-9]\d{9}(?!\d)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
BANNED_NUM_FIND = re.compile(r'(\d+(?:\.\d+)?\s*(?:[%％]|(?:[Ww万]|亿|人|分钟|项)\+?))')
BOLD_LABEL = re.compile(r'^\*\*[^*]{1,40}\*\*')
PUBLIC_LABEL = re.compile(r'^(?:[-*]\s*)?\*\*公开版')


@dataclass
class AuditLog:
    mode: str
    included_files: List[str] = field(default_factory=list)
    skipped_files: List[Tuple[str, str]] = field(default_factory=list)
    file_levels: Dict[str, str] = field(default_factory=dict)
    total_source_lines: int = 0
    retained_lines: int = 0
    stripped_items: List[Tuple[str, str, str]] = field(default_factory=list)
    no_public_sections: List[Tuple[str, str]] = field(default_factory=list)

    def record_strip(self, category: str, where: str, text: str):
        s = text.strip().replace('\n', ' ')
        self.stripped_items.append((category, where, s[:72] + ('…' if len(s) > 72 else '')))


# ---------------------------------------------------------------- 配置

def load_config(lib: Path) -> Tuple[dict, bool]:
    path = lib / CONFIG_NAME
    if not path.exists():
        return {'public_default': 'restricted', 'public': {'open': [], 'restricted': [], 'exclude': []},
                'redact_terms': []}, False
    cfg = json.loads(path.read_text(encoding='utf-8'))
    cfg.setdefault('public_default', 'restricted')
    cfg.setdefault('public', {})
    for k in ('open', 'restricted', 'exclude'):
        cfg['public'].setdefault(k, [])
    cfg.setdefault('redact_terms', [])
    cfg.setdefault('drop_patterns', [])
    return cfg, True


def public_level(rel: str, cfg: dict) -> str:
    """exclude > restricted > open > 默认。规则用 fnmatch 匹配相对路径或文件名。"""
    name = Path(rel).name
    def hit(patterns):
        return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(name, p) for p in patterns)
    if hit(DEFAULT_EXCLUDE + cfg['public']['exclude']):
        return 'exclude'
    if hit(cfg['public']['restricted']):
        return 'restricted'
    if hit(cfg['public']['open']):
        return 'open'
    return cfg.get('public_default', 'restricted')


def init_config(lib: Path) -> None:
    path = lib / CONFIG_NAME
    if path.exists():
        print(f'已存在：{path}，未覆盖。', file=sys.stderr)
        sys.exit(2)
    files = [str(f.relative_to(lib)) for f in sorted(lib.rglob('*.md'))
             if not f.name.startswith('._') and not (SKIP_DIRS & set(f.relative_to(lib).parts[:-1]))]
    cfg = {
        '_说明': '公网问答包白名单。open=本人作品/论文/校园，默认可公开；restricted=雇主实习等，只收 🟢 和 **公开版 段落；'
                 'exclude=不进包。没列出的文件按 public_default 处理。drop_patterns：正则，命中即整行剔除（适合自己库里的写作备忘句式）；'
                 'redact_terms：出现即整行剔除的词（门店名、未公开日期、同事称呼等）。'
                 '注意：export_public_kb.py 公网版已自动剥离邮箱与手机号，若要在 portfolio-site 公开展示邮箱，请勿将公开邮箱填入 redact_terms。',
        'public_default': 'restricted',
        'public': {'open': [], 'restricted': [f for f in files if public_level(f, {'public': {'open': [], 'restricted': [], 'exclude': []}, 'public_default': 'restricted'}) != 'exclude'],
                   'exclude': []},
        'redact_terms': [],
        'drop_patterns': [],
    }
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'已生成：{path}。请把本人作品类文件挪到 open，并填写 redact_terms。')


# ---------------------------------------------------------------- 通用清洗

def collect_files(lib: Path, mode: str, cfg: dict, audit: AuditLog) -> List[Tuple[Path, str]]:
    out: List[Tuple[Path, str]] = []
    for f in sorted(lib.rglob('*.md')):
        rel = str(f.relative_to(lib))
        if f.name.startswith('._'):
            continue
        if SKIP_DIRS & set(f.relative_to(lib).parts[:-1]):
            audit.skipped_files.append((rel, '产出/草稿/模板目录'))
            continue
        level = public_level(rel, cfg)
        if level == 'exclude':
            audit.skipped_files.append((rel, '索引、待确认或归档'))
            continue
        out.append((f, level if mode == 'public' else 'interview'))

    def key(item):
        rel = str(item[0].relative_to(lib))
        low = rel.lower()
        order = [
            ('00b_', 0), ('narrative', 0), ('00_', 1), ('overview', 1),
            ('09_', 2), ('education', 2), ('项目/', 3), ('projects/', 3),
            ('实习/', 4), ('work/', 4), ('internships/', 4),
            ('07_', 6), ('research/', 6), ('08_', 7), ('campus', 7),
        ]
        for prefix, rank in order:
            if rel.startswith(prefix) or low.startswith(prefix):
                return (rank + (0.5 if '业务视野' in rel else 0), rel)
        return (8, rel)
    out.sort(key=key)
    return out


def split_sections(text: str) -> List[Tuple[int, str, List[Tuple[int, str]]]]:
    blocks: List[Tuple[int, str, List[Tuple[int, str]]]] = []
    cur_level, cur_title, cur_lines = 0, '', []
    for idx, line in enumerate(text.splitlines(), 1):
        m = re.match(r'^(#{1,4})\s+(.+?)\s*$', line)
        if m:
            if cur_lines or cur_title:
                blocks.append((cur_level, cur_title, cur_lines))
            cur_level, cur_title, cur_lines = len(m.group(1)), m.group(2), [(idx, line)]
        else:
            cur_lines.append((idx, line))
    if cur_lines or cur_title:
        blocks.append((cur_level, cur_title, cur_lines))
    return blocks


def _split_clauses_with_trailing_parens(line: str) -> List[str]:
    """按顶层分句符（；;。|）切分，不拆开括号内部，且将句末标点后紧邻的引用/分级括号归入前一句。"""
    clauses: List[str] = []
    buf: List[str] = []
    depth = 0
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch in '（(':
            depth += 1
            buf.append(ch)
            i += 1
        elif ch in '）)':
            if depth > 0:
                depth -= 1
            buf.append(ch)
            i += 1
        elif depth == 0 and ch in '；;。|':
            buf.append(ch)
            i += 1
            if ch != '|':
                while i < n:
                    j = i
                    while j < n and line[j] in ' \t':
                        j += 1
                    if j < n and line[j] in '（(':
                        p_depth = 0
                        k = j
                        while k < n:
                            if line[k] in '（(':
                                p_depth += 1
                            elif line[k] in '）)':
                                p_depth -= 1
                                if p_depth == 0:
                                    k += 1
                                    break
                            k += 1
                        buf.append(line[i:k])
                        i = k
                    else:
                        break
            clauses.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
            i += 1
    if buf:
        clauses.append(''.join(buf))
    return clauses


def drop_marked_clauses(line: str, marks: Tuple[str, ...]) -> str:
    """按分句（；。和表格列）剔除带指定标记的分句，保留其余分句及行首缩进。"""
    if not any(m in line for m in marks):
        return line
    clauses = _split_clauses_with_trailing_parens(line)
    kept: List[str] = []
    kept_first = False
    for idx, clause in enumerate(clauses):
        if any(m in clause for m in marks):
            continue
        if idx == 0:
            kept_first = True
        kept.append(clause)
    res = ''.join(kept).rstrip()
    return res if kept_first else res.lstrip()


def sanitize(line: str, mode: str) -> str:
    """去掉标记括号、来源编号、本机路径、文件名、联系方式；public 模式额外剔除 🟡 分句。"""
    line = META_BAN_PAREN.sub('', line)
    if mode == 'public':
        # 公网：先整句剔除带 🔴/🟡 的分句（括号里的标记也算），宁可少留，再去掉剩下的 🟢 标记括号
        line = drop_marked_clauses(line, ('🔴', '🟡'))
        line = MARKER_PAREN.sub('', line)
        line = USER_CONFIRM_PAREN.sub('', line)
        line = re.sub(r'[（(]\s*[ABCP]\s*[，,、]?\s*[）)]', '', line)
    else:
        # 面试：先按分句剔除含 🔴 的条款（包括末尾来源/分级括号里的 🔴），再剥除其余非 🔴 标记括号
        line = drop_marked_clauses(line, ('🔴',))
        line = MARKER_PAREN.sub('', line)
    line = SOURCE_TAG_PAREN.sub('', line)
    line = LOCAL_PATH.sub('', line)
    line = BACKTICK_FILE.sub('', line)
    if mode == 'public':
        line = MD_INTERNAL_LINK.sub(r'\1', line)
        line = PHONE_CN.sub('', line)
        line = EMAIL.sub('', line)
        line = PENDING_PAREN.sub('', line)
        line = line.replace('🟢', '')
    line = re.sub(r'[（(]\s*[、，,；;：:]*\s*[）)]', '', line)
    line = re.sub(r'(?<=\S)[ \t]{2,}', ' ', line)
    return line.rstrip()


def is_meta_title(title: str) -> bool:
    clean = re.sub(r'^[一二三四五六七八九十\d]+[、.．]\s*', '', MARKER_PAREN.sub('', title)).strip()
    return bool(META_SECTIONS.search(clean))


def public_heading(level: int, title: str) -> str:
    """公网版标题去掉括号注记（常含会议名、日期、保密标记）和星标。"""
    t = re.sub(r'[（(][^）)]*[）)]', '', title).replace('⭐', '').strip()
    return f'{"#" * level} {t}'


def tier_of(text: str) -> Optional[str]:
    if '🔴' in text:
        return 'red'
    if '🟡' in text:
        return 'yellow'
    if '🟢' in text:
        return 'green'
    return None


# ---------------------------------------------------------------- public / open 文件 & interview：黑名单

def process_blacklist(path: Path, rel: str, mode: str, track: Optional[str], audit: AuditLog) -> List[str]:
    raw = path.read_text(encoding='utf-8', errors='ignore')
    out: List[str] = []
    skip_level: Optional[int] = None
    pending: List[Tuple[int, str]] = []  # 自身没有正文、等下级小节有内容时再输出的标题
    for level, title, lines in split_sections(raw):
        if level > 0:
            pending = [h for h in pending if h[0] < level]
        if skip_level is not None:
            if level > skip_level:
                audit.record_strip('内部元小节(子节)', f'{rel}:{lines[0][0]}', title)
                continue
            skip_level = None
        if level >= 2 and is_meta_title(title):
            skip_level = level
            audit.record_strip('内部元小节', f'{rel}:{lines[0][0]}', title)
            continue
        if mode == 'public' and level >= 2 and (
            (tier_of(title) in {'red', 'yellow'} and '🟢' not in title)
            or PUBLIC_SKIP_SECTIONS.search(title)
        ):
            skip_level = level
            audit.record_strip('非公开小节', f'{rel}:{lines[0][0]}', title)
            continue
        if track and path.name.startswith('00b_') and level == 3 and '赛道' in title and track.lower() not in title.lower():
            audit.record_strip(f'非目标赛道({track})', f'{rel}:{lines[0][0]}', title)
            continue

        is_ladder = '阶段阶梯' in title
        banned = set()
        if not is_ladder:
            for _, l in lines:
                if HARD_BAN_LINE.search(l):
                    banned |= {
                        re.sub(r'(?<=\d)[Ww]', '万', m.group(1).replace(' ', '').replace('％', '%'))
                        for m in BANNED_NUM_FIND.finditer(l)
                    }
        blk: List[str] = []
        drop_cols: Set[int] = set()
        for i, (lno, line) in enumerate(lines):
            s = line.strip()
            if i == 0 and level > 0:
                blk.append(public_heading(level, title) if mode == 'public' else line)
                continue
            if not s:
                drop_cols = set()
                blk.append('')
                continue
            # 公网模式下，自动裁掉 Markdown 表格里的“本机证据 / 证据 / 来源”列，避免清洗文件名后留下残缺单元格
            if mode == 'public' and s.startswith('|') and s.endswith('|'):
                cells = [c.strip() for c in s.strip('|').split('|')]
                if not drop_cols and any(EVIDENCE_COL_HEADER.match(c) for c in cells):
                    drop_cols = {idx for idx, c in enumerate(cells) if EVIDENCE_COL_HEADER.match(c)}
                if drop_cols:
                    kept_cells = [c for idx, c in enumerate(cells) if idx not in drop_cols]
                    if kept_cells:
                        line = '| ' + ' | '.join(kept_cells) + ' |'
                        s = line
            else:
                drop_cols = set()
            if s.startswith('>'):
                audit.record_strip('编辑注记', f'{rel}:{lno}', s)
                continue
            if s.startswith(('- ~~', '~~')):
                audit.record_strip('已废弃/删除线', f'{rel}:{lno}', s)
                continue
            line = META_BAN_PAREN.sub('', line).rstrip()
            s = line.strip()
            if not s:
                continue
            if HARD_BAN_LINE.search(s):
                audit.record_strip('禁令/禁写估算', f'{rel}:{lno}', s)
                continue
            if banned:
                norm = re.sub(r'(?<=\d)[Ww]', '万', s.replace(' ', '').replace('％', '%'))
                hit = next((b for b in banned if b in norm), None)
                if hit:
                    audit.record_strip(f'同节禁用数字({hit})', f'{rel}:{lno}', s)
                    continue
            if re.match(r'^(?:[-*]\s*)?(?:\*\*)?🔴', s) or (mode == 'public' and re.match(r'^(?:[-*]\s*)?(?:\*\*)?🟡', s)):
                audit.record_strip('🔴/🟡 条目', f'{rel}:{lno}', s)
                continue
            if mode == 'public':
                if (PENDING_PAREN.search(s) or PENDING_WORDS.search(s)) and '✅' not in s:
                    audit.record_strip('待核/未证实', f'{rel}:{lno}', s)
                    continue
                if re.match(r'^(?:[-*]\s*)?\*\*(?:证据|保密|公开口径|本人角色（)', s):
                    audit.record_strip('内部管理注记', f'{rel}:{lno}', s)
                    continue
                if NOT_EXTERNAL.search(s):
                    audit.record_strip('标注不外用', f'{rel}:{lno}', s)
                    continue
                if NOTE_LINE.match(s):
                    audit.record_strip('编辑提醒', f'{rel}:{lno}', s)
                    continue
                if PUBLIC_INTERNAL_MEMO.search(s) or any(r.search(s) for r in EXTRA_DROP):
                    audit.record_strip('内部备忘/写作提示', f'{rel}:{lno}', s)
                    continue
            cleaned = sanitize(line, mode)
            if not cleaned.strip() or cleaned.strip() in {'-', '*', '|'}:
                audit.record_strip('清洗后为空', f'{rel}:{lno}', s)
                continue
            blk.append(cleaned)
        if level > 0 and not any(x.strip() for x in blk[1:]):
            pending.append((level, blk[0]))
            continue
        for _, head in pending:
            out.extend(['', head])
        pending = []
        out.extend(blk)
    return out


# ---------------------------------------------------------------- public / restricted 文件：白名单

def process_whitelist(path: Path, rel: str, audit: AuditLog) -> List[str]:
    """只收：标题带 🟢（且不带 🔴/🟡）的整节；标签带 🟢 的段落；以 **公开版 开头的段落。

    "段落"从粗体标签、**公开版 或空行后的第一行开始，到下一个空行或下一个粗体标签为止；
    标签行下面紧挨着的列表算同一段，隔了空行的列表不算。
    """
    raw_lines = path.read_text(encoding='utf-8', errors='ignore').splitlines()
    out: List[str] = []
    heading_stack: List[Tuple[int, str, Optional[str], bool]] = []  # (level, title, tier, printed)
    meta_level: Optional[int] = None
    unit_green = False
    prev_blank = False
    kept_in_l2: Dict[str, bool] = {}
    current_l2: Optional[str] = None

    def section_tier() -> Optional[str]:
        for _, _, t, _ in reversed(heading_stack):
            if t:
                return t
        return None

    def emit(line: str, lno: int):
        nonlocal heading_stack
        for i, (lv, tt, tr, printed) in enumerate(heading_stack):
            if not printed:
                out.extend(['', public_heading(lv, tt), ''])
                heading_stack[i] = (lv, tt, tr, True)
        out.append(line)
        if current_l2:
            kept_in_l2[current_l2] = True

    for lno, line in enumerate(raw_lines, 1):
        s = line.strip()
        m = re.match(r'^(#{1,4})\s+(.+?)\s*$', line)
        if m:
            level, title = len(m.group(1)), m.group(2)
            heading_stack = [h for h in heading_stack if h[0] < level]
            if meta_level is not None and level <= meta_level:
                meta_level = None
            if meta_level is None and level >= 2 and is_meta_title(title):
                meta_level = level
            t = tier_of(title)
            if t == 'green' and ('🔴' in title or '🟡' in title):
                t = 'yellow'
            heading_stack.append((level, title, t, False))
            if level == 2:
                current_l2 = f'{rel}:{lno} {title}'
                kept_in_l2.setdefault(current_l2, False)
            unit_green = False
            prev_blank = False
            continue
        if meta_level is not None:
            continue
        if not s:
            prev_blank = True
            continue
        if s.startswith('>'):
            continue

        # 空行一律结束上一个单元：公开版段落后面紧跟的列表不会被顺带放行
        starts_unit = bool(BOLD_LABEL.match(s)) or PUBLIC_LABEL.match(s) is not None or prev_blank
        if starts_unit:
            label = s[:60]
            unit_green = bool(PUBLIC_LABEL.match(s)) or (tier_of(label) == 'green' and '🔴' not in label and '🟡' not in label)
        prev_blank = False

        keep = unit_green or section_tier() == 'green'
        if not keep:
            continue
        if HARD_BAN_LINE.search(s) or re.match(r'^(?:[-*]\s*)?(?:\*\*)?(?:🔴|🟡)', s):
            audit.record_strip('禁令/🔴🟡 条目', f'{rel}:{lno}', s)
            continue
        if re.match(r'^(?:[-*]\s*)?\*\*(?:证据|保密|公开口径|本人角色（)', s):
            audit.record_strip('内部管理注记', f'{rel}:{lno}', s)
            continue
        if (PENDING_PAREN.search(s) or PENDING_WORDS.search(s)) and '✅' not in s:
            audit.record_strip('待核/未证实', f'{rel}:{lno}', s)
            continue
        if NOT_EXTERNAL.search(s):
            audit.record_strip('标注不外用', f'{rel}:{lno}', s)
            continue
        if NOTE_LINE.match(s):
            audit.record_strip('编辑提醒', f'{rel}:{lno}', s)
            continue
        cleaned = sanitize(line, 'public')
        # "公开版："只是给作者看的标签，问答包里不需要
        cleaned = re.sub(r'^(\s*(?:[-*]\s*)?)\*\*公开版[^*]*\*\*', r'\1', cleaned)
        if cleaned.strip():
            emit(cleaned, lno)

    for sec, kept in kept_in_l2.items():
        if not kept:
            title = sec.split(' ', 1)[1] if ' ' in sec else sec
            if not is_meta_title(title):
                audit.no_public_sections.append((sec.split(' ', 1)[0], title))
    return out


# ---------------------------------------------------------------- 兜底与输出

def apply_redact_terms(lines: List[str], terms: List[str], rel: str, audit: AuditLog) -> List[str]:
    if not terms:
        return lines
    out = []
    for l in lines:
        hit = next((t for t in terms if t and t in l), None)
        if hit:
            audit.record_strip(f'敏感词兜底({hit})', rel, l)
            continue
        out.append(l)
    return out


def compact(lines: List[str]) -> str:
    res: List[str] = []
    for l in lines:
        if l == '' and res and res[-1] == '':
            continue
        res.append(l)
    return '\n'.join(res).strip()


def build_header(mode: str, track: Optional[str]) -> str:
    if mode == 'public':
        return """# 个人公开知识库（供个人网站 AI 问答助手使用）

> 由 `export_public_kb.py --mode public` 按白名单编译：本人作品类文件剔除 🔴/🟡 与待核内容；雇主实习等文件只收标了 🟢 或"公开版"的段落。

## AI 问答行为规则（可直接作为 System Prompt）

1. **只基于下文作答**：不编造未记录的指标、收入、下载量或成果；没有记录的就说"公开资料里没有这项信息"。
2. **守住角色与阶段**：区分"独立负责"与"参与/协助"；不把 Demo 或抽样试用说成全面上线。
3. **前雇主内部信息不谈**：被问到业绩、GMV、达成率、同事、未公开计划时，回答"这属于公司内部信息，我可以讲讲我用的方法"，再转到方法和公开研究。
4. **自然、有观点**：优先讲思路、取舍和反思，不机械背条目。

---
"""
    note = f'（聚焦赛道：{track}）' if track else '（全赛道）'
    return f"""# 私密模拟面试与自述知识库{note}

> 由 `export_public_kb.py --mode interview` 编译，**仅供本人私下使用，不要上传到公网机器人**。已剥离 🔴 与禁写估算，保留 🟢、🟡 和分赛道剧本。

## AI 面试官使用规则

1. 按赛道选择出场经历，不把所有经历塞进同一个自我介绍。
2. 不拔高动词，不越过项目实际到达的阶段，不补充未实测的百分比。
3. 多追问"为什么这么设计""怎么验证""失败了怎么处理"。

---
"""


def audit_report(audit: AuditLog, out_path: Path, has_config: bool) -> str:
    ratio = audit.retained_lines / audit.total_source_lines * 100 if audit.total_source_lines else 0
    cats: Dict[str, int] = {}
    for c, _, _ in audit.stripped_items:
        cats[c] = cats.get(c, 0) + 1
    L = [f'# 知识包审计报告（mode={audit.mode}）', '',
         f'- 输出：`{out_path.name}`',
         f'- 配置：{"已读取 " + CONFIG_NAME if has_config else "未找到 " + CONFIG_NAME + "，全部文件按 restricted 处理"}',
         f'- 留存：{audit.retained_lines} / {audit.total_source_lines} 行（{ratio:.1f}%）', '',
         '## 各文件的公开级别', '', '| 文件 | 级别 |', '|---|---|']
    L += [f'| `{f}` | {lv} |' for f, lv in audit.file_levels.items()]
    L += ['', '## 被跳过的文件', '', '| 文件 | 原因 |', '|---|---|']
    L += [f'| `{r}` | {why} |' for r, why in audit.skipped_files]
    if audit.no_public_sections:
        L += ['', '## restricted 文件里没有任何公开内容的小节',
              '', '网站 AI 不会讲这些小节。想让它讲，就在小节里加一段 `**公开版（🟢）：**`（只写方法和公开信息）。', '',
              '| 位置 | 小节 |', '|---|---|']
        L += [f'| `{w}` | {t.replace("|", "/")} |' for w, t in audit.no_public_sections]
    L += ['', '## 剥离分类', '', '| 类别 | 条数 |', '|---|---|']
    L += [f'| {c} | {n} |' for c, n in sorted(cats.items(), key=lambda x: -x[1])]
    L += ['', '## 剥离明细', '', '| 类别 | 位置 | 原文摘录 |', '|---|---|---|']
    L += [f'| {c} | `{w}` | {s.replace("|", "/")} |' for c, w, s in audit.stripped_items]
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser(description='经历素材库 → AI 问答知识包（public 白名单 / interview 黑名单）')
    ap.add_argument('library_dir', type=Path)
    ap.add_argument('-o', '--output', type=Path)
    ap.add_argument('--mode', choices=['public', 'interview'], default='public')
    ap.add_argument('--track', default=None, help='interview 模式下只保留含该关键词的赛道剧本')
    ap.add_argument('--audit', type=Path, default=None)
    ap.add_argument('--init-config', action='store_true', help=f'在素材库根目录生成 {CONFIG_NAME} 模板')
    args = ap.parse_args()

    lib = args.library_dir
    if not lib.is_dir():
        print(f'找不到素材库目录：{lib}', file=sys.stderr)
        sys.exit(2)
    if args.init_config:
        init_config(lib)
        return
    if not args.output:
        ap.error('需要 -o 输出路径')

    cfg, has_config = load_config(lib)
    EXTRA_DROP[:] = [re.compile(x) for x in cfg['drop_patterns']]
    if args.mode == 'public' and not has_config:
        print(f'提示：没有 {CONFIG_NAME}，所有文件按 restricted 处理（只收 🟢 和"公开版"段落）。'
              f'可先运行 --init-config 生成配置。', file=sys.stderr)

    audit = AuditLog(mode=args.mode)
    parts = [build_header(args.mode, args.track)]
    for f, level in collect_files(lib, args.mode, cfg, audit):
        rel = str(f.relative_to(lib))
        audit.included_files.append(rel)
        audit.file_levels[rel] = level
        audit.total_source_lines += sum(1 for l in f.read_text(encoding='utf-8', errors='ignore').splitlines() if l.strip())
        if args.mode == 'public' and level == 'restricted':
            lines = process_whitelist(f, rel, audit)
        else:
            lines = process_blacklist(f, rel, args.mode, args.track, audit)
        if args.mode == 'public':
            lines = apply_redact_terms(lines, cfg['redact_terms'], rel, audit)
        body = compact(lines)
        if body:
            audit.retained_lines += sum(1 for l in body.splitlines() if l.strip())
            parts.append(body)
            parts.append('\n---\n')

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text('\n'.join(parts).strip() + '\n', encoding='utf-8')
    ratio = audit.retained_lines / audit.total_source_lines * 100 if audit.total_source_lines else 0
    print(f'OUT: {args.output}（{args.output.stat().st_size:,} 字节）')
    print(f'mode={args.mode}｜{len(audit.included_files)} 份文件｜留存 {audit.retained_lines}/{audit.total_source_lines} 行（{ratio:.1f}%）'
          f'｜剥离 {len(audit.stripped_items)} 处｜无公开内容的小节 {len(audit.no_public_sections)} 个')
    if args.audit:
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        args.audit.write_text(audit_report(audit, args.output, has_config), encoding='utf-8')
        print(f'审计：{args.audit}')


if __name__ == '__main__':
    main()
