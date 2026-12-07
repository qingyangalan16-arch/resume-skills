#!/usr/bin/env python3
"""将结构化个人网站 JSON（portfolio.json）渲染为中英双语 Editorial 电子简历网站，
默认执行基础公网安全审计（拦截 🔴/🚫、未授权手机号及 --redact 自定义敏感词），
并支持叠加 --audit-library 对「经历素材库」执行全量隐私与禁用数字红线审计。

用法：
    # 独立模式（零前置，默认自动跑基础公网安全审计；可用 --redact 追加敏感词）
    python3 render_portfolio.py portfolio.json -o ./dist --redact 内部代号A

    # 联动素材库模式（叠加素材库 redact_terms / drop_patterns / 禁用数字审计）
    python3 render_portfolio.py portfolio.json -o ./dist --audit-library <素材库目录>

    # 单文件自包含模式（CSS/JS 内联到单个 HTML）
    python3 render_portfolio.py portfolio.json -o ./dist/portfolio.html --single-file

仅依赖 Python 3.9+ 标准库。
"""
import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

CONFIG_NAME = '公开导出配置.json'
SKIP_DIRS = {'简历草稿', 'drafts', 'outputs', '模板', 'templates', '导出问答包', 'exports', '__pycache__'}
DERIVED_INDEX_NAMES = {'README.md', '00_经历总览.md', '10_JD_适配索引.md', '11_来源索引.md'}
DERIVED_PREFIXES = ('00b_',)

# 审计正则（与 export_public_kb.py / check_numbers.py 保持同源红线）
HARD_BAN = re.compile(
    r'🔴|不外用|不再写|以后简历不写|简历不写|不再使用|不要使用|禁止误写|禁止使用|🚫|不写[“"「：:]'
    r'|严禁|切勿|不得写|不要写|禁用'
    r'|用户已否定|不能写成已达成|不能写成结果|没有测量记录'
    r'|是当时的估算|估算出来|纯估算|估算值|（P）|\(P\)|\bP｜|目标值'
)
DATE_RE = re.compile(
    r'(?<!\d)(?:19|20)\d{2}\s*[./／\-年]\s*\d{1,2}(?:\s*[./／\-月]\s*\d{1,2})?(?!\d)'
    r'|(?<!\d)(?:19|20)\d{2}(?=\s*(?:年|—|–|-|～|~|/|$|\s|届|级|起))'
    r'|(?<!\d)\d{1,2}\s*[-/]\s*\d{1,2}(?=\s*(?:会议|周会|汇报|送审|上线|结束|离职|前|后|起|—|–|~))'
    r'|\bFY\s?\d{2,4}\b'
    r'|\b\d{1,2}:\d{2}(?::\d{2})?\b',
    re.I,
)
ZERO_TO_ONE_RE = re.compile(r'(?<!\d)0\s*(?:到|至|-|—|–|→|->)\s*1(?!\d)')
EXAM_LEVEL_RE = re.compile(r'\b(?:CET|TEM)[-\s]?(?:4|6|8)(?:/[468])?\b', re.I)
PHONE_CN_RE = re.compile(r'(?<!\d)1[3-9]\d{9}(?!\d)')
IGNORE_EXACT = {'985', '211'}
NUM_TOKEN_RE = re.compile(
    r'(?<![A-Za-z\d.])'
    r'(\d+(?:,\d{3})*(?:\.\d+)?)'
    r'(\+)?'
    r'(?:\s*(%|％|亿元|亿美元|亿|万元|万人次|万人|万|千|倍|bn|mn|m|k|w)(?![A-Za-z])(\+)?)?'
    r'(?![A-Za-z\d]|\.\d)',
    re.I,
)
CN_MAP = {'二': '2', '两': '2', '三': '3', '四': '4', '五': '5', '六': '6', '七': '7', '八': '8', '九': '9', '十': '10'}
CN_RATIO_RE = re.compile(r'([二两三四五六七八九十]+)(成|倍)')
CJK_RE = re.compile(r'[\u4e00-\u9fff]+')
EN_WORD_RE = re.compile(r'[A-Za-z][A-Za-z0-9_+#-]{2,}')
HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{3,8}$')
BARE_DOMAIN_RE = re.compile(
    r'^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?'
    r'(?:\.[a-zA-Z0-9-]+)+\.(?:com|cn|xin|site|io|ai|org|net|app|dev|co|me|edu|gov)(?:/[^\s]*)?$'
)


# ---------------------------------------------------------------- 安全转义与双语工具

def esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ''), quote=True)


def sanitize_url(raw: Any, allow_relative: bool = True) -> str:
    if not isinstance(raw, str):
        return ''
    url = raw.strip()
    if not url:
        return ''
    # 剔除控制字符后检查危险协议
    compact = re.sub(r'[\x00-\x20]+', '', url).lower()
    if compact.startswith(('javascript:', 'data:', 'vbscript:', 'file:')):
        return ''
    if url.startswith(('https://', 'http://', 'mailto:', '#')):
        return url
    if BARE_DOMAIN_RE.match(url):
        return f'https://{url}'
    if allow_relative and not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', url):
        return url
    return ''


def safe_color(raw: Any, fallback: str) -> str:
    if isinstance(raw, str) and HEX_COLOR_RE.match(raw.strip()):
        return raw.strip()
    return fallback


def bi_pair(val: Any) -> Tuple[str, str]:
    """将双语字段或纯字符串拆成 (zh, en)。"""
    if isinstance(val, dict):
        zh = str(val.get('zh') if val.get('zh') is not None else val.get('en') or '')
        en = str(val.get('en') if val.get('en') is not None else val.get('zh') or '')
        return zh, en
    if val is None:
        return '', ''
    s = str(val)
    return s, s


def format_inline(text: str, allow_em: bool = False) -> str:
    """安全转义后仅支持 **bold**（可选 *em*）。"""
    parts = re.split(r'(\*\*[^*]+\*\*)', text)
    out: List[str] = []
    for p in parts:
        if p.startswith('**') and p.endswith('**') and len(p) > 4:
            out.append(f'<strong>{esc(p[2:-2])}</strong>')
        elif allow_em:
            em_parts = re.split(r'(\*[^*]+\*)', p)
            for ep in em_parts:
                if ep.startswith('*') and ep.endswith('*') and len(ep) > 2:
                    out.append(f'<em>{esc(ep[1:-1])}</em>')
                else:
                    out.append(esc(ep))
        else:
            out.append(esc(p))
    return ''.join(out)


def render_bi(val: Any, allow_em: bool = False, tag: str = 'span') -> str:
    zh, en = bi_pair(val)
    if not zh and not en:
        return ''
    zh_html = format_inline(zh, allow_em=allow_em)
    en_html = format_inline(en, allow_em=allow_em)
    if zh == en:
        return f'<{tag} class="lang-both">{zh_html}</{tag}>'
    return (
        f'<{tag} class="lang-zh">{zh_html}</{tag}>'
        f'<{tag} class="lang-en">{en_html}</{tag}>'
    )


# ---------------------------------------------------------------- 隐私与数字审计门禁

@dataclass
class AuditFinding:
    severity: str   # FAIL | OK | INFO
    category: str
    location: str
    detail: str


@dataclass
class LibFactNum:
    rel_path: str
    line_no: int
    ban_kw: Optional[str]
    clause: str
    ctx: Set[str]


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


def extract_ctx_words(snippet: str) -> Set[str]:
    words = {w.lower() for w in EN_WORD_RE.findall(snippet)}
    for run in CJK_RE.findall(snippet):
        for i in range(len(run) - 1):
            words.add(run[i:i + 2])
    return words


def extract_nums(text: str) -> List[Tuple[str, str, str]]:
    """返回 [(display, core, unit)]，自动跳过日期、0-1、等级考试代号与 985/211。"""
    clean = DATE_RE.sub(lambda m: ' ' * len(m.group(0)), text)
    clean = ZERO_TO_ONE_RE.sub(lambda m: ' ' * len(m.group(0)), clean)
    clean = EXAM_LEVEL_RE.sub(lambda m: ' ' * len(m.group(0)), clean)
    hits: List[Tuple[int, str, str, str]] = []
    occupied: List[Tuple[int, int]] = []
    for m in NUM_TOKEN_RE.finditer(clean):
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
        if re.fullmatch(r'(?:19|20)\d{2}', core) and not unit:
            continue
        hits.append((m.start(), f'{core}{plus}{raw_unit}{post_plus}', core, unit))
        occupied.append((m.start(), m.end()))
    for m in CN_RATIO_RE.finditer(clean):
        if any(a <= m.start() < b for a, b in occupied):
            continue
        cn_num, suf = m.group(1), m.group(2)
        if cn_num not in CN_MAP:
            continue
        core = CN_MAP[cn_num] + ('0' if suf == '成' else '')
        unit = '%' if suf == '成' else '倍'
        hits.append((m.start(), m.group(0), core, unit))
    hits.sort(key=lambda x: x[0])
    return [(d, c, u) for _, d, c, u in hits]


def collect_portfolio_texts(data: Dict[str, Any]) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """返回 (visible_texts, hrefs) 以便逐项做隐私与数字审计。"""
    texts: List[Tuple[str, str]] = []
    hrefs: List[Tuple[str, str]] = []
    skip_keys = {'theme', 'default_lang', 'brand_color', 'featured', 'style', 'monogram', 'portrait', 'iframe_url', 'src', 'number'}

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            # 统计项 / impact 项（排除带 href 的 contact.links）把数值 + suffix + label 拼成完整上下文供数字审计
            is_metric_node = ('count' in node or 'value' in node) and 'label' in node and 'href' not in node
            if is_metric_node:
                if 'count' in node and node['count'] is not None:
                    suf_zh, suf_en = bi_pair(node.get('suffix', ''))
                    num_zh = f"{node['count']}{suf_zh}"
                    num_en = f"{node['count']}{suf_en}"
                else:
                    num_zh, num_en = bi_pair(node.get('value', ''))
                zh_lbl, en_lbl = bi_pair(node['label'])
                if zh_lbl or num_zh:
                    texts.append((f'{path}.metric.zh', f'{zh_lbl} {num_zh}'.strip()))
                if (en_lbl and en_lbl != zh_lbl) or (num_en and num_en != num_zh):
                    texts.append((f'{path}.metric.en', f'{en_lbl} {num_en}'.strip()))
            if set(node.keys()) <= {'zh', 'en'}:
                for lang_k in ('zh', 'en'):
                    if isinstance(node.get(lang_k), str) and node[lang_k].strip():
                        texts.append((f'{path}.{lang_k}', node[lang_k]))
                return
            for k, v in node.items():
                if k in skip_keys:
                    continue
                if k == 'href' and isinstance(v, str) and v.strip():
                    hrefs.append((f'{path}.href', v))
                    continue
                if k in {'count', 'value', 'suffix'} and is_metric_node:
                    continue
                walk(v, f'{path}.{k}' if path else k)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f'{path}[{idx}]')
        elif isinstance(node, str) and node.strip():
            texts.append((path, node))

    walk(data, '')
    return texts, hrefs


def load_library_facts(lib_dir: Path) -> Tuple[Dict[Tuple[str, str], List[LibFactNum]], Dict[Tuple[str, str], List[LibFactNum]], List[str], List[re.Pattern]]:
    cfg_path = lib_dir / CONFIG_NAME
    redact_terms: List[str] = []
    drop_patterns: List[re.Pattern] = []
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        redact_terms = [t for t in cfg.get('redact_terms', []) if isinstance(t, str) and t.strip()]
        for pat in cfg.get('drop_patterns', []):
            if isinstance(pat, str) and pat.strip():
                try:
                    drop_patterns.append(re.compile(pat))
                except re.error:
                    pass

    banned_map: Dict[Tuple[str, str], List[LibFactNum]] = {}
    clean_map: Dict[Tuple[str, str], List[LibFactNum]] = {}

    for f in sorted(lib_dir.rglob('*.md')):
        rel = str(f.relative_to(lib_dir))
        if f.name.startswith('._') or (SKIP_DIRS & set(f.relative_to(lib_dir).parts[:-1])):
            continue
        if f.name in DERIVED_INDEX_NAMES or f.name.startswith(('10_', '11_', '12_')):
            continue
        is_derived = f.name.startswith(DERIVED_PREFIXES)
        sec_heading = f.stem
        for lno, line in enumerate(f.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            if re.match(r'^#{1,3}\s+', line):
                sec_heading = re.sub(r'^#+\s+', '', line).strip()
            sec_ban = HARD_BAN.search(sec_heading)
            stripped = line.lstrip('-*• \t')
            table_tier_ban = bool(re.match(r'^\|\s*(?:\*\*)?(?:🔴|🚫)', line.strip()))
            whole_line_ban = (
                bool(re.match(r'^(?:\*\*)?(?:🚫|🔴)', stripped)) and '🟢' not in line
            ) or (table_tier_ban and '🟢' not in line) or bool(sec_ban)
            for clause in re.split(r'[；;。|]', line):
                if not clause.strip():
                    continue
                ban_m = HARD_BAN.search(clause) or (
                    (HARD_BAN.search(line) or HARD_BAN.search(sec_heading)) if whole_line_ban else None
                )
                ctx = extract_ctx_words(clause + ' ' + sec_heading)
                for _, core, unit in extract_nums(clause):
                    entry = LibFactNum(
                        rel_path=rel,
                        line_no=lno,
                        ban_kw=ban_m.group(0) if ban_m else None,
                        clause=clause.strip(),
                        ctx=ctx,
                    )
                    if ban_m:
                        banned_map.setdefault((core, unit), []).append(entry)
                    elif not is_derived:
                        clean_map.setdefault((core, unit), []).append(entry)
    return banned_map, clean_map, redact_terms, drop_patterns


def parse_redact_args(raw_redacts: Optional[List[str]]) -> List[str]:
    """解析 --redact 参数（支持重复传参或逗号分隔），去重并保留顺序。"""
    terms: List[str] = []
    seen: Set[str] = set()
    for item in raw_redacts or []:
        for part in re.split(r'[,，]', item):
            term = part.strip()
            if term and term not in seen:
                seen.add(term)
                terms.append(term)
    return terms


def audit_portfolio(
    data: Dict[str, Any],
    lib_dir: Optional[Path],
    allow_phone: bool,
    extra_redact_terms: Optional[List[str]] = None,
) -> Tuple[bool, List[AuditFinding], int]:
    texts, hrefs = collect_portfolio_texts(data)
    all_items = texts + hrefs
    findings: List[AuditFinding] = []
    failed = False

    cli_redacts = list(extra_redact_terms or [])
    lib_redacts: List[str] = []
    drop_patterns: List[re.Pattern] = []
    banned_map: Dict[Tuple[str, str], List[LibFactNum]] = {}
    clean_map: Dict[Tuple[str, str], List[LibFactNum]] = {}

    if lib_dir is not None:
        if not lib_dir.is_dir():
            raise FileNotFoundError(f'找不到素材库目录：{lib_dir}')
        banned_map, clean_map, lib_redacts, drop_patterns = load_library_facts(lib_dir)

    # 1. 基础公网安全审计（默认必跑）：🔴 / 🚫 标记、未授权手机号、--redact 敏感词
    for path, val in all_items:
        if '🔴' in val or '🚫' in val:
            failed = True
            findings.append(AuditFinding('FAIL', 'CONFIDENTIAL_MARKER', path, '出现未清理的 🔴 或 🚫 标记'))
        if not allow_phone:
            m = PHONE_CN_RE.search(val)
            if m:
                failed = True
                findings.append(AuditFinding('FAIL', 'PHONE_NUMBER', path, f'检测到疑似手机号 {m.group(0)}（默认不上公网，若确需展示请传 --allow-phone）'))
        for term in cli_redacts:
            if term in val:
                failed = True
                findings.append(AuditFinding('FAIL', 'REDACT_TERM', path, f'命中 --redact 敏感词「{term}」'))

    if lib_dir is None:
        return (not failed), findings, len(all_items)

    # 2. 联动素材库审计：公开导出配置 redact_terms / drop_patterns（跳过已由 --redact 报过的同词）
    cli_set = set(cli_redacts)
    for path, val in all_items:
        for term in lib_redacts:
            if term in cli_set:
                continue
            if term in val:
                failed = True
                findings.append(AuditFinding('FAIL', 'REDACT_TERM', path, f'命中配置敏感词「{term}」'))
        for pat in drop_patterns:
            if pat.search(val):
                failed = True
                findings.append(AuditFinding('FAIL', 'DROP_PATTERN', path, f'命中写作备忘/剔除规则「{pat.pattern}」'))

    # 3. 联动素材库数字审计：与一手卡片硬禁令比对
    for path, val in texts:
        ctx = extract_ctx_words(val)
        for display, core, unit in extract_nums(val):
            key = (core, unit)
            bans = banned_map.get(key, [])
            cleans = clean_map.get(key, [])
            if bans:
                best_ban = max(bans, key=lambda item: len(ctx & item.ctx))
                ban_score = len(ctx & best_ban.ctx)
                if not cleans:
                    failed = True
                    findings.append(AuditFinding(
                        'FAIL', 'BANNED_NUMBER', path,
                        f'数字 {display} 命中硬禁令 {best_ban.rel_path}:{best_ban.line_no}（{best_ban.ban_kw}）'
                    ))
                    continue
                # 若同数字同时有干净事实与禁用记录，默认拦停；仅当干净事实上下文重合度严格更高且至少命中 1 个词才放行
                best_clean = max(cleans, key=lambda item: len(ctx & item.ctx))
                clean_score = len(ctx & best_clean.ctx)
                if not (clean_score > ban_score and clean_score >= 1):
                    failed = True
                    findings.append(AuditFinding(
                        'FAIL', 'BANNED_NUMBER', path,
                        f'数字 {display} 命中硬禁令 {best_ban.rel_path}:{best_ban.line_no}（{best_ban.ban_kw}）'
                    ))
                    continue
            if cleans:
                best_clean = max(cleans, key=lambda item: len(ctx & item.ctx))
                findings.append(AuditFinding('OK', 'NUMBER', path, f'{display} → {best_clean.rel_path}:{best_clean.line_no}'))
            else:
                findings.append(AuditFinding('INFO', 'NUMBER', path, f'{display}（未命中硬禁令）'))

    return (not failed), findings, len(all_items)


def print_audit_report(
    passed: bool,
    findings: List[AuditFinding],
    lib_dir: Optional[Path],
    checked_count: int,
    extra_redact_terms: List[str],
) -> None:
    fails = [f for f in findings if f.severity == 'FAIL']
    if lib_dir is None:
        print('=== Portfolio Basic Public-Safety Audit ===')
        print(
            f'结果: {"PASS" if passed else "FAIL"}｜阻断项 {len(fails)}｜检查文本 {checked_count} 项'
            f'（规则：🔴/🚫 标记 + 手机号默认拦截 + --redact 敏感词 {len(extra_redact_terms)} 个）'
        )
        if fails:
            print('\n| 级别 | 类别 | 字段位置 | 说明 |')
            print('|---|---|---|---|')
            for f in fails:
                print(f'| {f.severity} | {f.category} | `{f.location}` | {f.detail} |')
        return

    oks = [f for f in findings if f.severity == 'OK']
    infos = [f for f in findings if f.severity == 'INFO']
    print(f'=== Portfolio Privacy & Number Audit ({lib_dir}) ===')
    print(f'结果: {"PASS" if passed else "FAIL"}｜阻断项 {len(fails)}｜匹配一手卡片 {len(oks)}｜其他数字 {len(infos)}')
    if fails:
        print('\n| 级别 | 类别 | 字段位置 | 说明 |')
        print('|---|---|---|---|')
        for f in fails:
            print(f'| {f.severity} | {f.category} | `{f.location}` | {f.detail} |')
    if oks or infos:
        print('\n| 状态 | 位置 | 校验详情 |')
        print('|---|---|---|')
        for f in (oks + infos)[:40]:
            print(f'| {f.severity} | `{f.location}` | {f.detail} |')
        if len(oks) + len(infos) > 40:
            print(f'... 其余 {len(oks) + len(infos) - 40} 条数字检查已省略')


# ---------------------------------------------------------------- CSS / JS 模板

def build_css(theme: str) -> str:
    if theme == 'editorial-sage':
        vars_block = """
:root {
  color-scheme: light;
  --bg: #fafaf9;
  --bg-elevated: #fdfdfb;
  --bg-card: #f1f2ed;
  --bg-accent-soft: #e8eddf;
  --text: #242624;
  --text-muted: #62665e;
  --accent: #526546;
  --accent-hover: #3d4e36;
  --line: #e1e4db;
  --line-strong: #c7cdc0;
  --dark-surface: #29362a;
  --dark-text: #fafaf9;
  --dark-muted: #c8d1c2;
  --dark-accent: #b8cca9;
  --ribbon-bg: #29362a;
  --ribbon-text: #edf0e7;
  --footer-bg: #29362a;
  --footer-text: #d8ded0;
  --radius-card: 10px;
  --radius-btn: 7px;
  --font-display: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""
    else:
        vars_block = """
:root {
  color-scheme: light;
  --bg: #f5f1e9;
  --bg-elevated: #faf7f1;
  --bg-card: #eee8dd;
  --bg-accent-soft: #e5e4d4;
  --text: #29202d;
  --text-muted: #716771;
  --accent: #b7432b;
  --accent-hover: #8e3023;
  --line: #d9d0c8;
  --line-strong: #b9aaa5;
  --dark-surface: #29202d;
  --dark-text: #f5f1e9;
  --dark-muted: #c7bdc9;
  --dark-accent: #e9a284;
  --ribbon-bg: #29202d;
  --ribbon-text: #eee8db;
  --footer-bg: #29202d;
  --footer-text: #d7c9d7;
  --radius-card: 4px;
  --radius-btn: 2px;
  --font-display: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""

    return vars_block.strip() + """

*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  line-height: 1.75;
  -webkit-font-smoothing: antialiased;
}
::selection { background: var(--bg-accent-soft); color: var(--text); }
a { color: inherit; }
a:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px; }

html[lang="zh-CN"] .lang-en { display: none !important; }
html[lang="en"] .lang-zh { display: none !important; }

.motion-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

/* Header & Navigation */
.site-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 1000;
  pointer-events: none;
}
.header-inner {
  max-width: 1320px;
  margin: 0 auto;
  padding: 18px 5%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.wordmark {
  pointer-events: auto;
  text-decoration: none;
  font-family: var(--font-display);
  font-style: italic;
  font-weight: 600;
  font-size: 30px;
  line-height: 1;
  letter-spacing: -0.04em;
  color: var(--text);
}
.wordmark span {
  font-family: var(--font-sans);
  font-style: normal;
  font-size: 10px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  margin-left: 8px;
  color: var(--text-muted);
  vertical-align: middle;
}
#main-nav {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 10px 20px;
  background: color-mix(in srgb, var(--bg) 92%, transparent);
  backdrop-filter: blur(8px);
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
}
#main-nav a {
  text-decoration: none;
  font-size: 12px;
  letter-spacing: 0.04em;
  color: var(--text-muted);
  white-space: nowrap;
  transition: color 0.2s ease;
}
#main-nav a:hover, #main-nav a.active { color: var(--accent); }
.lang-switch {
  pointer-events: auto;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 12px;
  transition: background 0.2s ease, border-color 0.2s ease;
}
.lang-switch:hover { background: var(--bg-card); border-color: var(--line-strong); }
.lang-switch .sep { color: var(--line-strong); }
html[lang="zh-CN"] .lang-switch .opt-zh,
html[lang="en"] .lang-switch .opt-en { color: var(--accent); font-weight: 600; }

/* Hero */
.hero-section {
  padding: 140px 5% 84px;
  border-bottom: 1px solid var(--line);
}
.hero-container {
  max-width: 1240px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: 1.25fr 0.85fr;
  gap: 56px;
  align-items: center;
}
.hero-eyebrow {
  font-size: 11px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-muted);
  margin-bottom: 18px;
}
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  background: var(--bg-accent-soft);
  color: var(--text);
  font-size: 11px;
  letter-spacing: 0.08em;
  border-radius: 999px;
  margin-bottom: 22px;
}
.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}
.hero-editorial-title {
  margin: 0 0 18px;
  font-family: var(--font-display);
  font-size: clamp(46px, 6.2vw, 88px);
  font-weight: 500;
  line-height: 0.98;
  letter-spacing: -0.04em;
}
html[lang="zh-CN"] .hero-editorial-title {
  font-family: var(--font-sans);
  font-size: clamp(34px, 4.4vw, 58px);
  line-height: 1.18;
  letter-spacing: -0.03em;
  font-weight: 600;
}
.hero-editorial-title em {
  color: var(--accent);
  font-style: italic;
  font-weight: 500;
}
html[lang="zh-CN"] .hero-editorial-title em { font-style: normal; }
.hero-identity {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 14px;
}
.hero-name { font-size: 22px; font-weight: 600; margin: 0; }
.hero-role { font-size: 15px; color: var(--text-muted); }
.hero-desc {
  max-width: 520px;
  margin: 0 0 28px;
  font-size: 15px;
  line-height: 1.85;
  color: var(--text-muted);
}
.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 34px;
}
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 12px 22px;
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  border-radius: var(--radius-btn);
  border: 1px solid var(--line-strong);
  cursor: pointer;
  transition: background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.btn-primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); }
.btn-secondary { background: transparent; color: var(--text); }
.btn-secondary:hover { background: var(--bg-card); }
.hero-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 36px;
  padding-top: 20px;
  border-top: 1px solid var(--line);
}
.stat-num {
  display: block;
  font-family: var(--font-display);
  font-size: 36px;
  line-height: 1.1;
  font-weight: 600;
  color: var(--text);
}
.stat-label {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  color: var(--text-muted);
}

.hero-visual {
  position: relative;
  padding: 16px;
}
.image-frame {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: 140px 140px 8px 8px;
  overflow: hidden;
  padding: 12px;
}
.image-frame img {
  display: block;
  width: 100%;
  aspect-ratio: 3/4;
  object-fit: cover;
  border-radius: 130px 130px 4px 4px;
}
.monogram-plate {
  aspect-ratio: 4/5;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 36px 32px;
  background: linear-gradient(155deg, var(--bg-elevated) 0%, var(--bg-card) 100%);
  border: 1px solid var(--line);
  border-radius: 140px 140px 8px 8px;
}
.monogram-kicker {
  font-size: 10px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-muted);
}
.monogram-glyph {
  font-family: var(--font-display);
  font-style: italic;
  font-size: clamp(72px, 8vw, 118px);
  line-height: 0.9;
  color: var(--accent);
  letter-spacing: -0.05em;
}
.monogram-meta {
  border-top: 1px solid var(--line);
  padding-top: 14px;
  font-size: 12px;
  color: var(--text-muted);
}
.portrait-caption {
  margin-top: 12px;
  text-align: right;
  font-size: 10px;
  letter-spacing: 0.12em;
  color: var(--text-muted);
}

/* Discipline Ribbon */
.discipline-ribbon {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 18px 34px;
  padding: 20px 5%;
  background: var(--ribbon-bg);
  color: var(--ribbon-text);
  font-size: 12px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}
.ribbon-sep { color: var(--dark-accent); font-family: var(--font-display); font-style: italic; font-size: 18px; }

/* Shared Section Layout */
.page-section {
  max-width: 1200px;
  margin: 0 auto;
  padding: 76px 5%;
  scroll-margin-top: 72px;
}
.eyebrow {
  font-size: 10px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--accent);
  margin-bottom: 16px;
}
h2.section-title {
  margin: 0 0 22px;
  font-family: var(--font-display);
  font-size: clamp(34px, 4.4vw, 56px);
  font-weight: 500;
  line-height: 1.06;
  letter-spacing: -0.035em;
}
html[lang="zh-CN"] h2.section-title {
  font-family: var(--font-sans);
  font-size: clamp(28px, 3.3vw, 40px);
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: -0.025em;
}
h2.section-title em { color: var(--accent); font-style: italic; font-weight: 500; }
html[lang="zh-CN"] h2.section-title em { font-style: normal; }
.section-lead {
  max-width: 660px;
  margin: 0 0 34px;
  font-size: 15px;
  line-height: 1.85;
  color: var(--text-muted);
}

/* About & Education */
.about-grid {
  display: grid;
  grid-template-columns: 0.8fr 1.35fr;
  gap: 54px;
  align-items: start;
}
.about-note-card {
  padding: 28px;
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: 10px 10px 0 var(--bg-accent-soft);
}
.about-note-card .note-kicker {
  font-size: 10px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-muted);
}
.about-note-card .note-quote {
  margin: 14px 0 0;
  font-family: var(--font-display);
  font-size: 32px;
  line-height: 1.1;
  letter-spacing: -0.03em;
}
html[lang="zh-CN"] .about-note-card .note-quote {
  font-family: var(--font-sans);
  font-size: 22px;
  line-height: 1.4;
  font-weight: 500;
}
.about-note-card .note-quote em { color: var(--accent); font-style: italic; }
html[lang="zh-CN"] .about-note-card .note-quote em { font-style: normal; }
.about-greeting {
  margin: 0 0 14px;
  font-size: 24px;
  font-weight: 600;
  color: var(--accent);
}
.about-paragraphs p {
  margin: 0 0 16px;
  font-size: 15px;
  line-height: 1.9;
}
.edu-stack { display: grid; gap: 16px; margin-top: 24px; }
.edu-card {
  padding: 22px 24px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
}
.edu-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
  align-items: baseline;
  margin-bottom: 8px;
}
.edu-school { font-size: 18px; font-weight: 600; }
.edu-period { font-size: 12px; color: var(--text-muted); }
.edu-degree { font-size: 14px; color: var(--accent); font-weight: 500; margin-bottom: 10px; }
.edu-details { margin: 0; padding-left: 18px; font-size: 13.5px; color: var(--text-muted); }
.edu-details li + li { margin-top: 6px; }

/* Continuous Experience Timeline */
.exp-grid {
  position: relative;
  display: grid;
  gap: 26px;
  padding-left: 34px;
}
.exp-grid::before {
  content: '';
  position: absolute;
  left: 6px;
  top: 28px;
  bottom: 32px;
  width: 1px;
  background: var(--line-strong);
}
.exp-card {
  --timeline-color: var(--accent);
  position: relative;
  display: grid;
  grid-template-columns: 60px 1fr;
  gap: 22px;
  padding: 28px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease;
}
.exp-card::before {
  content: '';
  position: absolute;
  left: -34px;
  top: 34px;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--timeline-color);
  border: 3px solid var(--bg);
  box-shadow: 0 0 0 1px var(--timeline-color);
  transition: transform 0.25s ease, box-shadow 0.25s ease;
}
@media (hover: hover) and (pointer: fine) {
  .exp-card:hover {
    transform: translateY(-2px);
    border-color: var(--timeline-color);
    box-shadow: 0 14px 28px -18px color-mix(in srgb, var(--timeline-color) 40%, var(--text));
  }
  .exp-card:hover::before {
    transform: scale(1.25);
    box-shadow: 0 0 0 4px color-mix(in srgb, var(--timeline-color) 20%, transparent), 0 0 14px var(--timeline-color);
  }
}
.exp-brand {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-card);
  border: 1px solid var(--line);
  color: var(--timeline-color);
  font-weight: 600;
  font-size: 14px;
  text-align: center;
}
.exp-card.exp-featured {
  background: var(--dark-surface);
  border-color: var(--dark-surface);
  color: var(--dark-text);
}
.exp-card.exp-featured .exp-brand {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.exp-card.exp-featured .exp-meta,
.exp-card.exp-featured .exp-summary,
.exp-card.exp-featured .impact-strip span { color: var(--dark-muted); }
.exp-card.exp-featured .exp-pill,
.exp-card.exp-featured .tag-pill {
  background: color-mix(in srgb, var(--dark-surface) 75%, #fff);
  border-color: color-mix(in srgb, var(--dark-text) 20%, transparent);
  color: var(--dark-accent);
}
.exp-card.exp-featured .impact-strip { border-color: color-mix(in srgb, var(--dark-text) 18%, transparent); }
.exp-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
  align-items: baseline;
}
.exp-company { margin: 0; font-size: 21px; font-weight: 600; }
.exp-role { font-size: 14px; font-weight: 500; color: var(--accent); margin-top: 2px; }
.exp-card.exp-featured .exp-role { color: var(--dark-accent); }
.exp-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.exp-pill {
  font-size: 11px;
  padding: 4px 10px;
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: 3px;
  color: var(--text-muted);
}
.exp-summary { margin: 12px 0 0; font-size: 14px; color: var(--text-muted); }
.impact-strip {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 14px;
  padding: 16px 0;
  margin: 16px 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}
.impact-strip strong {
  display: block;
  font-family: var(--font-display);
  font-size: 30px;
  line-height: 1.05;
  font-weight: 600;
}
.impact-strip span { display: block; margin-top: 4px; font-size: 11px; color: var(--text-muted); }
.exp-list {
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 10px;
}
.exp-list li {
  position: relative;
  padding-left: 16px;
  font-size: 14px;
  line-height: 1.85;
}
.exp-list li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0.78em;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--timeline-color);
}
.tags-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.tag-pill {
  font-size: 11px;
  padding: 4px 10px;
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: 3px;
  color: var(--text-muted);
}

/* Skills Band */
.skills-band {
  background: linear-gradient(180deg, var(--bg-card) 0%, var(--bg) 100%);
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}
.skills-editorial {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 40px;
  align-items: end;
  margin-bottom: 36px;
}
.skills-display {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(38px, 5vw, 66px);
  font-weight: 500;
  line-height: 1.04;
  letter-spacing: -0.04em;
}
html[lang="zh-CN"] .skills-display {
  font-family: var(--font-sans);
  font-size: clamp(28px, 3.6vw, 44px);
  font-weight: 600;
  line-height: 1.25;
}
.skills-display em { color: var(--accent); font-style: italic; }
html[lang="zh-CN"] .skills-display em { font-style: normal; }
.method-index {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--line-strong);
}
.method-index-item small {
  display: block;
  font-family: var(--font-display);
  font-style: italic;
  font-size: 15px;
  color: var(--accent);
}
.method-index-item span { font-size: 12px; color: var(--text-muted); }
.skills-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  border-top: 1px solid var(--line-strong);
}
.skill-category {
  padding: 24px 24px 24px 0;
  border-right: 1px solid var(--line);
}
.skill-category:not(:first-child) { padding-left: 24px; }
.skill-category:last-child { border-right: 0; }
.skill-category h4 { margin: 0 0 10px; font-size: 17px; font-weight: 600; }
.skill-category p { margin: 0 0 14px; font-size: 13.5px; color: var(--text-muted); }

/* Projects & AI Assistant */
.projects-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 22px;
}
.project-card {
  padding: 28px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-top: 2px solid var(--accent);
  border-radius: var(--radius-card);
  display: flex;
  flex-direction: column;
}
.project-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: baseline;
  flex-wrap: wrap;
}
.project-card h3 { margin: 0; font-size: 22px; font-weight: 600; }
.project-period { font-size: 12px; color: var(--text-muted); }
.project-role { font-size: 13px; color: var(--accent); margin: 4px 0 12px; font-weight: 500; }
.project-links { display: flex; flex-wrap: wrap; gap: 12px; margin-top: auto; padding-top: 18px; }
.project-link {
  font-size: 13px;
  font-weight: 500;
  color: var(--accent);
  text-decoration: none;
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
  padding-bottom: 2px;
}
.project-link:hover { border-bottom-color: var(--accent); }

.ai-project {
  margin-top: 32px;
  padding: 30px;
  background: var(--bg-elevated);
  border: 1px solid var(--line-strong);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius-card);
}
.ai-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}
.ai-header h3 { margin: 0 0 8px; font-size: 24px; font-weight: 600; }
.ai-header p { margin: 0; max-width: 680px; font-size: 14px; color: var(--text-muted); }
.ai-questions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}
.ai-question-chip {
  padding: 7px 12px;
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  font-size: 12.5px;
  color: var(--text);
}
.demo-on-demand { margin-top: 20px; }
.demo-frame-wrap {
  display: none;
  margin-top: 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  overflow: hidden;
  background: #fff;
}
.demo-on-demand.is-active .demo-frame-wrap { display: block; }
.demo-on-demand.is-active [data-demo-launch] { display: none; }
.demo-frame-wrap iframe { width: 100%; height: 520px; border: 0; display: block; }

/* Optional Gallery & Lightbox */
.curated-gallery {
  margin-top: 32px;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 18px;
}
.gallery-item {
  margin: 0;
  cursor: zoom-in;
}
.gallery-item img {
  display: block;
  width: 100%;
  aspect-ratio: 4/3;
  object-fit: cover;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  transition: transform 0.3s ease;
}
.gallery-item:hover img { transform: translateY(-2px); }
.gallery-item figcaption {
  display: flex;
  gap: 10px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-muted);
}
.frame-number { font-family: var(--font-display); color: var(--accent); }

.lightbox {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: none;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(20, 18, 22, 0.86);
}
.lightbox.is-open { display: flex; }
.lightbox-inner { position: relative; max-width: 920px; max-height: 90vh; text-align: center; }
.lightbox-inner img { max-width: 100%; max-height: 80vh; border-radius: 4px; }
.lightbox-caption { margin-top: 10px; font-size: 13px; color: #eee; }
.lightbox-close {
  position: absolute;
  top: -14px;
  right: -14px;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: #1c1a1e;
  color: #fff;
  font-size: 18px;
  cursor: pointer;
}

/* Contact & Footer */
.contact-section { border-top: 1px solid var(--line); }
.contact-spread {
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  gap: 48px;
  align-items: start;
}
.contact-links { display: grid; gap: 16px; }
.contact-link {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
  text-decoration: none;
  overflow-wrap: anywhere;
}
.contact-link:hover .contact-val { color: var(--accent); }
.contact-label { font-size: 12px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-muted); }
.contact-val { font-size: 15px; font-weight: 500; transition: color 0.2s ease; }
.availability-pill {
  display: inline-block;
  margin-top: 16px;
  padding: 8px 14px;
  background: var(--bg-accent-soft);
  border-radius: var(--radius-btn);
  font-size: 13px;
}

footer {
  padding: 28px 5%;
  background: var(--footer-bg);
  color: var(--footer-text);
  font-size: 12px;
}
.footer-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
}

/* Mobile Responsive */
@media (max-width: 768px) {
  .header-inner { padding: 14px 5%; }
  #main-nav {
    position: fixed;
    left: 4%;
    right: 4%;
    bottom: 14px;
    justify-content: space-around;
    gap: 4px;
    padding: 12px 10px;
    border-radius: 999px;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.14);
  }
  #main-nav a { font-size: 11px; }
  .hero-section { padding: 100px 5% 54px; }
  .hero-container, .about-grid, .skills-editorial, .contact-spread {
    grid-template-columns: 1fr;
    gap: 28px;
  }
  .page-section { padding: 48px 5%; }
  .exp-grid { padding-left: 22px; gap: 20px; }
  .exp-grid::before { left: 4px; }
  .exp-card { grid-template-columns: 1fr; gap: 14px; padding: 20px 18px; }
  .exp-card::before { left: -24px; top: 26px; }
  .skills-grid { grid-template-columns: 1fr; }
  .skill-category, .skill-category:not(:first-child) {
    padding: 18px 0;
    border-right: 0;
    border-bottom: 1px solid var(--line);
  }
  .skill-category:last-child { border-bottom: 0; }
  footer { padding-bottom: 84px; }
}

@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto !important; }
  *, *::before, *::after { animation: none !important; transition: none !important; }
  .exp-card:hover { transform: none; }
}

@media print {
  .site-header, #main-nav, .lang-switch, .hero-actions, .hero-visual, .discipline-ribbon,
  .ai-project, .curated-gallery, .lightbox, .btn { display: none !important; }
  body { background: #fff !important; color: #000 !important; font-size: 10pt; line-height: 1.5; }
  .hero-section { padding: 12px 0 18px; border-bottom: 1px solid #ccc; }
  .hero-container { grid-template-columns: 1fr; }
  .page-section { padding: 14px 0; max-width: none; }
  .skills-band { background: #fff !important; border: 0; }
  .exp-grid { padding-left: 0; gap: 12px; }
  .exp-grid::before, .exp-card::before { display: none; }
  .exp-card, .exp-card.exp-featured, .edu-card, .project-card {
    background: #fff !important;
    color: #000 !important;
    border: 1px solid #ccc !important;
    box-shadow: none !important;
    padding: 12px 14px;
    break-inside: avoid;
  }
  .exp-card.exp-featured .exp-brand { background: #eee !important; color: #000 !important; }
  .exp-card.exp-featured .exp-meta,
  .exp-card.exp-featured .exp-summary,
  .exp-card.exp-featured .impact-strip span,
  .exp-card.exp-featured .exp-role { color: #333 !important; }
  footer { background: #fff !important; color: #444 !important; border-top: 1px solid #ccc; padding: 10px 0; }
}
""".lstrip()


def build_js() -> str:
    return """(() => {
  'use strict';
  const root = document.documentElement;
  const langBtn = document.querySelector('[data-lang-toggle]');
  const defaultLang = root.dataset.defaultLang === 'en' ? 'en' : 'zh-CN';

  function applyLang(lang) {
    const normalized = lang === 'en' ? 'en' : 'zh-CN';
    root.lang = normalized;
    const title = normalized === 'en' ? root.dataset.titleEn : root.dataset.titleZh;
    if (title) document.title = title;
    if (langBtn) langBtn.setAttribute('aria-pressed', normalized === 'en' ? 'true' : 'false');
    try { localStorage.setItem('portfolio_lang', normalized); } catch (_) {}
  }

  let savedLang = null;
  try { savedLang = localStorage.getItem('portfolio_lang'); } catch (_) {}
  applyLang(savedLang === 'en' || savedLang === 'zh-CN' ? savedLang : defaultLang);

  langBtn?.addEventListener('click', () => {
    applyLang(root.lang === 'en' ? 'zh-CN' : 'en');
  });

  // Restrained accessible viewport count-up
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const formatter = new Intl.NumberFormat('en-US');
  const running = new Map();
  const counters = [...document.querySelectorAll('[data-count]')];

  function countUp(el) {
    if (el.dataset.counted || reduce.matches) return;
    const target = Number(el.dataset.count);
    if (!Number.isFinite(target)) return;
    el.dataset.counted = 'true';
    const suffix = el.dataset.suffix || '';
    const final = el.textContent.trim();
    const visual = document.createElement('span');
    visual.setAttribute('aria-hidden', 'true');
    const accessible = document.createElement('span');
    accessible.className = 'motion-sr-only';
    accessible.textContent = final;
    el.replaceChildren(visual, accessible);

    const finish = () => { el.textContent = final; running.delete(el); };
    const state = { frame: 0, finish };
    running.set(el, state);
    let start;
    const duration = 1200 + Math.min(700, target / 20);
    function step(now) {
      if (reduce.matches) { finish(); return; }
      if (start === undefined) start = now;
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 4);
      visual.textContent = formatter.format(Math.round(target * eased)) + suffix;
      if (progress < 1) state.frame = requestAnimationFrame(step);
      else finish();
    }
    visual.textContent = '0' + suffix;
    state.frame = requestAnimationFrame(step);
  }

  let observer;
  if ('IntersectionObserver' in window && !reduce.matches) {
    observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          countUp(entry.target);
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.6 });
    counters.forEach(el => observer.observe(el));
  }

  reduce.addEventListener?.('change', () => {
    if (!reduce.matches) return;
    observer?.disconnect();
    for (const st of [...running.values()]) {
      cancelAnimationFrame(st.frame);
      st.finish();
    }
  });

  // On-demand AI Assistant iframe loader
  document.querySelectorAll('[data-demo-launch]').forEach(btn => {
    btn.addEventListener('click', () => {
      const wrap = btn.closest('.demo-on-demand');
      const frame = wrap?.querySelector('iframe');
      if (!frame || !frame.dataset.src) return;
      frame.src = frame.dataset.src;
      wrap.classList.add('is-active');
      frame.focus();
    }, { once: true });
  });

  // Scroll-spy for section nav
  const navLinks = [...document.querySelectorAll('#main-nav a[href^="#"]')];
  if ('IntersectionObserver' in window && navLinks.length) {
    const sections = navLinks
      .map(a => document.querySelector(a.getAttribute('href')))
      .filter(Boolean);
    const navObserver = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        const id = '#' + entry.target.id;
        navLinks.forEach(a => a.classList.toggle('active', a.getAttribute('href') === id));
      });
    }, { rootMargin: '-35% 0px -55% 0px' });
    sections.forEach(sec => navObserver.observe(sec));
  }

  // Accessible Lightbox for optional gallery
  const lightbox = document.getElementById('portfolio-lightbox');
  if (lightbox) {
    const lbImg = lightbox.querySelector('#lightbox-img');
    const lbCap = lightbox.querySelector('.lightbox-caption');
    const lbClose = lightbox.querySelector('.lightbox-close');
    const closeLb = () => {
      lightbox.classList.remove('is-open');
      lightbox.setAttribute('aria-hidden', 'true');
      if (lbImg) lbImg.removeAttribute('src');
    };
    const openItem = item => {
      const img = item.querySelector('img');
      if (!img || !lbImg) return;
      lbImg.src = img.src;
      lbImg.alt = img.alt || '';
      if (lbCap) {
        const capText = item.querySelector('figcaption')?.textContent?.trim() || '';
        lbCap.textContent = capText;
      }
      lightbox.classList.add('is-open');
      lightbox.setAttribute('aria-hidden', 'false');
      lbClose?.focus();
    };
    document.querySelectorAll('.gallery-item').forEach(item => {
      item.addEventListener('click', () => openItem(item));
      item.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          openItem(item);
        }
      });
    });
    lbClose?.addEventListener('click', closeLb);
    lightbox.addEventListener('click', e => {
      if (e.target === lightbox) closeLb();
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && lightbox.classList.contains('is-open')) closeLb();
    });
  }
})();
"""


# ---------------------------------------------------------------- HTML 构建

def render_metric_value(item: Dict[str, Any], tag: str = 'strong', cls: str = '') -> str:
    cls_attr = f' class="{esc(cls)}"' if cls else ''
    if 'count' in item and item['count'] is not None:
        try:
            num = int(float(item['count']))
        except (TypeError, ValueError):
            num = 0
        suf_zh, suf_en = bi_pair(item.get('suffix') or '')
        if suf_zh == suf_en:
            display = f'{num:,}{suf_zh}'
            return f'<{tag}{cls_attr} data-count="{num}" data-suffix="{esc(suf_zh)}">{esc(display)}</{tag}>'
        cls_zh = f'{cls} lang-zh'.strip()
        cls_en = f'{cls} lang-en'.strip()
        disp_zh = f'{num:,}{suf_zh}'
        disp_en = f'{num:,}{suf_en}'
        return (
            f'<{tag} class="{esc(cls_zh)}" data-count="{num}" data-suffix="{esc(suf_zh)}">{esc(disp_zh)}</{tag}>'
            f'<{tag} class="{esc(cls_en)}" data-count="{num}" data-suffix="{esc(suf_en)}">{esc(disp_en)}</{tag}>'
        )
    val_zh, val_en = bi_pair(item.get('value', ''))
    if val_zh == val_en:
        return f'<{tag}{cls_attr}>{esc(val_zh)}</{tag}>'
    return (
        f'<{tag}{cls_attr}>'
        f'<span class="lang-zh">{esc(val_zh)}</span>'
        f'<span class="lang-en">{esc(val_en)}</span>'
        f'</{tag}>'
    )


def render_html(data: Dict[str, Any], theme: str, inline_css: Optional[str] = None, inline_js: Optional[str] = None) -> str:
    meta = data.get('meta', {})
    hero = data.get('hero', {})
    about = data.get('about', {})
    exp = data.get('experience', {})
    skills = data.get('skills', {})
    projects = data.get('projects', {})
    gallery = data.get('gallery') or []
    contact = data.get('contact', {})
    footer = data.get('footer', {})

    default_lang = 'en' if data.get('default_lang') == 'en' else 'zh-CN'
    title_zh, title_en = bi_pair(meta.get('title') or hero.get('name') or 'Portfolio')
    desc_zh, desc_en = bi_pair(meta.get('description') or hero.get('summary') or '')
    monogram = esc(meta.get('monogram') or 'P')
    brand_html = render_bi(meta.get('brand_text') or hero.get('name') or '')
    accent_default = '#526546' if theme == 'editorial-sage' else '#b7432b'

    # 1. Hero
    hero_actions_html = []
    for act in hero.get('actions') or []:
        href = sanitize_url(act.get('href', '#'))
        if not href:
            continue
        cls = 'btn btn-primary' if act.get('style') == 'primary' else 'btn btn-secondary'
        hero_actions_html.append(f'<a class="{cls}" href="{esc(href)}">{render_bi(act.get("label"))}</a>')

    hero_stats_html = []
    for st in hero.get('stats') or []:
        num_html = render_metric_value(st, tag='span', cls='stat-num')
        hero_stats_html.append(f'<div>{num_html}<span class="stat-label">{render_bi(st.get("label"))}</span></div>')

    portrait_url = sanitize_url(hero.get('portrait', ''))
    if portrait_url:
        name_zh, _ = bi_pair(hero.get('name') or 'Portrait')
        visual_inner = f'<div class="image-frame"><img src="{esc(portrait_url)}" alt="{esc(name_zh)}" loading="eager"></div>'
    else:
        visual_inner = (
            f'<div class="monogram-plate">'
            f'<div class="monogram-kicker">{render_bi(hero.get("eyebrow") or "PORTFOLIO")}</div>'
            f'<div class="monogram-glyph" aria-hidden="true">{monogram}</div>'
            f'<div class="monogram-meta">{render_bi(hero.get("role") or "")}</div>'
            f'</div>'
        )
    portrait_note = hero.get('portrait_note')
    portrait_note_html = f'<div class="portrait-caption">{render_bi(portrait_note)}</div>' if portrait_note else ''

    ribbon_items = hero.get('ribbon') or []
    ribbon_html = ''
    if ribbon_items:
        chunks = []
        for idx, item in enumerate(ribbon_items):
            if idx > 0:
                chunks.append('<span class="ribbon-sep" aria-hidden="true">/</span>')
            chunks.append(f'<span>{render_bi(item)}</span>')
        ribbon_html = f'<div class="discipline-ribbon" aria-label="Focus Areas">{"".join(chunks)}</div>'

    # 2. About & Education
    about_paras = ''.join(f'<p>{render_bi(p)}</p>' for p in (about.get('paragraphs') or []))
    edu_cards = []
    for ed in about.get('education') or []:
        det_items = ''.join(f'<li>{render_bi(d)}</li>' for d in (ed.get('details') or []))
        det_ul = f'<ul class="edu-details">{det_items}</ul>' if det_items else ''
        edu_cards.append(
            f'<article class="edu-card">'
            f'<div class="edu-top"><span class="edu-school">{render_bi(ed.get("school"))}</span>'
            f'<span class="edu-period">{esc(ed.get("period", ""))}</span></div>'
            f'<div class="edu-degree">{render_bi(ed.get("degree"))}</div>'
            f'{det_ul}'
            f'</article>'
        )

    # 3. Experience Timeline
    exp_cards = []
    for item in exp.get('items') or []:
        b_color = safe_color(item.get('brand_color'), accent_default)
        featured_cls = ' exp-featured' if item.get('featured') else ''
        pills = []
        if item.get('period'):
            pills.append(f'<span class="exp-pill">{esc(item["period"])}</span>')
        if item.get('location'):
            pills.append(f'<span class="exp-pill">{render_bi(item["location"])}</span>')
        pills_html = f'<div class="exp-pills">{"".join(pills)}</div>' if pills else ''

        imp_items = item.get('impact') or []
        imp_html = ''
        if imp_items:
            cells = ''.join(
                f'<div>{render_metric_value(m)}<span>{render_bi(m.get("label"))}</span></div>'
                for m in imp_items
            )
            imp_html = f'<div class="impact-strip">{cells}</div>'

        bullets_html = ''.join(f'<li>{render_bi(b)}</li>' for b in (item.get('bullets') or []))
        tags_html = ''.join(f'<span class="tag-pill">{render_bi(t)}</span>' for t in (item.get('tags') or []))
        tags_row = f'<div class="tags-row">{tags_html}</div>' if tags_html else ''
        summary_html = f'<p class="exp-summary">{render_bi(item.get("summary"))}</p>' if item.get('summary') else ''

        exp_cards.append(
            f'<article class="exp-card{featured_cls}" style="--timeline-color:{esc(b_color)}">'
            f'<div class="exp-brand" aria-hidden="true">{render_bi(item.get("org_short") or "EXP")}</div>'
            f'<div class="exp-body">'
            f'<div class="exp-top"><div>'
            f'<h3 class="exp-company">{render_bi(item.get("org"))}</h3>'
            f'<div class="exp-role">{render_bi(item.get("role"))}</div>'
            f'</div>{pills_html}</div>'
            f'{summary_html}{imp_html}'
            f'<ul class="exp-list">{bullets_html}</ul>'
            f'{tags_row}'
            f'</div></article>'
        )

    # 4. Skills
    idx_notes = ''.join(
        f'<div class="method-index-item"><small>{esc(n.get("num", ""))}</small><span>{render_bi(n.get("label"))}</span></div>'
        for n in (skills.get('index_notes') or [])
    )
    idx_html = f'<div class="method-index">{idx_notes}</div>' if idx_notes else ''
    skill_cats = []
    for cat in skills.get('categories') or []:
        cat_desc = f'<p>{render_bi(cat.get("description"))}</p>' if cat.get('description') else ''
        cat_tags = ''.join(f'<span class="tag-pill">{render_bi(t)}</span>' for t in (cat.get('tags') or []))
        skill_cats.append(
            f'<article class="skill-category">'
            f'<h4>{render_bi(cat.get("title"))}</h4>'
            f'{cat_desc}<div class="tags-row">{cat_tags}</div>'
            f'</article>'
        )

    # 5. Projects + On-Demand AI Q&A + Optional Gallery
    proj_cards = []
    for p in projects.get('items') or []:
        p_metrics = p.get('metrics') or []
        p_imp = ''
        if p_metrics:
            cells = ''.join(f'<div>{render_metric_value(m)}<span>{render_bi(m.get("label"))}</span></div>' for m in p_metrics)
            p_imp = f'<div class="impact-strip">{cells}</div>'
        p_bullets = ''.join(f'<li>{render_bi(b)}</li>' for b in (p.get('bullets') or []))
        p_tags = ''.join(f'<span class="tag-pill">{render_bi(t)}</span>' for t in (p.get('tags') or []))
        p_links = []
        for lk in p.get('links') or []:
            href = sanitize_url(lk.get('href', ''), allow_relative=True)
            if not href:
                continue
            ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith(('http://', 'https://')) else ''
            p_links.append(f'<a class="project-link" href="{esc(href)}"{ext}>{render_bi(lk.get("label"))} ↗</a>')
        links_row = f'<div class="project-links">{"".join(p_links)}</div>' if p_links else ''
        proj_cards.append(
            f'<article class="project-card">'
            f'<div class="project-header"><h3>{render_bi(p.get("title"))}</h3>'
            f'<span class="project-period">{esc(p.get("period", ""))}</span></div>'
            f'<div class="project-role">{render_bi(p.get("role"))}</div>'
            f'<p class="exp-summary">{render_bi(p.get("summary"))}</p>'
            f'{p_imp}<ul class="exp-list">{p_bullets}</ul>'
            f'<div class="tags-row">{p_tags}</div>{links_row}'
            f'</article>'
        )

    ai = projects.get('ai_assistant') or {}
    ai_html = ''
    if ai:
        qs_html = ''.join(f'<span class="ai-question-chip">{render_bi(q)}</span>' for q in (ai.get('sample_questions') or []))
        qs_block = f'<div class="ai-questions">{qs_html}</div>' if qs_html else ''
        iframe_url = sanitize_url(ai.get('iframe_url', ''), allow_relative=False)
        if iframe_url:
            launch_lbl = ai.get('launch_label') or {'zh': '点击启动 AI 问答', 'en': 'Launch AI Q&A'}
            demo_block = (
                f'<div class="demo-on-demand">'
                f'<button type="button" class="btn btn-primary" data-demo-launch>{render_bi(launch_lbl)}</button>'
                f'<div class="demo-frame-wrap">'
                f'<iframe title="AI Q&A Assistant" data-src="{esc(iframe_url)}" loading="lazy" referrerpolicy="no-referrer"></iframe>'
                f'</div></div>'
            )
        else:
            demo_block = (
                f'<p class="exp-summary">'
                f'<span class="lang-zh">提示：在 <code>portfolio.json</code> 的 <code>projects.ai_assistant.iframe_url</code> 填入 Dify / Coze 嵌入链接即可启用点击按需对话。</span>'
                f'<span class="lang-en">Tip: Add your Dify/Coze URL to <code>projects.ai_assistant.iframe_url</code> to enable click-to-load Q&amp;A.</span>'
                f'</p>'
            )
        ai_html = (
            f'<div class="ai-project">'
            f'<div class="ai-header"><div>'
            f'<h3>{render_bi(ai.get("title"))}</h3>'
            f'<p>{render_bi(ai.get("description"))}</p>'
            f'</div></div>{qs_block}{demo_block}'
            f'</div>'
        )

    gallery_html = ''
    lightbox_html = ''
    if gallery:
        g_items = []
        for i, g in enumerate(gallery, 1):
            src = sanitize_url(g.get('src', ''))
            if not src:
                continue
            alt_zh, _ = bi_pair(g.get('alt') or g.get('caption') or f'Gallery {i}')
            num = esc(g.get('number') or f'{i:02d}')
            g_items.append(
                f'<figure class="gallery-item" tabindex="0">'
                f'<img src="{esc(src)}" alt="{esc(alt_zh)}" loading="lazy">'
                f'<figcaption><span class="frame-number">{num}</span><span>{render_bi(g.get("caption") or "")}</span></figcaption>'
                f'</figure>'
            )
        if g_items:
            gallery_html = f'<div class="curated-gallery">{"".join(g_items)}</div>'
            lightbox_html = (
                '<div id="portfolio-lightbox" class="lightbox" role="dialog" aria-modal="true" aria-hidden="true">'
                '<div class="lightbox-inner">'
                '<button type="button" class="lightbox-close" aria-label="Close">×</button>'
                '<img id="lightbox-img" alt="">'
                '<div class="lightbox-caption"></div>'
                '</div></div>'
            )

    # 6. Contact & Footer
    c_links = []
    for lk in contact.get('links') or []:
        href = sanitize_url(lk.get('href', ''), allow_relative=True)
        if not href:
            continue
        ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith(('http://', 'https://')) else ''
        c_links.append(
            f'<a class="contact-link" href="{esc(href)}"{ext}>'
            f'<span class="contact-label">{render_bi(lk.get("label"))}</span>'
            f'<span class="contact-val">{render_bi(lk.get("value"))}</span>'
            f'</a>'
        )
    avail_html = f'<div class="availability-pill">{render_bi(contact.get("availability"))}</div>' if contact.get('availability') else ''

    css_tag = f'<style>\n{inline_css}\n</style>' if inline_css is not None else '<link rel="stylesheet" href="styles.css">'
    js_tag = f'<script>\n{inline_js}\n</script>' if inline_js is not None else '<script src="app.js" defer></script>'

    return f"""<!DOCTYPE html>
<html lang="{esc(default_lang)}" data-default-lang="{esc(default_lang)}" data-title-zh="{esc(title_zh)}" data-title-en="{esc(title_en)}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title_zh if default_lang == 'zh-CN' else title_en)}</title>
  <meta name="description" content="{esc(desc_zh or desc_en)}">
  {css_tag}
</head>
<body>
  <header class="site-header">
    <div class="header-inner">
      <a class="wordmark" href="#hero">{monogram}<span>{brand_html}</span></a>
      <nav id="main-nav" aria-label="Primary Navigation">
        <a href="#about"><span class="lang-zh">关于</span><span class="lang-en">About</span></a>
        <a href="#experience"><span class="lang-zh">经历</span><span class="lang-en">Experience</span></a>
        <a href="#skills"><span class="lang-zh">技能</span><span class="lang-en">Skills</span></a>
        <a href="#projects"><span class="lang-zh">作品</span><span class="lang-en">Projects</span></a>
        <a href="#contact"><span class="lang-zh">联系</span><span class="lang-en">Contact</span></a>
      </nav>
      <button type="button" class="lang-switch" data-lang-toggle aria-label="Switch language">
        <span class="opt-zh">中</span><span class="sep">/</span><span class="opt-en">EN</span>
      </button>
    </div>
  </header>

  <main>
    <section id="hero" class="hero-section">
      <div class="hero-container">
        <div class="hero-text-side">
          <div class="hero-eyebrow">{render_bi(hero.get("eyebrow"))}</div>
          <div class="status-badge"><span class="status-dot" aria-hidden="true"></span><span>{render_bi(hero.get("status"))}</span></div>
          <h1 class="hero-editorial-title">{render_bi(hero.get("headline"), allow_em=True)}</h1>
          <div class="hero-identity">
            <h2 class="hero-name">{render_bi(hero.get("name"))}</h2>
            <span class="hero-role">{render_bi(hero.get("role"))}</span>
          </div>
          <p class="hero-desc">{render_bi(hero.get("summary"))}</p>
          <div class="hero-actions">{"".join(hero_actions_html)}</div>
          <div class="hero-stats">{"".join(hero_stats_html)}</div>
        </div>
        <div class="hero-visual">
          {visual_inner}
          {portrait_note_html}
        </div>
      </div>
    </section>

    {ribbon_html}

    <section id="about" class="page-section">
      <div class="eyebrow">{render_bi(about.get("eyebrow"))}</div>
      <h2 class="section-title">{render_bi(about.get("title"), allow_em=True)}</h2>
      <div class="about-grid">
        <aside class="about-note-card">
          <div class="note-kicker">{render_bi(about.get("note_kicker"))}</div>
          <p class="note-quote">{render_bi(about.get("note_quote"), allow_em=True)}</p>
        </aside>
        <div>
          <h3 class="about-greeting">{render_bi(about.get("greeting"))}</h3>
          <div class="about-paragraphs">{about_paras}</div>
          <div class="edu-stack">{"".join(edu_cards)}</div>
        </div>
      </div>
    </section>

    <section id="experience" class="page-section">
      <div class="eyebrow">{render_bi(exp.get("eyebrow"))}</div>
      <h2 class="section-title">{render_bi(exp.get("title"), allow_em=True)}</h2>
      <p class="section-lead">{render_bi(exp.get("lead"))}</p>
      <div class="exp-grid">{"".join(exp_cards)}</div>
    </section>

    <div class="skills-band">
      <section id="skills" class="page-section">
        <div class="eyebrow">{render_bi(skills.get("eyebrow"))}</div>
        <div class="skills-editorial">
          <div>
            <span class="eyebrow">{render_bi(skills.get("kicker"))}</span>
            <h2 class="skills-display">{render_bi(skills.get("display_title"), allow_em=True)}</h2>
          </div>
          <div>
            <p class="section-lead" style="margin-bottom:0">{render_bi(skills.get("summary"))}</p>
            {idx_html}
          </div>
        </div>
        <div class="skills-grid">{"".join(skill_cats)}</div>
      </section>
    </div>

    <section id="projects" class="page-section">
      <div class="eyebrow">{render_bi(projects.get("eyebrow"))}</div>
      <h2 class="section-title">{render_bi(projects.get("title"), allow_em=True)}</h2>
      <p class="section-lead">{render_bi(projects.get("lead"))}</p>
      <div class="projects-grid">{"".join(proj_cards)}</div>
      {ai_html}
      {gallery_html}
    </section>

    <section id="contact" class="page-section contact-section">
      <div class="contact-spread">
        <div>
          <div class="eyebrow">{render_bi(contact.get("eyebrow"))}</div>
          <h2 class="section-title">{render_bi(contact.get("title"), allow_em=True)}</h2>
          <p class="section-lead" style="margin-bottom:0">{render_bi(contact.get("summary"))}</p>
          {avail_html}
        </div>
        <div class="contact-links">{"".join(c_links)}</div>
      </div>
    </section>
  </main>

  <footer>
    <div class="footer-inner">
      <span>{brand_html}</span>
      <span>{render_bi(footer.get("note"))}</span>
    </div>
  </footer>

  {lightbox_html}
  {js_tag}
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description='Render a bilingual Editorial portfolio site from portfolio.json')
    ap.add_argument('input_json', type=Path, help='Path to portfolio.json')
    ap.add_argument('-o', '--output', type=Path, required=True, help='Output directory (multi-file) or .html file (--single-file)')
    ap.add_argument('--single-file', action='store_true', help='Inline CSS and JS into a single self-contained HTML file')
    ap.add_argument('--theme', choices=['editorial-warm', 'editorial-sage'], default=None, help='Override JSON theme')
    ap.add_argument('--audit-library', type=Path, default=None, help='Optional experience library path for full privacy & banned-number audit')
    ap.add_argument('--redact', action='append', default=[], help='Sensitive term to block before rendering (repeatable or comma-separated)')
    ap.add_argument('--allow-phone', action='store_true', help='Allow 11-digit CN phone numbers during public-safety audit')
    args = ap.parse_args()

    if not args.input_json.is_file():
        print(f'找不到输入文件：{args.input_json}', file=sys.stderr)
        sys.exit(2)

    data = json.loads(args.input_json.read_text(encoding='utf-8'))
    theme = args.theme or data.get('theme') or 'editorial-warm'
    if theme not in {'editorial-warm', 'editorial-sage'}:
        print(f'不支持的主题 {theme}，仅支持 editorial-warm / editorial-sage', file=sys.stderr)
        sys.exit(2)

    extra_redacts = parse_redact_args(args.redact)
    passed, findings, checked_count = audit_portfolio(
        data, args.audit_library, allow_phone=args.allow_phone, extra_redact_terms=extra_redacts
    )
    print_audit_report(passed, findings, args.audit_library, checked_count, extra_redacts)
    if not passed:
        print('\n审计未通过：已中止网站生成，请先清理违规内容或禁用数字。', file=sys.stderr)
        sys.exit(1)

    css = build_css(theme)
    js = build_js()

    if args.single_file:
        out_html = args.output / 'index.html' if args.output.suffix.lower() not in {'.html', '.htm'} else args.output
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_html(data, theme, inline_css=css, inline_js=js), encoding='utf-8')
        print(f'OUT (single-file, {theme}): {out_html} ({out_html.stat().st_size:,} bytes)')
    else:
        out_dir = args.output
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / 'styles.css').write_text(css, encoding='utf-8')
        (out_dir / 'app.js').write_text(js, encoding='utf-8')
        index_path = out_dir / 'index.html'
        index_path.write_text(render_html(data, theme), encoding='utf-8')
        print(f'OUT (multi-file, {theme}): {out_dir}/index.html, styles.css, app.js')


if __name__ == '__main__':
    main()
