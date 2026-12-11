#!/usr/bin/env python3
"""将结构化个人网站 JSON（portfolio.json）渲染为个性化中英双语电子简历网站，
默认执行基础公网安全审计（拦截 🔴/🚫、未授权手机号及 --redact 自定义敏感词），
并支持叠加 --audit-library 对「经历素材库」执行全量隐私与禁用数字红线审计，
或通过 --audit-only 单独执行门禁校验以便手工定制网页。

用法：
    # 独立模式（指定主题与 1–3 个互动特效）
    python3 render_portfolio.py portfolio.json -o ./dist --theme swiss-bento --effects pull-lamp,slot-machine

    # 联动素材库模式（叠加素材库 redact_terms / drop_patterns / 禁用数字审计）
    python3 render_portfolio.py portfolio.json -o ./dist --audit-library <素材库目录>

    # 仅审计门禁模式（不生成 HTML/CSS/JS，退出码 0=PASS / 1=FAIL）
    python3 render_portfolio.py portfolio.json --audit-only --audit-library <素材库目录>

    # 单文件自包含模式（CSS/JS 内联到单个 HTML）
    python3 render_portfolio.py portfolio.json -o ./dist/portfolio.html --single-file

仅依赖 Python 3.9+ 标准库。
"""
import argparse
import html
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

CONFIG_NAME = '公开导出配置.json'
SKIP_DIRS = {'简历草稿', 'drafts', 'outputs', '模板', 'templates', '导出问答包', 'exports', '__pycache__'}
DERIVED_INDEX_NAMES = {'README.md', '00_经历总览.md', '10_JD_适配索引.md', '11_来源索引.md'}
DERIVED_PREFIXES = ('00b_',)

VALID_THEMES = ('editorial-warm', 'editorial-sage', 'studio-noir', 'swiss-bento', 'playful-zine')
VALID_EFFECTS = (
    'slot-machine',
    'custom-cursor',
    'pull-lamp',
    'stamp',
    'polaroid-gallery',
    'scroll-progress',
    'card-tilt',
    'magnetic-buttons',
    'typewriter-headline',
    'confetti-contact',
)
VALID_TYPOGRAPHIES = ('editorial-serif', 'swiss-sans', 'mono-tech', 'zine-display')
VALID_SURFACES = ('minimal', 'elevated', 'bordered', 'brutalist')
VALID_DENSITIES = ('compact', 'balanced', 'airy')
VALID_LAYOUTS = ('editorial', 'bento', 'zine', 'minimal')

THEME_TOKEN_DEFAULTS = {
    'editorial-warm': {
        'typography': 'editorial-serif',
        'surface_style': 'bordered',
        'density': 'balanced',
        'layout': 'editorial',
    },
    'editorial-sage': {
        'typography': 'editorial-serif',
        'surface_style': 'bordered',
        'density': 'balanced',
        'layout': 'editorial',
    },
    'studio-noir': {
        'typography': 'editorial-serif',
        'surface_style': 'bordered',
        'density': 'balanced',
        'layout': 'editorial',
    },
    'swiss-bento': {
        'typography': 'swiss-sans',
        'surface_style': 'bordered',
        'density': 'balanced',
        'layout': 'bento',
    },
    'playful-zine': {
        'typography': 'zine-display',
        'surface_style': 'brutalist',
        'density': 'balanced',
        'layout': 'zine',
    },
}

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


def _normalize_hex(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?', s):
        return None
    if len(s) == 4:
        return '#' + ''.join(ch * 2 for ch in s[1:]).lower()
    return s.lower()


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    norm = _normalize_hex(hex_color) or '#0f172a'
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def _mix_hex(hex_a: str, hex_b: str, weight_a: float) -> str:
    w = max(0.0, min(1.0, weight_a))
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    r = round(ra * w + rb * (1.0 - w))
    g = round(ga * w + gb * (1.0 - w))
    b = round(ba * w + bb * (1.0 - w))
    return f'#{r:02x}{g:02x}{b:02x}'


def _relative_luminance(hex_color: str) -> float:
    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(hex_a)
    lb = _relative_luminance(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def merge_design_tokens(*sources: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """合并多层 design_tokens（后者覆盖前者）并清洗合法值。"""
    merged: Dict[str, Any] = {}
    palette: Dict[str, str] = {}
    for src in sources:
        if not isinstance(src, dict):
            continue
        pal = src.get('palette')
        if isinstance(pal, dict):
            for k in ('background', 'surface', 'text', 'accent', 'accent_secondary', 'muted'):
                nh = _normalize_hex(pal.get(k))
                if nh:
                    palette[k] = nh
        if src.get('typography') in VALID_TYPOGRAPHIES:
            merged['typography'] = src['typography']
        if 'radius' in src and not isinstance(src['radius'], bool):
            try:
                merged['radius'] = max(0, min(28, int(round(float(src['radius'])))))
            except (TypeError, ValueError):
                pass
        if src.get('surface_style') in VALID_SURFACES:
            merged['surface_style'] = src['surface_style']
        if src.get('density') in VALID_DENSITIES:
            merged['density'] = src['density']
        if src.get('layout') in VALID_LAYOUTS:
            merged['layout'] = src['layout']
    if palette:
        merged['palette'] = palette
    return merged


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
    skip_keys = {
        'theme', 'default_lang', 'brand_color', 'featured', 'style', 'monogram',
        'portrait', 'logo', 'logo_bg', 'iframe_url', 'src', 'number', 'effects',
        'lamp_default', 'design_tokens',
    }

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


def resolve_effects(data: Dict[str, Any], cli_effects: Optional[List[str]]) -> List[str]:
    """解析并校验互动特效列表（--effects 优先于 JSON 的 effects）。"""
    raw_items: List[str] = []
    if cli_effects is not None:
        for chunk in cli_effects:
            for part in re.split(r'[,，]', chunk):
                name = part.strip().lower()
                if name and name != 'none':
                    raw_items.append(name)
    else:
        json_effects = data.get('effects') or []
        if not isinstance(json_effects, list):
            print('JSON 字段 effects 必须为数组，例如 ["pull-lamp", "slot-machine"]', file=sys.stderr)
            sys.exit(2)
        for item in json_effects:
            name = str(item).strip().lower()
            if name and name != 'none':
                raw_items.append(name)

    effects: List[str] = []
    seen: Set[str] = set()
    for name in raw_items:
        if name not in VALID_EFFECTS:
            print(f'不支持的互动特效 {name}，可选：{", ".join(VALID_EFFECTS)}', file=sys.stderr)
            sys.exit(2)
        if name not in seen:
            seen.add(name)
            effects.append(name)
    return effects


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

THEME_PALETTE_DEFAULTS = {
    'editorial-warm': {
        'background': '#f5f1e9',
        'surface': '#faf7f1',
        'text': '#29202d',
        'accent': '#b7432b',
        'accent_secondary': '#d97757',
        'muted': '#716771',
    },
    'editorial-sage': {
        'background': '#fafaf9',
        'surface': '#fdfdfb',
        'text': '#242624',
        'accent': '#526546',
        'accent_secondary': '#849b74',
        'muted': '#62665e',
    },
    'studio-noir': {
        'background': '#0e0f12',
        'surface': '#17191f',
        'text': '#f3efe6',
        'accent': '#e2a857',
        'accent_secondary': '#94a3b8',
        'muted': '#a29d93',
    },
    'swiss-bento': {
        'background': '#f4f5f7',
        'surface': '#ffffff',
        'text': '#111318',
        'accent': '#1d4ed8',
        'accent_secondary': '#0ea5e9',
        'muted': '#525866',
    },
    'playful-zine': {
        'background': '#fffaf0',
        'surface': '#ffffff',
        'text': '#1c1917',
        'accent': '#ff4d4f',
        'accent_secondary': '#2563eb',
        'muted': '#57534e',
    },
}

TYPOGRAPHY_STACKS = {
    'editorial-serif': (
        "'Cormorant Garamond', Georgia, 'Times New Roman', serif",
        "Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif",
    ),
    'swiss-sans': (
        "'Space Grotesk', 'Helvetica Neue', Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, sans-serif",
        "Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif",
    ),
    'mono-tech': (
        "'JetBrains Mono', 'SF Mono', ui-monospace, Menlo, Monaco, Consolas, monospace",
        "Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif",
    ),
    'zine-display': (
        "'Space Grotesk', 'Cormorant Garamond', Inter, 'Noto Sans SC', sans-serif",
        "Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif",
    ),
}


def build_token_override_css(theme: str, design_tokens: Optional[Dict[str, Any]]) -> str:
    if not design_tokens:
        return ''
    lines: List[str] = []
    base_pal = THEME_PALETTE_DEFAULTS.get(theme, THEME_PALETTE_DEFAULTS['editorial-warm'])
    pal_in = design_tokens.get('palette') if isinstance(design_tokens.get('palette'), dict) else None
    if pal_in:
        bg = _normalize_hex(pal_in.get('background')) or base_pal['background']
        surface = _normalize_hex(pal_in.get('surface')) or base_pal['surface']
        text = _normalize_hex(pal_in.get('text')) or base_pal['text']
        accent = _normalize_hex(pal_in.get('accent')) or base_pal['accent']
        accent_sec = _normalize_hex(pal_in.get('accent_secondary')) or base_pal['accent_secondary']
        muted = _normalize_hex(pal_in.get('muted')) or base_pal['muted']

        is_dark = _relative_luminance(bg) < 0.35
        scheme = 'dark' if is_dark else 'light'
        bg_card = (
            _mix_hex(surface, bg, 0.55)
            if surface != bg
            else (_mix_hex(bg, '#ffffff', 0.92) if is_dark else _mix_hex(bg, '#000000', 0.96))
        )
        accent_hover = _mix_hex(accent, '#ffffff', 0.82) if is_dark else _mix_hex(accent, '#000000', 0.80)
        accent_soft = _mix_hex(accent, bg, 0.22 if is_dark else 0.14)
        btn_text = '#ffffff' if _contrast_ratio(accent, '#ffffff') >= _contrast_ratio(accent, '#0e0f12') else '#0e0f12'
        line = _mix_hex(text, bg, 0.15 if is_dark else 0.12)
        line_strong = _mix_hex(text, bg, 0.30 if is_dark else 0.24)
        if is_dark:
            dark_surface = _mix_hex(surface, accent, 0.90)
            dark_text = text
            dark_muted = muted
            dark_accent = accent
            ribbon_bg = _mix_hex(bg, surface, 0.45)
            ribbon_text = accent
            footer_bg = _mix_hex(bg, '#000000', 0.65)
            footer_text = muted
        else:
            dark_surface = text
            dark_text = bg
            dark_muted = _mix_hex(bg, text, 0.72)
            dark_accent = _mix_hex(accent, '#ffffff', 0.55)
            ribbon_bg = dark_surface
            ribbon_text = dark_text
            footer_bg = dark_surface
            footer_text = dark_muted

        lines.extend([
            f'  color-scheme: {scheme};',
            f'  --bg: {bg};',
            f'  --bg-elevated: {surface};',
            f'  --bg-card: {bg_card};',
            f'  --accent-soft: {accent_soft};',
            f'  --bg-accent-soft: {accent_soft};',
            f'  --text: {text};',
            f'  --text-muted: {muted};',
            f'  --accent: {accent};',
            f'  --accent-hover: {accent_hover};',
            f'  --accent-secondary: {accent_sec};',
            f'  --btn-primary-text: {btn_text};',
            f'  --line: {line};',
            f'  --line-strong: {line_strong};',
            f'  --dark-surface: {dark_surface};',
            f'  --dark-text: {dark_text};',
            f'  --dark-muted: {dark_muted};',
            f'  --dark-accent: {dark_accent};',
            f'  --ribbon-bg: {ribbon_bg};',
            f'  --ribbon-text: {ribbon_text};',
            f'  --footer-bg: {footer_bg};',
            f'  --footer-text: {footer_text};',
            f'  --zine-ink: {text};',
        ])

    typo = design_tokens.get('typography')
    if typo in TYPOGRAPHY_STACKS:
        disp, sans = TYPOGRAPHY_STACKS[typo]
        lines.append(f'  --font-display: {disp};')
        lines.append(f'  --font-sans: {sans};')

    if 'radius' in design_tokens and not isinstance(design_tokens['radius'], bool):
        try:
            r = max(0, min(28, int(round(float(design_tokens['radius'])))))
            btn_r = max(0, min(20, round(r * 0.65)))
            frame_r = max(2, r)
            inner_r = max(1, frame_r - 4)
            lines.extend([
                f'  --radius-card: {r}px;',
                f'  --radius-btn: {btn_r}px;',
                f'  --frame-radius: {frame_r}px;',
                f'  --frame-inner-radius: {inner_r}px;',
            ])
        except (TypeError, ValueError):
            pass

    density = design_tokens.get('density')
    if density == 'compact':
        lines.extend([
            '  --section-py: 48px;',
            '  --hero-pt: 104px;',
            '  --hero-pb: 54px;',
            '  --card-pad: 20px;',
        ])
    elif density == 'airy':
        lines.extend([
            '  --section-py: 104px;',
            '  --hero-pt: 156px;',
            '  --hero-pb: 108px;',
            '  --card-pad: 34px;',
        ])
    elif density == 'balanced':
        lines.extend([
            '  --section-py: 76px;',
            '  --hero-pt: 132px;',
            '  --hero-pb: 84px;',
            '  --card-pad: 28px;',
        ])

    if not lines:
        return ''
    return ':root {\n' + '\n'.join(lines) + '\n}\n'


def build_css(theme: str, design_tokens: Optional[Dict[str, Any]] = None) -> str:
    if theme == 'editorial-sage':
        vars_block = """
:root {
  color-scheme: light;
  --bg: #fafaf9;
  --bg-elevated: #fdfdfb;
  --bg-card: #f1f2ed;
  --accent-soft: #e8eddf;
  --bg-accent-soft: #e8eddf;
  --text: #242624;
  --text-muted: #62665e;
  --accent: #526546;
  --accent-hover: #3d4e36;
  --btn-primary-text: #ffffff;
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
  --radius-card: 12px;
  --radius-btn: 8px;
  --frame-radius: 36px;
  --frame-inner-radius: 26px;
  --zine-ink: #242624;
  --font-display: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""
    elif theme == 'studio-noir':
        vars_block = """
:root {
  color-scheme: dark;
  --bg: #0e0f12;
  --bg-elevated: #17191f;
  --bg-card: #1d2028;
  --accent-soft: #2a241b;
  --bg-accent-soft: #2a241b;
  --text: #f3efe6;
  --text-muted: #a29d93;
  --accent: #e2a857;
  --accent-hover: #f0bc74;
  --btn-primary-text: #0e0f12;
  --line: #2a2d36;
  --line-strong: #414552;
  --dark-surface: #1b1e26;
  --dark-text: #f3efe6;
  --dark-muted: #b8b2a6;
  --dark-accent: #e2a857;
  --ribbon-bg: #15171c;
  --ribbon-text: #e2a857;
  --footer-bg: #07080a;
  --footer-text: #9c968b;
  --radius-card: 2px;
  --radius-btn: 2px;
  --frame-radius: 2px;
  --frame-inner-radius: 1px;
  --zine-ink: #f3efe6;
  --font-display: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""
    elif theme == 'swiss-bento':
        vars_block = """
:root {
  color-scheme: light;
  --bg: #f4f5f7;
  --bg-elevated: #ffffff;
  --bg-card: #e9ecf1;
  --accent-soft: #dbeafe;
  --bg-accent-soft: #dbeafe;
  --text: #111318;
  --text-muted: #525866;
  --accent: #1d4ed8;
  --accent-hover: #1e40af;
  --btn-primary-text: #ffffff;
  --line: #dde1e8;
  --line-strong: #c2c8d4;
  --dark-surface: #111318;
  --dark-text: #ffffff;
  --dark-muted: #b7becb;
  --dark-accent: #93c5fd;
  --ribbon-bg: #111318;
  --ribbon-text: #f4f5f7;
  --footer-bg: #111318;
  --footer-text: #cbd2df;
  --radius-card: 16px;
  --radius-btn: 10px;
  --frame-radius: 16px;
  --frame-inner-radius: 10px;
  --zine-ink: #111318;
  --font-display: 'Space Grotesk', 'Helvetica Neue', Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, sans-serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""
    elif theme == 'playful-zine':
        vars_block = """
:root {
  color-scheme: light;
  --bg: #fffaf0;
  --bg-elevated: #ffffff;
  --bg-card: #fef3c7;
  --accent-soft: #facc15;
  --bg-accent-soft: #facc15;
  --text: #1c1917;
  --text-muted: #57534e;
  --accent: #ff4d4f;
  --accent-hover: #e11d48;
  --accent-secondary: #2563eb;
  --btn-primary-text: #ffffff;
  --line: #1c1917;
  --line-strong: #1c1917;
  --dark-surface: #1c1917;
  --dark-text: #fffaf0;
  --dark-muted: #d6d3d1;
  --dark-accent: #facc15;
  --ribbon-bg: #2563eb;
  --ribbon-text: #ffffff;
  --footer-bg: #1c1917;
  --footer-text: #fef3c7;
  --radius-card: 10px;
  --radius-btn: 8px;
  --frame-radius: 12px;
  --frame-inner-radius: 6px;
  --zine-ink: #1c1917;
  --font-display: 'Space Grotesk', 'Cormorant Garamond', Inter, 'Noto Sans SC', sans-serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}"""
    else:
        vars_block = """
:root {
  color-scheme: light;
  --bg: #f5f1e9;
  --bg-elevated: #faf7f1;
  --bg-card: #eee8dd;
  --accent-soft: #e5e4d4;
  --bg-accent-soft: #e5e4d4;
  --text: #29202d;
  --text-muted: #716771;
  --accent: #b7432b;
  --accent-hover: #8e3023;
  --btn-primary-text: #ffffff;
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
  --frame-radius: 140px 140px 8px 8px;
  --frame-inner-radius: 130px 130px 4px 4px;
  --zine-ink: #29202d;
  --font-display: 'Cormorant Garamond', Georgia, 'Times New Roman', serif;
  --font-sans: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
  --section-py: 76px;
  --hero-pt: 132px;
  --hero-pb: 84px;
  --card-pad: 28px;
}"""

    token_override = build_token_override_css(theme, design_tokens)
    return vars_block.strip() + "\n" + token_override + """

/* Pull-Lamp Night / Daylight Modes */
html[data-base-scheme="light"][data-lamp="dark"] {
  color-scheme: dark;
  --bg: #131215;
  --bg-elevated: #1b1a1f;
  --bg-card: #24222a;
  --accent-soft: #31291e;
  --bg-accent-soft: #31291e;
  --text: #f3eee5;
  --text-muted: #aea69b;
  --accent: #e5a358;
  --accent-hover: #f3b874;
  --btn-primary-text: #131215;
  --line: #2d2b35;
  --line-strong: #474352;
  --dark-surface: #25222c;
  --dark-text: #f5efe6;
  --dark-muted: #c7bdb2;
  --dark-accent: #f3b874;
  --ribbon-bg: #1c1a21;
  --ribbon-text: #f3b874;
  --footer-bg: #0b0a0d;
  --footer-text: #a59d93;
  --zine-ink: #f3b874;
}
html[data-base-scheme="dark"][data-lamp="light"] {
  color-scheme: light;
  --bg: #f6f3ec;
  --bg-elevated: #ffffff;
  --bg-card: #ebe6dc;
  --accent-soft: #f2e2c4;
  --bg-accent-soft: #f2e2c4;
  --text: #141519;
  --text-muted: #5b5954;
  --accent: #b8761c;
  --accent-hover: #8f5910;
  --btn-primary-text: #ffffff;
  --line: #dcd6ca;
  --line-strong: #bdb5a5;
  --dark-surface: #15171c;
  --dark-text: #f6f3ec;
  --dark-muted: #c4beb2;
  --dark-accent: #e2a857;
  --ribbon-bg: #15171c;
  --ribbon-text: #e2a857;
  --footer-bg: #15171c;
  --footer-text: #d6d0c4;
  --zine-ink: #141519;
}

*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  position: relative;
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  line-height: 1.75;
  -webkit-font-smoothing: antialiased;
  transition: background-color 0.35s ease, color 0.35s ease;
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

/* Header & Navigation (Frosted Glass Backdrop via ::before so fixed #main-nav on mobile is never trapped) */
.site-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 1000;
}
.site-header::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid color-mix(in srgb, var(--line) 70%, transparent);
}
.header-inner {
  max-width: 1320px;
  margin: 0 auto;
  padding: 14px 5%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.wordmark {
  text-decoration: none;
  font-family: var(--font-display);
  font-style: italic;
  font-weight: 600;
  font-size: 28px;
  line-height: 1;
  letter-spacing: -0.04em;
  color: var(--text);
  white-space: nowrap;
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
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 8px 18px;
  background: color-mix(in srgb, var(--bg-elevated) 86%, transparent);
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
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: var(--bg-elevated);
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

body.single-lang .lang-switch { display: none !important; }

/* Hero */
.hero-section {
  padding: var(--hero-pt, 132px) 5% var(--hero-pb, 84px);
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
  font-size: clamp(46px, 6.2vw, 86px);
  font-weight: 500;
  line-height: 0.98;
  letter-spacing: -0.04em;
}
html[lang="zh-CN"] .hero-editorial-title {
  font-family: var(--font-sans);
  font-size: clamp(34px, 4.4vw, 56px);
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
  margin: 0 0 24px;
  font-size: 15px;
  line-height: 1.85;
  color: var(--text-muted);
}
.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 32px;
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
  transition: background 0.2s ease, border-color 0.2s ease, color 0.2s ease, transform 0.2s ease;
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--btn-primary-text);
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
  border-radius: var(--frame-radius);
  overflow: hidden;
  padding: 12px;
}
.image-frame img {
  display: block;
  width: 100%;
  aspect-ratio: 3/4;
  object-fit: cover;
  border-radius: var(--frame-inner-radius);
}
.monogram-plate {
  aspect-ratio: 4/5;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 36px 32px;
  background: linear-gradient(155deg, var(--bg-elevated) 0%, var(--bg-card) 100%);
  border: 1px solid var(--line);
  border-radius: var(--frame-radius);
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
  padding: var(--section-py, 76px) 5%;
  scroll-margin-top: 76px;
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
.edu-header-row {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 10px;
}
.edu-header-main {
  flex: 1;
  min-width: 0;
}
.edu-brand {
  flex: 0 0 44px;
  width: 44px;
  height: 44px;
  border-radius: 8px;
  padding: 5px;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
}
.edu-brand img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}
.edu-top {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
  align-items: baseline;
  margin-bottom: 8px;
}
.edu-header-row .edu-top { margin-bottom: 4px; }
.edu-school { font-size: 18px; font-weight: 600; }
.edu-period { font-size: 12px; color: var(--text-muted); }
.edu-degree { font-size: 14px; color: var(--accent); font-weight: 500; margin-bottom: 10px; }
.edu-header-row .edu-degree { margin-bottom: 0; }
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
  padding: var(--card-pad, 28px);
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
.exp-brand.exp-brand-logo {
  border-radius: 10px;
  padding: 7px;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid var(--line);
}
.exp-brand-logo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}
.exp-card.exp-featured {
  background: var(--dark-surface);
  border-color: var(--dark-surface);
  color: var(--dark-text);
}
.exp-card.exp-featured .exp-brand {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--btn-primary-text);
}
.exp-card.exp-featured .exp-brand.exp-brand-logo {
  background: #ffffff;
  border-color: color-mix(in srgb, var(--dark-text) 22%, transparent);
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
  padding: var(--card-pad, 28px);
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
.lightbox-caption {
  margin-top: 12px;
  display: inline-flex;
  align-items: baseline;
  justify-content: center;
  gap: 10px;
  font-size: 13px;
  color: #eee;
}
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

/* ---------------------------------------------------------------- Theme, Layout, Surface & Typography Overrides */

/* Studio Noir accents */
body.theme-studio-noir .wordmark { font-style: normal; letter-spacing: 0.04em; text-transform: uppercase; font-size: 24px; }
body.theme-studio-noir .monogram-plate { border-color: var(--line-strong); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 22%, transparent); }
body.theme-studio-noir .exp-card.exp-featured {
  border-color: var(--accent);
  background: linear-gradient(155deg, color-mix(in srgb, var(--bg-card) 92%, var(--accent)) 0%, var(--dark-surface) 100%);
  box-shadow: 0 22px 44px -26px color-mix(in srgb, var(--accent) 32%, transparent);
}
body.theme-studio-noir .exp-brand,
body.theme-studio-noir .edu-brand { border-radius: 2px; }
body.theme-studio-noir .project-card { border-top: 1px solid var(--accent); }

/* Typography Variants */
body.typo-swiss-sans .wordmark,
body.typo-mono-tech .wordmark { font-style: normal; font-weight: 700; letter-spacing: -0.03em; }
body.typo-swiss-sans .hero-editorial-title,
body.typo-swiss-sans h2.section-title,
body.typo-swiss-sans .skills-display,
body.typo-swiss-sans .about-note-card .note-quote,
body.typo-swiss-sans .monogram-glyph,
body.typo-mono-tech .hero-editorial-title,
body.typo-mono-tech h2.section-title,
body.typo-mono-tech .skills-display,
body.typo-mono-tech .about-note-card .note-quote,
body.typo-mono-tech .monogram-glyph {
  font-family: var(--font-display);
  font-style: normal;
  font-weight: 700;
  letter-spacing: -0.035em;
}
body.typo-swiss-sans .hero-editorial-title em,
body.typo-swiss-sans h2.section-title em,
body.typo-swiss-sans .skills-display em,
body.typo-swiss-sans .about-note-card .note-quote em,
body.typo-swiss-sans .ribbon-sep,
body.typo-mono-tech .hero-editorial-title em,
body.typo-mono-tech h2.section-title em,
body.typo-mono-tech .skills-display em,
body.typo-mono-tech .about-note-card .note-quote em,
body.typo-mono-tech .ribbon-sep { font-style: normal; }
body.typo-mono-tech .eyebrow,
body.typo-mono-tech .hero-eyebrow,
body.typo-mono-tech .stat-num,
body.typo-mono-tech .impact-strip strong { font-family: var(--font-display); letter-spacing: -0.02em; }
body.typo-zine-display .hero-editorial-title,
body.typo-zine-display h2.section-title,
body.typo-zine-display .skills-display { font-weight: 700; }

/* Layout Skeletons */
body.layout-bento .hero-container { gap: 24px; align-items: stretch; }
body.layout-bento .hero-text-side {
  padding: 36px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
}
body.layout-bento .hero-visual {
  padding: 20px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  display: flex;
  flex-direction: column;
  justify-content: center;
}
body.layout-bento .about-note-card { box-shadow: none; background: var(--bg-elevated); }
body.layout-bento .skills-grid {
  border-top: 0;
  gap: 18px;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
}
body.layout-bento .skill-category,
body.layout-bento .skill-category:not(:first-child) {
  padding: 24px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
}
body.layout-bento .projects-grid { gap: 18px; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
body.layout-bento .exp-brand { border-radius: 12px; }

body.layout-minimal .page-section { max-width: 920px; }
body.layout-minimal .hero-container { grid-template-columns: 1fr; max-width: 880px; gap: 32px; }
body.layout-minimal .hero-visual { max-width: 340px; padding: 0; }
body.layout-minimal .about-grid { grid-template-columns: 1fr; gap: 28px; }
body.layout-minimal .contact-spread { grid-template-columns: 1fr; gap: 28px; }

body.layout-zine {
  background-image: radial-gradient(color-mix(in srgb, var(--zine-ink) 14%, transparent) 1.1px, transparent 1.1px);
  background-size: 18px 18px;
}
body.layout-zine .status-badge { transform: rotate(-1.4deg); font-weight: 600; }
body.layout-zine .image-frame,
body.layout-zine .monogram-plate { transform: rotate(1.2deg); }
body.layout-zine .about-note-card { transform: rotate(-1deg); }

/* Surface Styles */
body.surface-minimal .edu-card,
body.surface-minimal .exp-card,
body.surface-minimal .project-card,
body.surface-minimal .ai-project,
body.surface-minimal .about-note-card {
  box-shadow: none;
  border-color: color-mix(in srgb, var(--line) 75%, transparent);
}
body.surface-elevated .edu-card,
body.surface-elevated .exp-card,
body.surface-elevated .project-card,
body.surface-elevated .ai-project,
body.surface-elevated .about-note-card,
body.surface-elevated .hero-text-side,
body.surface-elevated .hero-visual {
  box-shadow: 0 14px 32px -18px rgba(15, 23, 42, 0.22);
}
body.surface-bordered .edu-card,
body.surface-bordered .exp-card,
body.surface-bordered .project-card,
body.surface-bordered .ai-project {
  border-color: var(--line-strong);
  box-shadow: none;
}
body.surface-brutalist #main-nav,
body.surface-brutalist .lang-switch {
  border: 2px solid var(--zine-ink);
  box-shadow: 3px 3px 0 var(--zine-ink);
}
body.surface-brutalist .status-badge {
  border: 2px solid var(--zine-ink);
  box-shadow: 3px 3px 0 var(--zine-ink);
  font-weight: 600;
}
body.surface-brutalist .btn {
  border: 2px solid var(--zine-ink);
  box-shadow: 3px 3px 0 var(--zine-ink);
  font-weight: 600;
}
body.surface-brutalist .btn:hover { transform: translate(-1px, -1px); box-shadow: 4px 4px 0 var(--zine-ink); }
body.surface-brutalist .btn:active { transform: translate(2px, 2px); box-shadow: 1px 1px 0 var(--zine-ink); }
body.surface-brutalist .image-frame,
body.surface-brutalist .monogram-plate {
  border: 2px solid var(--zine-ink);
  box-shadow: 6px 6px 0 var(--zine-ink);
}
body.surface-brutalist .about-note-card {
  border: 2px solid var(--zine-ink);
  box-shadow: 5px 5px 0 var(--zine-ink);
}
body.surface-brutalist .edu-card,
body.surface-brutalist .exp-card,
body.surface-brutalist .project-card,
body.surface-brutalist .ai-project {
  border: 2px solid var(--zine-ink);
  box-shadow: 5px 5px 0 var(--zine-ink);
}
body.surface-brutalist .exp-card.exp-featured {
  border-color: var(--zine-ink);
  box-shadow: 6px 6px 0 var(--accent);
}
body.surface-brutalist .exp-brand-logo,
body.surface-brutalist .edu-brand {
  border: 1.5px solid var(--zine-ink);
}
body.surface-brutalist .tag-pill,
body.surface-brutalist .exp-pill,
body.surface-brutalist .ai-question-chip {
  border: 1.5px solid var(--zine-ink);
  background: var(--bg-elevated);
  color: var(--text);
  font-weight: 500;
}
body.surface-brutalist .exp-card.exp-featured .tag-pill,
body.surface-brutalist .exp-card.exp-featured .exp-pill {
  background: var(--dark-surface);
  color: var(--dark-accent);
  border-color: var(--dark-accent);
}
body.surface-brutalist .availability-pill {
  border: 2px solid var(--zine-ink);
  box-shadow: 3px 3px 0 var(--zine-ink);
  font-weight: 600;
}

/* ---------------------------------------------------------------- Interactive Effects */

/* Effect 1: Slot Machine Reel */
.slot-widget {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 24px;
  padding: 6px 8px 6px 14px;
  background: var(--bg-elevated);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-btn);
  max-width: 100%;
}
body.surface-brutalist .slot-widget {
  border: 2px solid var(--zine-ink);
  box-shadow: 4px 4px 0 var(--zine-ink);
}
.slot-reel {
  min-width: 180px;
  max-width: 340px;
  overflow: hidden;
  padding: 2px 4px;
}
.slot-item {
  display: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  line-height: 1.4;
}
.slot-item.is-active {
  display: block;
  animation: slotTick 0.22s ease;
}
.slot-item.is-landed { color: var(--accent); }
@keyframes slotTick {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}
.slot-spin-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-btn);
  background: var(--bg-accent-soft);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.15s ease, background 0.2s ease;
}
.slot-spin-btn:hover { background: var(--accent); border-color: var(--accent); color: var(--btn-primary-text); }
.slot-spin-btn:active { transform: scale(0.96); }

/* Effect 2: Pull Lamp */
.pull-lamp {
  position: fixed;
  top: 56px;
  right: 5%;
  z-index: 960;
}
.pull-lamp-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 0 6px 6px;
  background: transparent;
  border: 0;
  color: var(--text);
  cursor: pointer;
  transition: transform 0.28s cubic-bezier(0.34, 1.56, 0.64, 1);
}
.pull-lamp-btn:hover { transform: translateY(4px); }
.pull-lamp-btn.is-pulling { transform: translateY(14px); }
.lamp-cord {
  width: 2px;
  height: 28px;
  background: var(--line-strong);
}
.lamp-shade {
  display: inline-flex;
  color: var(--text);
  filter: drop-shadow(0 4px 10px rgba(0, 0, 0, 0.18));
}
.lamp-bulb { fill: var(--accent); transition: fill 0.3s ease; }
html[data-lamp="dark"] .lamp-bulb { fill: #ffd670; }
.lamp-label {
  margin-top: 2px;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--bg-elevated);
  border: 1px solid var(--line);
  font-family: var(--font-sans);
  font-size: 10px;
  color: var(--text-muted);
}
.lamp-glow {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 1;
  opacity: 0;
  background: radial-gradient(circle at 88% 8%, rgba(255, 210, 122, 0.22) 0%, rgba(255, 190, 95, 0.07) 26%, transparent 56%);
  transition: opacity 0.45s ease;
}
html[data-lamp="dark"] .lamp-glow { opacity: 1; }

/* Effect 3: Custom Cursor */
.custom-cursor {
  position: fixed;
  top: 0;
  left: 0;
  width: 28px;
  height: 28px;
  border: 1.5px solid var(--accent);
  border-radius: 50%;
  pointer-events: none;
  z-index: 3000;
  opacity: 0;
  transform: translate3d(-100px, -100px, 0) translate(-50%, -50%);
  transition: width 0.2s ease, height 0.2s ease, background-color 0.2s ease, border-color 0.2s ease, opacity 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}
.custom-cursor .cursor-pill {
  opacity: 0;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--btn-primary-text);
  transition: opacity 0.15s ease;
}
.custom-cursor.is-visible { opacity: 1; }
.custom-cursor.is-hover {
  width: 44px;
  height: 44px;
  background: color-mix(in srgb, var(--accent) 14%, transparent);
}
.custom-cursor.is-view {
  width: 60px;
  height: 60px;
  background: var(--accent);
  border-color: var(--accent);
}
.custom-cursor.is-view .cursor-pill { opacity: 1; }
@media (hover: none), (pointer: coarse) {
  .custom-cursor { display: none !important; }
}

/* Effect 4: Interactive Stamp */
.stamp-dock {
  position: fixed;
  right: 22px;
  bottom: 22px;
  z-index: 1100;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.stamp-btn,
.stamp-clear-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 14px;
  background: var(--bg-elevated);
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 8px 20px -10px rgba(0, 0, 0, 0.25);
  transition: transform 0.15s ease, background 0.2s ease, border-color 0.2s ease;
}
.stamp-btn[aria-pressed="true"] {
  background: #b7432b;
  border-color: #b7432b;
  color: #ffffff;
}
.stamp-clear-btn:hover { background: var(--bg-card); }
[data-stamp-clear][hidden] { display: none !important; }
body.is-stamp-mode { cursor: crosshair; }
.ink-stamp {
  position: absolute;
  z-index: 950;
  pointer-events: none;
  padding: 6px 12px;
  border: 2.5px solid #b7432b;
  outline: 1px solid rgba(183, 67, 43, 0.45);
  outline-offset: 2px;
  border-radius: 4px;
  color: #b7432b;
  background: rgba(183, 67, 43, 0.06);
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  white-space: nowrap;
  user-select: none;
  transform: translate(-50%, -50%) rotate(var(--stamp-rot, -6deg));
  animation: stampPop 0.26s cubic-bezier(0.22, 1, 0.36, 1);
}
@keyframes stampPop {
  from { opacity: 0; transform: translate(-50%, -50%) rotate(var(--stamp-rot, -6deg)) scale(1.45); }
  to { opacity: 0.92; transform: translate(-50%, -50%) rotate(var(--stamp-rot, -6deg)) scale(1); }
}

/* Effect 5: Polaroid / Film-Print Gallery */
.curated-gallery.polaroid-gallery,
body.effect-polaroid-gallery .curated-gallery {
  gap: 28px 24px;
  padding: 12px 4px;
}
.curated-gallery.polaroid-gallery .gallery-item,
body.effect-polaroid-gallery .curated-gallery .gallery-item {
  background: #ffffff;
  color: #24211f;
  padding: 12px 12px 32px;
  border: 1px solid rgba(28, 25, 23, 0.14);
  border-radius: 3px;
  box-shadow: 0 12px 26px -12px rgba(0, 0, 0, 0.32);
  transition: transform 0.28s ease, box-shadow 0.28s ease;
}
.curated-gallery.polaroid-gallery .gallery-item:nth-child(odd),
body.effect-polaroid-gallery .curated-gallery .gallery-item:nth-child(odd) {
  transform: rotate(-2deg);
}
.curated-gallery.polaroid-gallery .gallery-item:nth-child(even),
body.effect-polaroid-gallery .curated-gallery .gallery-item:nth-child(even) {
  transform: rotate(1.8deg);
}
.curated-gallery.polaroid-gallery .gallery-item:hover,
body.effect-polaroid-gallery .curated-gallery .gallery-item:hover {
  transform: translateY(-6px) rotate(0deg) scale(1.02);
  box-shadow: 0 20px 36px -14px rgba(0, 0, 0, 0.4);
  z-index: 2;
}
.curated-gallery.polaroid-gallery .gallery-item img,
body.effect-polaroid-gallery .curated-gallery .gallery-item img {
  border-radius: 1px;
  border-color: rgba(28, 25, 23, 0.12);
}
.curated-gallery.polaroid-gallery .gallery-item:hover img,
body.effect-polaroid-gallery .curated-gallery .gallery-item:hover img { transform: none; }
.curated-gallery.polaroid-gallery .gallery-item figcaption,
body.effect-polaroid-gallery .curated-gallery .gallery-item figcaption {
  margin-top: 12px;
  color: #3a3532;
  font-family: var(--font-display);
  font-style: italic;
  font-size: 13.5px;
}

/* Effect 5: Polaroid / Film-Print Gallery (above in CSS) */
/* Effect 6: Scroll Progress Bar */
.scroll-progress-bar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  z-index: 1050;
  pointer-events: none;
  background: color-mix(in srgb, var(--line) 45%, transparent);
}
.scroll-progress-fill {
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: left center;
  transform: scaleX(0);
  background: linear-gradient(90deg, var(--accent) 0%, var(--accent-secondary, var(--accent)) 100%);
  transition: transform 0.08s linear;
}
.scroll-progress-pill {
  position: fixed;
  left: 20px;
  bottom: 20px;
  z-index: 1050;
  padding: 4px 10px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--bg-elevated) 92%, transparent);
  border: 1px solid var(--line-strong);
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
  box-shadow: 0 6px 16px -8px rgba(0, 0, 0, 0.22);
}

/* Effect 7: 3D Magnetic Card Tilt */
@media (hover: hover) and (pointer: fine) {
  body.effect-card-tilt .exp-card,
  body.effect-card-tilt .project-card,
  body.effect-card-tilt .image-frame,
  body.effect-card-tilt .monogram-plate {
    transform-style: preserve-3d;
    will-change: transform;
    transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.25s ease, box-shadow 0.25s ease;
  }
  body.effect-card-tilt .exp-card.is-tilting,
  body.effect-card-tilt .project-card.is-tilting,
  body.effect-card-tilt .image-frame.is-tilting,
  body.effect-card-tilt .monogram-plate.is-tilting {
    box-shadow: 0 20px 40px -20px color-mix(in srgb, var(--accent) 34%, rgba(0, 0, 0, 0.45));
  }
}

/* Effect 8: Magnetic Buttons */
@media (hover: hover) and (pointer: fine) {
  body.effect-magnetic-buttons .btn,
  body.effect-magnetic-buttons .lang-switch {
    will-change: transform;
    transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1), background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
  }
}

/* Effect 9: Typewriter Dynamic Tagline */
.typewriter-line {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 18px;
  padding: 6px 12px;
  border-radius: var(--radius-btn);
  background: var(--bg-card);
  border: 1px solid var(--line);
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  max-width: 100%;
}
.typewriter-prefix { color: var(--accent); font-weight: 700; }
.typewriter-caret {
  width: 2px;
  height: 1.05em;
  background: var(--accent);
  display: inline-block;
  animation: blinkCaret 0.9s steps(2, start) infinite;
}
@keyframes blinkCaret {
  0%, 49% { opacity: 1; }
  50%, 100% { opacity: 0; }
}

/* Effect 10: Confetti Contact Copy */
.contact-row {
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid var(--line);
}
.contact-row .contact-link {
  flex: 1;
  min-width: 0;
  border-bottom: 0;
}
.contact-copy-btn {
  flex-shrink: 0;
  cursor: pointer;
  padding: 5px 11px;
  border-radius: var(--radius-btn);
  border: 1px solid var(--line-strong);
  background: var(--bg-elevated);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 11.5px;
  font-weight: 600;
  transition: background 0.18s ease, border-color 0.18s ease, color 0.18s ease;
}
.contact-copy-btn:hover {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--btn-primary-text);
}
.copy-toast {
  position: fixed;
  left: 50%;
  bottom: 28px;
  z-index: 3100;
  transform: translate(-50%, 16px);
  opacity: 0;
  pointer-events: none;
  padding: 9px 16px;
  border-radius: 999px;
  background: var(--dark-surface);
  color: var(--dark-text);
  border: 1px solid var(--line-strong);
  font-size: 12.5px;
  font-weight: 600;
  box-shadow: 0 12px 28px -10px rgba(0, 0, 0, 0.35);
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.copy-toast.is-visible {
  opacity: 1;
  transform: translate(-50%, 0);
}
.confetti-particle {
  position: fixed;
  top: 0;
  left: 0;
  width: 7px;
  height: 7px;
  border-radius: 2px;
  pointer-events: none;
  z-index: 3200;
  will-change: transform, opacity;
}

/* Mobile Responsive */
@media (max-width: 768px) {
  .scroll-progress-pill { left: 4%; bottom: 74px; }
  .copy-toast { bottom: 78px; }
  .header-inner { padding: 12px 5%; }
  #main-nav {
    position: fixed;
    left: 4%;
    right: 4%;
    bottom: 14px;
    z-index: 1001;
    justify-content: space-around;
    gap: 4px;
    padding: 12px 10px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--bg-elevated) 95%, transparent);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.16);
  }
  #main-nav a { font-size: 11px; }
  .pull-lamp { top: 52px; right: 4%; }
  .lamp-cord { height: 18px; }
  .stamp-dock { right: 4%; bottom: 74px; }
  .hero-section { padding: 98px 5% 54px; }
  .hero-container, .about-grid, .skills-editorial, .contact-spread {
    grid-template-columns: 1fr;
    gap: 28px;
  }
  body.layout-bento .hero-text-side { padding: 24px 20px; }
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
  body.layout-bento .skill-category,
  body.layout-bento .skill-category:not(:first-child) {
    padding: 20px;
    border: 1px solid var(--line);
  }
  .skill-category:last-child { border-bottom: 0; }
  footer { padding-bottom: 84px; }
}

@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto !important; }
  *, *::before, *::after { animation: none !important; transition: none !important; }
  .exp-card:hover,
  body.effect-card-tilt .exp-card,
  body.effect-card-tilt .project-card,
  body.effect-card-tilt .image-frame,
  body.effect-card-tilt .monogram-plate,
  body.effect-magnetic-buttons .btn,
  body.effect-magnetic-buttons .lang-switch,
  .curated-gallery.polaroid-gallery .gallery-item:hover,
  body.effect-polaroid-gallery .curated-gallery .gallery-item:hover { transform: none !important; }
  .custom-cursor, .typewriter-caret { display: none !important; }
}

@media print {
  .site-header, #main-nav, .lang-switch, .hero-actions, .hero-visual, .discipline-ribbon,
  .ai-project, .curated-gallery, .lightbox, .btn,
  .slot-widget, .pull-lamp, .lamp-glow, .custom-cursor, .stamp-dock, .ink-stamp,
  .scroll-progress-bar, .scroll-progress-pill, .typewriter-line, .contact-copy-btn, .copy-toast, .confetti-particle { display: none !important; }
  body,
  html[data-lamp="dark"] body,
  html[data-base-scheme="dark"] body,
  body.layout-zine,
  body.theme-playful-zine,
  body.theme-studio-noir {
    background: #fff !important;
    background-image: none !important;
    color: #000 !important;
    font-size: 10pt;
    line-height: 1.5;
  }
  .hero-section { padding: 12px 0 18px; border-bottom: 1px solid #ccc; }
  .hero-container { grid-template-columns: 1fr; }
  .page-section { padding: 14px 0; max-width: none; }
  .skills-band { background: #fff !important; border: 0; }
  .exp-grid { padding-left: 0; gap: 12px; }
  .exp-grid::before, .exp-card::before { display: none; }
  .exp-card, .exp-card.exp-featured, .edu-card, .project-card,
  .about-note-card, .status-badge, .tag-pill, .exp-pill,
  body.layout-bento .hero-text-side,
  body.layout-bento .skill-category {
    background: #fff !important;
    color: #000 !important;
    border: 1px solid #ccc !important;
    box-shadow: none !important;
    transform: none !important;
    padding: 12px 14px;
    break-inside: avoid;
  }
  .exp-card.exp-featured .exp-brand:not(.exp-brand-logo) { background: #eee !important; color: #000 !important; }
  .exp-brand.exp-brand-logo,
  .edu-brand {
    background: #fff !important;
    border: 1px solid #ccc !important;
    box-shadow: none !important;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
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
  const langMode = root.dataset.langMode || 'bilingual';
  const defaultLang = root.dataset.defaultLang === 'en' ? 'en' : 'zh-CN';

  function applyLang(lang) {
    let normalized = lang === 'en' ? 'en' : 'zh-CN';
    if (langMode === 'zh-only') normalized = 'zh-CN';
    if (langMode === 'en-only') normalized = 'en';
    root.lang = normalized;
    const title = normalized === 'en' ? root.dataset.titleEn : root.dataset.titleZh;
    if (title) document.title = title;
    if (langBtn) langBtn.setAttribute('aria-pressed', normalized === 'en' ? 'true' : 'false');
    if (langMode === 'bilingual') {
      try { localStorage.setItem('portfolio_lang', normalized); } catch (_) {}
    }
  }

  let savedLang = null;
  if (langMode === 'bilingual') {
    try { savedLang = localStorage.getItem('portfolio_lang'); } catch (_) {}
  }
  applyLang(savedLang === 'en' || savedLang === 'zh-CN' ? savedLang : defaultLang);

  langBtn?.addEventListener('click', () => {
    if (langMode !== 'bilingual') return;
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

  // Accessible Lightbox for optional gallery (preserves active language cleanly)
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
        const fig = item.querySelector('figcaption');
        if (fig) {
          lbCap.replaceChildren(...[...fig.children].map(node => node.cloneNode(true)));
        } else {
          lbCap.textContent = '';
        }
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

  // Effect 1: Slot Machine Reel
  const slotWidget = document.querySelector('[data-slot-widget]');
  if (slotWidget) {
    const items = [...slotWidget.querySelectorAll('.slot-item')];
    const spinBtn = slotWidget.querySelector('[data-slot-spin]');
    const reel = slotWidget.querySelector('.slot-reel');
    let currentIdx = Math.max(0, items.findIndex(el => el.classList.contains('is-active')));
    let spinning = false;
    let spinTimer = 0;

    const showIdx = (idx, landed) => {
      items.forEach((el, i) => {
        el.classList.toggle('is-active', i === idx);
        el.classList.toggle('is-landed', landed && i === idx);
      });
      currentIdx = idx;
    };

    spinBtn?.addEventListener('click', () => {
      if (spinning || items.length < 2) return;
      const target = (currentIdx + 1 + Math.floor(Math.random() * (items.length - 1))) % items.length;
      if (reduce.matches) {
        showIdx(target, true);
        return;
      }
      spinning = true;
      reel?.setAttribute('aria-busy', 'true');
      const totalSteps = Math.max(6, items.length + 3);
      let step = 0;
      const tick = () => {
        step += 1;
        if (step >= totalSteps) {
          showIdx(target, true);
          spinning = false;
          reel?.setAttribute('aria-busy', 'false');
          return;
        }
        showIdx((currentIdx + 1) % items.length, false);
        const delay = 55 + Math.round(Math.pow(step / totalSteps, 2) * 165);
        spinTimer = window.setTimeout(tick, delay);
      };
      tick();
    });

    reduce.addEventListener?.('change', () => {
      if (reduce.matches && spinning) {
        window.clearTimeout(spinTimer);
        spinning = false;
        reel?.setAttribute('aria-busy', 'false');
        showIdx(currentIdx, true);
      }
    });
  }

  // Effect 2: Pull Lamp Light/Dark Toggle
  const lampBtn = document.querySelector('[data-pull-lamp]');
  if (lampBtn) {
    const syncLampAria = () => {
      const mode = root.dataset.lamp === 'dark' ? 'dark' : 'light';
      lampBtn.setAttribute('aria-pressed', mode === 'dark' ? 'true' : 'false');
    };
    syncLampAria();
    lampBtn.addEventListener('click', () => {
      root.dataset.lamp = root.dataset.lamp === 'dark' ? 'light' : 'dark';
      syncLampAria();
      if (!reduce.matches) {
        lampBtn.classList.remove('is-pulling');
        void lampBtn.offsetWidth;
        lampBtn.classList.add('is-pulling');
        window.setTimeout(() => lampBtn.classList.remove('is-pulling'), 280);
      }
    });
  }

  // Effect 3: Custom Desktop Cursor
  const cursor = document.getElementById('custom-cursor');
  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)');
  if (cursor && finePointer.matches && !reduce.matches) {
    let tx = -100, ty = -100, cx = -100, cy = -100, raf = 0;
    const renderCursor = () => {
      cx += (tx - cx) * 0.22;
      cy += (ty - cy) * 0.22;
      cursor.style.transform = `translate3d(${cx}px, ${cy}px, 0) translate(-50%, -50%)`;
      if (Math.abs(tx - cx) > 0.3 || Math.abs(ty - cy) > 0.3) {
        raf = requestAnimationFrame(renderCursor);
      } else {
        raf = 0;
      }
    };
    document.addEventListener('mousemove', e => {
      if (reduce.matches) return;
      tx = e.clientX;
      ty = e.clientY;
      cursor.classList.add('is-visible');
      const target = e.target;
      const isView = target instanceof Element && Boolean(target.closest('.gallery-item, .project-card'));
      const isHover = !isView && target instanceof Element && Boolean(target.closest('a, button, [role="button"]'));
      cursor.classList.toggle('is-view', isView);
      cursor.classList.toggle('is-hover', isHover);
      if (!raf) raf = requestAnimationFrame(renderCursor);
    }, { passive: true });
    document.addEventListener('mouseleave', () => cursor.classList.remove('is-visible'));
  }

  // Effect 4: Interactive Ink Stamp
  const stampToggle = document.querySelector('[data-stamp-toggle]');
  const stampClear = document.querySelector('[data-stamp-clear]');
  const stampTpl = document.getElementById('stamp-label-tpl');
  if (stampToggle && stampTpl) {
    let stampMode = false;
    const stamps = [];
    const syncClear = () => {
      if (stampClear) stampClear.hidden = stamps.length === 0;
    };
    stampToggle.addEventListener('click', () => {
      stampMode = !stampMode;
      stampToggle.setAttribute('aria-pressed', stampMode ? 'true' : 'false');
      document.body.classList.toggle('is-stamp-mode', stampMode);
    });
    stampClear?.addEventListener('click', () => {
      while (stamps.length) stamps.pop()?.remove();
      syncClear();
    });
    document.addEventListener('click', e => {
      if (!stampMode || !(e.target instanceof Element)) return;
      if (e.target.closest('.stamp-dock, .site-header, #main-nav, .pull-lamp, #portfolio-lightbox, a, button, input, iframe')) {
        return;
      }
      if (stamps.length >= 18) stamps.shift()?.remove();
      const seal = document.createElement('div');
      seal.className = 'ink-stamp';
      seal.setAttribute('aria-hidden', 'true');
      const rot = (Math.random() * 28 - 14).toFixed(1);
      seal.style.left = `${e.pageX}px`;
      seal.style.top = `${e.pageY}px`;
      seal.style.setProperty('--stamp-rot', `${rot}deg`);
      seal.appendChild(stampTpl.content.cloneNode(true));
      document.body.appendChild(seal);
      stamps.push(seal);
      syncClear();
    });
  }

  // Effect 6: Scroll Progress Bar
  const progressBar = document.querySelector('[data-scroll-progress]');
  if (progressBar) {
    const fill = progressBar.querySelector('.scroll-progress-fill');
    const pill = document.querySelector('[data-scroll-pill]');
    let pRaf = 0;
    const updateProgress = () => {
      pRaf = 0;
      const doc = document.documentElement;
      const maxScroll = Math.max(1, doc.scrollHeight - window.innerHeight);
      const ratio = Math.max(0, Math.min(1, window.scrollY / maxScroll));
      if (fill) fill.style.transform = `scaleX(${ratio.toFixed(4)})`;
      if (pill) pill.textContent = `${Math.round(ratio * 100)}%`;
    };
    window.addEventListener('scroll', () => {
      if (!pRaf) pRaf = requestAnimationFrame(updateProgress);
    }, { passive: true });
    window.addEventListener('resize', updateProgress, { passive: true });
    updateProgress();
  }

  // Effect 7: 3D Magnetic Card Tilt
  if (document.body.classList.contains('effect-card-tilt') && finePointer.matches && !reduce.matches) {
    document.querySelectorAll('.exp-card, .project-card, .image-frame, .monogram-plate').forEach(card => {
      card.addEventListener('mousemove', e => {
        if (reduce.matches) return;
        const rect = card.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        const rx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
        const ry = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
        const rotY = (rx * 4.5).toFixed(2);
        const rotX = (-ry * 4.5).toFixed(2);
        card.classList.add('is-tilting');
        card.style.transform = `perspective(900px) rotateX(${rotX}deg) rotateY(${rotY}deg) translateY(-2px)`;
      }, { passive: true });
      card.addEventListener('mouseleave', () => {
        card.classList.remove('is-tilting');
        card.style.transform = '';
      });
    });
  }

  // Effect 8: Magnetic Buttons
  if (document.body.classList.contains('effect-magnetic-buttons') && finePointer.matches && !reduce.matches) {
    document.querySelectorAll('.btn-primary, .btn-secondary, .lang-switch').forEach(btn => {
      btn.addEventListener('mousemove', e => {
        if (reduce.matches) return;
        const rect = btn.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        const dx = ((e.clientX - rect.left) / rect.width - 0.5) * 10;
        const dy = ((e.clientY - rect.top) / rect.height - 0.5) * 8;
        btn.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0)`;
      }, { passive: true });
      btn.addEventListener('mouseleave', () => {
        btn.style.transform = '';
      });
    });
  }

  // Effect 9: Typewriter Dynamic Tagline
  const twEl = document.querySelector('[data-typewriter]');
  if (twEl) {
    const twText = twEl.querySelector('.typewriter-text');
    let zhList = [];
    let enList = [];
    try { zhList = JSON.parse(twEl.dataset.itemsZh || '[]'); } catch (_) {}
    try { enList = JSON.parse(twEl.dataset.itemsEn || '[]'); } catch (_) {}
    const getItems = () => (root.lang === 'en' ? enList : zhList);
    if (twText && (zhList.length || enList.length)) {
      if (reduce.matches) {
        twText.textContent = getItems()[0] || '';
      } else {
        let pIdx = 0;
        let cIdx = 0;
        let deleting = false;
        const stepType = () => {
          if (reduce.matches) {
            twText.textContent = getItems()[0] || '';
            return;
          }
          const items = getItems();
          const phrase = String(items[pIdx % items.length] || '');
          if (!phrase) return;
          if (!deleting) {
            cIdx = Math.min(phrase.length, cIdx + 1);
            twText.textContent = phrase.slice(0, cIdx);
            if (cIdx >= phrase.length) {
              deleting = true;
              window.setTimeout(stepType, 1600);
              return;
            }
            window.setTimeout(stepType, 65);
          } else {
            cIdx = Math.max(0, cIdx - 1);
            twText.textContent = phrase.slice(0, cIdx);
            if (cIdx <= 0) {
              deleting = false;
              pIdx = (pIdx + 1) % items.length;
              window.setTimeout(stepType, 320);
              return;
            }
            window.setTimeout(stepType, 34);
          }
        };
        window.setTimeout(stepType, 550);
      }
    }
  }

  // Effect 10: Confetti Contact Copy
  const copyToast = document.getElementById('copy-toast');
  let toastTimer = 0;
  const showCopyToast = msg => {
    if (!copyToast) return;
    copyToast.textContent = msg;
    copyToast.classList.add('is-visible');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => copyToast.classList.remove('is-visible'), 1800);
  };
  const spawnConfetti = (x, y) => {
    if (reduce.matches) return;
    const styles = getComputedStyle(root);
    const colors = [
      styles.getPropertyValue('--accent').trim() || '#1d4ed8',
      styles.getPropertyValue('--accent-secondary').trim() || '#0ea5e9',
      '#facc15',
      '#34d399',
    ];
    for (let i = 0; i < 18; i++) {
      const p = document.createElement('span');
      p.className = 'confetti-particle';
      p.setAttribute('aria-hidden', 'true');
      p.style.background = colors[i % colors.length];
      p.style.left = `${x}px`;
      p.style.top = `${y}px`;
      const angle = (Math.PI * 2 * i) / 18 + (Math.random() - 0.5) * 0.35;
      const dist = 36 + Math.random() * 58;
      const dx = Math.cos(angle) * dist;
      const dy = Math.sin(angle) * dist - 18;
      const rot = Math.round(Math.random() * 320 - 160);
      document.body.appendChild(p);
      requestAnimationFrame(() => {
        p.style.transition = 'transform 0.68s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.68s ease';
        p.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) rotate(${rot}deg)`;
        p.style.opacity = '0';
      });
      window.setTimeout(() => p.remove(), 740);
    }
  };
  document.querySelectorAll('[data-confetti-trigger]').forEach(btn => {
    btn.addEventListener('click', async e => {
      const val = btn.dataset.copyValue || '';
      if (!val) return;
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(val);
        } else {
          const ta = document.createElement('textarea');
          ta.value = val;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          ta.remove();
        }
        showCopyToast((root.lang === 'en' ? 'Copied: ' : '已复制：') + val);
      } catch (_) {
        showCopyToast(val);
      }
      const rect = btn.getBoundingClientRect();
      const cx = e.clientX || rect.left + rect.width / 2;
      const cy = e.clientY || rect.top + rect.height / 2;
      spawnConfetti(cx, cy);
    });
  });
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


def build_slot_items(data: Dict[str, Any], effects_cfg: Dict[str, Any]) -> List[Any]:
    custom = effects_cfg.get('slot_items')
    if isinstance(custom, list) and custom:
        return [item for item in custom if item]
    candidates: List[Any] = []
    seen_keys: Set[Tuple[str, str]] = set()

    def push(val: Any) -> None:
        zh, en = bi_pair(val)
        if not zh and not en:
            return
        k = (zh.strip(), en.strip())
        if k not in seen_keys:
            seen_keys.add(k)
            candidates.append(val)

    hero = data.get('hero') or {}
    for r in hero.get('ribbon') or []:
        push(r)
    skills = data.get('skills') or {}
    for cat in skills.get('categories') or []:
        for t in (cat.get('tags') or [])[:2]:
            push(t)
    if hero.get('role'):
        push(hero.get('role'))
    if not candidates:
        push({'zh': '公开可验证经历', 'en': 'Verified Public Facts'})
        push({'zh': '轻量工程原型', 'en': 'Pragmatic Prototyping'})
    return candidates[:8]


def build_typewriter_items(data: Dict[str, Any], effects_cfg: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    custom = effects_cfg.get('typewriter_items')
    raw_items: List[Any] = []
    if isinstance(custom, list) and custom:
        raw_items = [item for item in custom if item]
    else:
        hero = data.get('hero') or {}
        if hero.get('role'):
            raw_items.append(hero['role'])
        for r in (hero.get('ribbon') or [])[:5]:
            raw_items.append(r)
        if not raw_items:
            raw_items = [{'zh': '产品思维 · 数据洞察 · 工程实现', 'en': 'Product · Analytics · Engineering'}]

    zh_list: List[str] = []
    en_list: List[str] = []
    for item in raw_items[:8]:
        z, e = bi_pair(item)
        if z.strip():
            zh_list.append(z.strip())
        if e.strip():
            en_list.append(e.strip())
    if not zh_list:
        zh_list = en_list or ['Portfolio']
    if not en_list:
        en_list = zh_list or ['Portfolio']
    return zh_list, en_list


def prepare_uploaded_assets(
    render_data: Dict[str, Any],
    prefs: Dict[str, Any],
    pref_path: Optional[Path],
) -> List[Tuple[Path, str]]:
    """根据 preferences.json 中的 assets.uploaded 注入相对路径并返回 (src, dst_rel) 复制清单。"""
    if pref_path is None:
        return []
    assets_cfg = prefs.get('assets') if isinstance(prefs.get('assets'), dict) else {}
    uploaded = assets_cfg.get('uploaded') if isinstance(assets_cfg.get('uploaded'), dict) else {}
    if not uploaded:
        return []

    pref_dir = pref_path.resolve().parent
    uploads_root = (pref_dir / 'uploads').resolve()
    copy_jobs: List[Tuple[Path, str]] = []

    def _safe_src(rel: Any, expected_slot: str) -> Optional[Tuple[Path, str]]:
        if not isinstance(rel, str):
            return None
        clean = rel.strip().replace('\\', '/')
        if not clean.startswith(f'uploads/{expected_slot}/') or '..' in clean.split('/'):
            return None
        candidate = (pref_dir / clean).resolve()
        if uploads_root not in candidate.parents or not candidate.is_file():
            return None
        dst_rel = f'images/uploaded/{expected_slot}/{candidate.name}'
        return candidate, dst_rel

    # 1. Portrait
    if assets_cfg.get('use_portrait', True):
        p_res = _safe_src(uploaded.get('portrait'), 'portrait')
        if p_res:
            src_p, dst_p = p_res
            copy_jobs.append((src_p, dst_p))
            hero = dict(render_data.get('hero') or {})
            hero['portrait'] = dst_p
            render_data['hero'] = hero

    # 2. Gallery
    if assets_cfg.get('use_gallery', True) and isinstance(uploaded.get('gallery'), list):
        new_items: List[Dict[str, Any]] = []
        for g_item in uploaded['gallery']:
            if not isinstance(g_item, dict):
                continue
            g_res = _safe_src(g_item.get('path'), 'gallery')
            if not g_res:
                continue
            src_g, dst_g = g_res
            copy_jobs.append((src_g, dst_g))
            cap = g_item.get('caption') if isinstance(g_item.get('caption'), dict) else {'zh': '', 'en': ''}
            cap_zh = str(cap.get('zh') or '').strip()
            cap_en = str(cap.get('en') or '').strip()
            new_items.append({
                'src': dst_g,
                'caption': {'zh': cap_zh, 'en': cap_en},
                'alt': {'zh': cap_zh or '作品展示', 'en': cap_en or 'Showcase'},
            })
        if new_items:
            existing_gal = [
                g for g in (render_data.get('gallery') or [])
                if isinstance(g, dict) and g.get('src') not in {it['src'] for it in new_items}
            ]
            render_data['gallery'] = new_items + existing_gal

    # 3. Logos (copy and optionally wire matching org/school entries with empty logo)
    if isinstance(uploaded.get('logos'), list):
        logo_entries: List[Tuple[str, str]] = []
        for l_item in uploaded['logos']:
            if not isinstance(l_item, dict):
                continue
            l_res = _safe_src(l_item.get('path'), 'logos')
            if not l_res:
                continue
            src_l, dst_l = l_res
            copy_jobs.append((src_l, dst_l))
            label = str(l_item.get('label') or '').strip().lower()
            if label:
                logo_entries.append((label, dst_l))
        if logo_entries:
            exp = dict(render_data.get('experience') or {})
            exp_items = [dict(it) for it in (exp.get('items') or []) if isinstance(it, dict)]
            for it in exp_items:
                if it.get('logo'):
                    continue
                org_zh, org_en = bi_pair(it.get('org'))
                short_zh, short_en = bi_pair(it.get('org_short'))
                hay = f'{org_zh} {org_en} {short_zh} {short_en}'.lower()
                for lbl, dst_l in logo_entries:
                    if lbl in hay:
                        it['logo'] = dst_l
                        break
            exp['items'] = exp_items
            render_data['experience'] = exp

            about = dict(render_data.get('about') or {})
            edu_items = [dict(ed) for ed in (about.get('education') or []) if isinstance(ed, dict)]
            for ed in edu_items:
                if ed.get('logo'):
                    continue
                sch_zh, sch_en = bi_pair(ed.get('school'))
                hay = f'{sch_zh} {sch_en}'.lower()
                for lbl, dst_l in logo_entries:
                    if lbl in hay:
                        ed['logo'] = dst_l
                        break
            about['education'] = edu_items
            render_data['about'] = about

    return copy_jobs


def render_html(
    data: Dict[str, Any],
    theme: str,
    effects: Optional[List[str]] = None,
    inline_css: Optional[str] = None,
    inline_js: Optional[str] = None,
    design_tokens: Optional[Dict[str, Any]] = None,
    lang_mode: str = 'bilingual',
    modules: Optional[Dict[str, bool]] = None,
    assets: Optional[Dict[str, bool]] = None,
) -> str:
    active_effects = list(effects or [])
    effects_set = set(active_effects)
    effects_cfg = data.get('effects_config') if isinstance(data.get('effects_config'), dict) else {}
    tokens = design_tokens or {}
    theme_defaults = THEME_TOKEN_DEFAULTS.get(theme, THEME_TOKEN_DEFAULTS['editorial-warm'])
    eff_typo = tokens.get('typography') if tokens.get('typography') in VALID_TYPOGRAPHIES else theme_defaults['typography']
    eff_surface = tokens.get('surface_style') if tokens.get('surface_style') in VALID_SURFACES else theme_defaults['surface_style']
    eff_density = tokens.get('density') if tokens.get('density') in VALID_DENSITIES else theme_defaults['density']
    eff_layout = tokens.get('layout') if tokens.get('layout') in VALID_LAYOUTS else theme_defaults['layout']

    mod_cfg = modules or {}
    show_about = mod_cfg.get('about', True)
    show_exp = mod_cfg.get('experience', True)
    show_skills = mod_cfg.get('skills', True)
    show_projects = mod_cfg.get('projects', True)
    show_ai_qa = mod_cfg.get('ai_qa', True)
    show_gallery = mod_cfg.get('gallery', True)
    show_contact = mod_cfg.get('contact', True)

    asset_cfg = assets or {}
    use_portrait = asset_cfg.get('use_portrait', True)
    use_gallery = asset_cfg.get('use_gallery', True)

    meta = data.get('meta', {})
    hero = data.get('hero', {})
    about = data.get('about', {})
    exp = data.get('experience', {})
    skills = data.get('skills', {})
    projects = data.get('projects', {})
    gallery = (data.get('gallery') or []) if (show_gallery and use_gallery) else []
    contact = data.get('contact', {})
    footer = data.get('footer', {})

    if lang_mode == 'zh-only':
        default_lang = 'zh-CN'
    elif lang_mode == 'en-only':
        default_lang = 'en'
    else:
        lang_mode = 'bilingual'
        default_lang = 'en' if data.get('default_lang') == 'en' else 'zh-CN'

    title_zh, title_en = bi_pair(meta.get('title') or hero.get('name') or 'Portfolio')
    desc_zh, desc_en = bi_pair(meta.get('description') or hero.get('summary') or '')
    monogram = esc(meta.get('monogram') or 'P')
    brand_raw = meta.get('brand_text') or hero.get('name') or ''
    brand_html = render_bi(brand_raw)

    pal_in = tokens.get('palette') if isinstance(tokens.get('palette'), dict) else {}
    bg_hex = _normalize_hex(pal_in.get('background')) or THEME_PALETTE_DEFAULTS.get(theme, THEME_PALETTE_DEFAULTS['editorial-warm'])['background']
    base_scheme = 'dark' if _relative_luminance(bg_hex) < 0.35 else 'light'

    accent_defaults = {
        'editorial-warm': '#b7432b',
        'editorial-sage': '#526546',
        'studio-noir': '#e2a857',
        'swiss-bento': '#1d4ed8',
        'playful-zine': '#ff4d4f',
    }
    accent_default = _normalize_hex(pal_in.get('accent')) or accent_defaults.get(theme, '#b7432b')

    # Lamp state attributes
    lamp_attrs = ''
    pull_lamp_html = ''
    if 'pull-lamp' in effects_set:
        raw_lamp = str(effects_cfg.get('lamp_default') or '').strip().lower()
        lamp_default = raw_lamp if raw_lamp in {'light', 'dark'} else base_scheme
        lamp_attrs = f' data-lamp="{esc(lamp_default)}" data-lamp-default="{esc(lamp_default)}"'
        pull_lamp_html = (
            '<div class="pull-lamp">'
            '<button type="button" class="pull-lamp-btn" data-pull-lamp aria-pressed="false" title="拉灯切换昼夜 / Pull to toggle light">'
            '<span class="lamp-cord" aria-hidden="true"></span>'
            '<span class="lamp-shade" aria-hidden="true">'
            '<svg width="26" height="24" viewBox="0 0 26 24" fill="none">'
            '<path d="M7 5h12l4 11H3L7 5z" fill="currentColor" opacity="0.9"/>'
            '<circle cx="13" cy="18" r="3.5" class="lamp-bulb"/>'
            '</svg>'
            '</span>'
            '<span class="lamp-label"><span class="lang-zh">拉灯</span><span class="lang-en">Lamp</span></span>'
            '</button>'
            '</div>'
            '<div class="lamp-glow" aria-hidden="true"></div>'
        )

    # Slot machine in Hero
    slot_html = ''
    if 'slot-machine' in effects_set:
        s_items = build_slot_items(data, effects_cfg)
        reel_items = ''.join(
            f'<div class="slot-item{" is-active" if idx == 0 else ""}">{render_bi(val)}</div>'
            for idx, val in enumerate(s_items)
        )
        slot_html = (
            '<div class="slot-widget" data-slot-widget>'
            f'<div class="slot-reel" aria-live="polite">{reel_items}</div>'
            '<button type="button" class="slot-spin-btn" data-slot-spin>'
            '<span aria-hidden="true">🎰</span>'
            '<span class="lang-zh">摇一摇</span><span class="lang-en">Spin</span>'
            '</button>'
            '</div>'
        )

    # Custom cursor
    cursor_html = (
        '<div id="custom-cursor" class="custom-cursor" aria-hidden="true"><span class="cursor-pill">VIEW</span></div>'
        if 'custom-cursor' in effects_set else ''
    )

    # Interactive Stamp
    stamp_html = ''
    if 'stamp' in effects_set:
        stamp_val = effects_cfg.get('stamp_text')
        if not stamp_val:
            b_zh, b_en = bi_pair(brand_raw)
            m_raw = str(meta.get('monogram') or 'P').strip()
            stamp_val = {'zh': f'{m_raw} · {b_zh}'.strip(' ·'), 'en': f'{m_raw} · {b_en}'.strip(' ·')}
        stamp_html = (
            '<div class="stamp-dock" data-stamp-dock>'
            '<button type="button" class="stamp-btn" data-stamp-toggle aria-pressed="false">'
            '<span aria-hidden="true">💮</span>'
            '<span class="lang-zh">盖章模式</span><span class="lang-en">Stamp Mode</span>'
            '</button>'
            '<button type="button" class="stamp-clear-btn" data-stamp-clear hidden>'
            '<span class="lang-zh">清空印章</span><span class="lang-en">Clear</span>'
            '</button>'
            '</div>'
            f'<template id="stamp-label-tpl">{render_bi(stamp_val)}</template>'
        )

    # Scroll Progress Bar
    scroll_progress_html = (
        '<div class="scroll-progress-bar" data-scroll-progress aria-hidden="true">'
        '<span class="scroll-progress-fill"></span>'
        '</div>'
        '<div class="scroll-progress-pill" data-scroll-pill aria-hidden="true">0%</div>'
        if 'scroll-progress' in effects_set else ''
    )

    # Typewriter Dynamic Tagline
    typewriter_html = ''
    if 'typewriter-headline' in effects_set:
        tw_zh, tw_en = build_typewriter_items(data, effects_cfg)
        tw_initial = tw_en[0] if default_lang == 'en' else tw_zh[0]
        typewriter_html = (
            f'<div class="typewriter-line" data-typewriter '
            f'data-items-zh="{esc(json.dumps(tw_zh, ensure_ascii=False))}" '
            f'data-items-en="{esc(json.dumps(tw_en, ensure_ascii=False))}">'
            f'<span class="typewriter-prefix" aria-hidden="true">›</span>'
            f'<span class="typewriter-text">{esc(tw_initial)}</span>'
            f'<span class="typewriter-caret" aria-hidden="true"></span>'
            f'</div>'
        )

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

    portrait_url = sanitize_url(hero.get('portrait', '')) if use_portrait else ''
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
        edu_top_html = (
            f'<div class="edu-top"><span class="edu-school">{render_bi(ed.get("school"))}</span>'
            f'<span class="edu-period">{esc(ed.get("period", ""))}</span></div>'
        )
        edu_deg_html = f'<div class="edu-degree">{render_bi(ed.get("degree"))}</div>'
        edu_logo_url = sanitize_url(ed.get('logo', ''))
        if edu_logo_url and not edu_logo_url.startswith(('mailto:', '#')):
            edu_logo_bg = safe_color(ed.get('logo_bg'), '#ffffff')
            school_alt, _ = bi_pair(ed.get('school') or 'University')
            edu_header_html = (
                f'<div class="edu-header-row">'
                f'<div class="edu-brand" style="background:{esc(edu_logo_bg)}">'
                f'<img src="{esc(edu_logo_url)}" alt="{esc(school_alt)}" loading="lazy">'
                f'</div>'
                f'<div class="edu-header-main">{edu_top_html}{edu_deg_html}</div>'
                f'</div>'
            )
        else:
            edu_header_html = f'{edu_top_html}{edu_deg_html}'
        edu_cards.append(
            f'<article class="edu-card">'
            f'{edu_header_html}'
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

        logo_url = sanitize_url(item.get('logo', ''))
        if logo_url and not logo_url.startswith(('mailto:', '#')):
            logo_bg = safe_color(item.get('logo_bg'), '#ffffff')
            org_alt, _ = bi_pair(item.get('org') or item.get('org_short') or 'Organization')
            exp_brand_html = (
                f'<div class="exp-brand exp-brand-logo" style="background:{esc(logo_bg)}">'
                f'<img src="{esc(logo_url)}" alt="{esc(org_alt)}" loading="lazy">'
                f'</div>'
            )
        else:
            exp_brand_html = f'<div class="exp-brand" aria-hidden="true">{render_bi(item.get("org_short") or "EXP")}</div>'

        exp_cards.append(
            f'<article class="exp-card{featured_cls}" style="--timeline-color:{esc(b_color)}">'
            f'{exp_brand_html}'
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
    if ai and show_ai_qa:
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
            gal_cls = 'curated-gallery polaroid-gallery' if 'polaroid-gallery' in effects_set else 'curated-gallery'
            gallery_html = f'<div class="{gal_cls}">{"".join(g_items)}</div>'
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
    has_confetti = 'confetti-contact' in effects_set
    for lk in contact.get('links') or []:
        href = sanitize_url(lk.get('href', ''), allow_relative=True)
        if not href:
            continue
        ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith(('http://', 'https://')) else ''
        link_html = (
            f'<a class="contact-link" href="{esc(href)}"{ext}>'
            f'<span class="contact-label">{render_bi(lk.get("label"))}</span>'
            f'<span class="contact-val">{render_bi(lk.get("value"))}</span>'
            f'</a>'
        )
        if has_confetti:
            val_zh, val_en = bi_pair(lk.get('value') or '')
            copy_val = val_zh or val_en or href
            c_links.append(
                f'<div class="contact-row">{link_html}'
                f'<button type="button" class="contact-copy-btn" data-copy-value="{esc(copy_val)}" data-confetti-trigger>'
                f'<span class="lang-zh">复制</span><span class="lang-en">Copy</span>'
                f'</button></div>'
            )
        else:
            c_links.append(link_html)
    toast_html = '<div class="copy-toast" id="copy-toast" role="status" aria-live="polite"></div>' if has_confetti else ''
    avail_html = f'<div class="availability-pill">{render_bi(contact.get("availability"))}</div>' if contact.get('availability') else ''

    body_classes = [
        f'theme-{theme}',
        f'layout-{eff_layout}',
        f'surface-{eff_surface}',
        f'density-{eff_density}',
        f'typo-{eff_typo}',
    ] + [f'effect-{eff}' for eff in active_effects]
    if lang_mode != 'bilingual':
        body_classes.append('single-lang')
    body_cls_str = ' '.join(body_classes)

    nav_items = []
    if show_about:
        nav_items.append('<a href="#about"><span class="lang-zh">关于</span><span class="lang-en">About</span></a>')
    if show_exp:
        nav_items.append('<a href="#experience"><span class="lang-zh">经历</span><span class="lang-en">Experience</span></a>')
    if show_skills:
        nav_items.append('<a href="#skills"><span class="lang-zh">技能</span><span class="lang-en">Skills</span></a>')
    if show_projects or gallery_html or ai_html:
        nav_items.append('<a href="#projects"><span class="lang-zh">作品</span><span class="lang-en">Projects</span></a>')
    if show_contact:
        nav_items.append('<a href="#contact"><span class="lang-zh">联系</span><span class="lang-en">Contact</span></a>')
    nav_html = ''.join(nav_items)

    lang_switch_html = (
        '      <button type="button" class="lang-switch" data-lang-toggle aria-label="Switch language">\n'
        '        <span class="opt-zh">中</span><span class="sep">/</span><span class="opt-en">EN</span>\n'
        '      </button>'
        if lang_mode == 'bilingual' else ''
    )

    about_section = f"""    <section id="about" class="page-section">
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
    </section>""" if show_about else ''

    exp_section = f"""    <section id="experience" class="page-section">
      <div class="eyebrow">{render_bi(exp.get("eyebrow"))}</div>
      <h2 class="section-title">{render_bi(exp.get("title"), allow_em=True)}</h2>
      <p class="section-lead">{render_bi(exp.get("lead"))}</p>
      <div class="exp-grid">{"".join(exp_cards)}</div>
    </section>""" if show_exp else ''

    skills_section = f"""    <div class="skills-band">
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
    </div>""" if show_skills else ''

    projects_section = f"""    <section id="projects" class="page-section">
      <div class="eyebrow">{render_bi(projects.get("eyebrow"))}</div>
      <h2 class="section-title">{render_bi(projects.get("title"), allow_em=True)}</h2>
      <p class="section-lead">{render_bi(projects.get("lead"))}</p>
      {f'<div class="projects-grid">{"".join(proj_cards)}</div>' if show_projects else ''}
      {ai_html}
      {gallery_html}
    </section>""" if (show_projects or ai_html or gallery_html) else ''

    contact_section = f"""    <section id="contact" class="page-section contact-section">
      <div class="contact-spread">
        <div>
          <div class="eyebrow">{render_bi(contact.get("eyebrow"))}</div>
          <h2 class="section-title">{render_bi(contact.get("title"), allow_em=True)}</h2>
          <p class="section-lead" style="margin-bottom:0">{render_bi(contact.get("summary"))}</p>
          {avail_html}
        </div>
        <div class="contact-links">{"".join(c_links)}</div>
      </div>
    </section>""" if show_contact else ''

    css_tag = f'<style>\n{inline_css}\n</style>' if inline_css is not None else '<link rel="stylesheet" href="styles.css">'
    js_tag = f'<script>\n{inline_js}\n</script>' if inline_js is not None else '<script src="app.js" defer></script>'

    return f"""<!DOCTYPE html>
<html lang="{esc(default_lang)}" data-default-lang="{esc(default_lang)}" data-lang-mode="{esc(lang_mode)}" data-theme="{esc(theme)}" data-base-scheme="{esc(base_scheme)}"{lamp_attrs} data-title-zh="{esc(title_zh)}" data-title-en="{esc(title_en)}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title_zh if default_lang == 'zh-CN' else title_en)}</title>
  <meta name="description" content="{esc(desc_zh or desc_en)}">
  {css_tag}
</head>
<body class="{esc(body_cls_str)}">
  <header class="site-header">
    <div class="header-inner">
      <a class="wordmark" href="#hero">{monogram}<span>{brand_html}</span></a>
      <nav id="main-nav" aria-label="Primary Navigation">
        {nav_html}
      </nav>
{lang_switch_html}
    </div>
  </header>
  {pull_lamp_html}
  {scroll_progress_html}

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
          {typewriter_html}
          <p class="hero-desc">{render_bi(hero.get("summary"))}</p>
          {slot_html}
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

{about_section}

{exp_section}

{skills_section}

{projects_section}

{contact_section}
  </main>

  <footer>
    <div class="footer-inner">
      <span>{brand_html}</span>
      <span>{render_bi(footer.get("note"))}</span>
    </div>
  </footer>

  {lightbox_html}
  {stamp_html}
  {toast_html}
  {cursor_html}
  {js_tag}
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description='Render a personalized bilingual portfolio site from portfolio.json')
    ap.add_argument('input_json', type=Path, help='Path to portfolio.json')
    ap.add_argument('-o', '--output', type=Path, default=None, help='Output directory (multi-file) or .html file (--single-file)')
    ap.add_argument('--single-file', action='store_true', help='Inline CSS and JS into a single self-contained HTML file')
    ap.add_argument('--theme', choices=list(VALID_THEMES), default=None, help='Override JSON theme')
    ap.add_argument('--effects', action='append', default=None, help='Comma-separated interactive effects (overrides JSON effects)')
    ap.add_argument('--preferences', type=Path, default=None, help='Path to preferences.json from preference_ui.py')
    ap.add_argument('--audit-only', action='store_true', help='Run public-safety audit only and exit 0/1 without writing files')
    ap.add_argument('--audit-library', type=Path, default=None, help='Optional experience library path for full privacy & banned-number audit')
    ap.add_argument('--redact', action='append', default=[], help='Sensitive term to block before rendering (repeatable or comma-separated)')
    ap.add_argument('--allow-phone', action='store_true', help='Allow 11-digit CN phone numbers during public-safety audit')
    args = ap.parse_args()

    if not args.audit_only and args.output is None:
        ap.error('渲染模式必须提供 -o/--output（若仅运行安全审计请传 --audit-only）')

    if not args.input_json.is_file():
        print(f'找不到输入文件：{args.input_json}', file=sys.stderr)
        sys.exit(2)

    data = json.loads(args.input_json.read_text(encoding='utf-8'))

    prefs: Dict[str, Any] = {}
    if args.preferences is not None:
        if not args.preferences.is_file():
            print(f'找不到偏好配置文件：{args.preferences}', file=sys.stderr)
            sys.exit(2)
        prefs = json.loads(args.preferences.read_text(encoding='utf-8-sig'))
        if not isinstance(prefs, dict):
            print(f'偏好配置文件格式错误：{args.preferences}', file=sys.stderr)
            sys.exit(2)

    theme = args.theme or prefs.get('theme_base') or data.get('theme') or 'editorial-warm'
    if theme not in VALID_THEMES:
        print(f'不支持的主题 {theme}，仅支持 {" / ".join(VALID_THEMES)}', file=sys.stderr)
        sys.exit(2)

    design_tokens = merge_design_tokens(data.get('design_tokens'), prefs.get('design_tokens'))

    if args.effects is None and isinstance(prefs.get('effects'), list):
        data_for_effects = dict(data)
        data_for_effects['effects'] = prefs['effects']
        effects = resolve_effects(data_for_effects, None)
    else:
        effects = resolve_effects(data, args.effects)

    pref_lang = prefs.get('language') if isinstance(prefs.get('language'), dict) else {}
    lang_mode = pref_lang.get('mode') if pref_lang.get('mode') in {'bilingual', 'zh-only', 'en-only'} else 'bilingual'
    render_data = json.loads(json.dumps(data))
    if pref_lang.get('default_lang') in {'zh', 'en'}:
        render_data['default_lang'] = pref_lang['default_lang']

    copy_jobs = prepare_uploaded_assets(render_data, prefs, args.preferences)

    pref_privacy = prefs.get('privacy') if isinstance(prefs.get('privacy'), dict) else {}
    pref_redacts = [str(t).strip() for t in (pref_privacy.get('redact_terms') or []) if isinstance(t, str) and str(t).strip()]
    extra_redacts = parse_redact_args(pref_redacts + list(args.redact))
    allow_phone = bool(args.allow_phone or pref_privacy.get('allow_phone', False))

    passed, findings, checked_count = audit_portfolio(
        render_data, args.audit_library, allow_phone=allow_phone, extra_redact_terms=extra_redacts
    )
    print_audit_report(passed, findings, args.audit_library, checked_count, extra_redacts)
    if not passed:
        print('\n审计未通过：已中止网站生成，请先清理违规内容或禁用数字。', file=sys.stderr)
        sys.exit(1)

    if args.audit_only:
        print('AUDIT ONLY: PASS（未写入输出文件）')
        sys.exit(0)

    modules_cfg = prefs.get('modules') if isinstance(prefs.get('modules'), dict) else None
    assets_cfg = prefs.get('assets') if isinstance(prefs.get('assets'), dict) else None

    css = build_css(theme, design_tokens=design_tokens)
    js = build_js()

    assets_root = (args.output.parent if (args.single_file and args.output.suffix.lower() in {'.html', '.htm'}) else args.output)
    for src_file, dst_rel in copy_jobs:
        dst_file = assets_root / dst_rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    if args.single_file:
        out_html = args.output / 'index.html' if args.output.suffix.lower() not in {'.html', '.htm'} else args.output
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(
            render_html(
                render_data,
                theme,
                effects=effects,
                inline_css=css,
                inline_js=js,
                design_tokens=design_tokens,
                lang_mode=lang_mode,
                modules=modules_cfg,
                assets=assets_cfg,
            ),
            encoding='utf-8',
        )
        print(f'OUT (single-file, {theme}, effects={",".join(effects) or "none"}): {out_html} ({out_html.stat().st_size:,} bytes)')
    else:
        out_dir = args.output
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / 'styles.css').write_text(css, encoding='utf-8')
        (out_dir / 'app.js').write_text(js, encoding='utf-8')
        index_path = out_dir / 'index.html'
        index_path.write_text(
            render_html(
                render_data,
                theme,
                effects=effects,
                design_tokens=design_tokens,
                lang_mode=lang_mode,
                modules=modules_cfg,
                assets=assets_cfg,
            ),
            encoding='utf-8',
        )
        print(f'OUT (multi-file, {theme}, effects={",".join(effects) or "none"}): {out_dir}/index.html, styles.css, app.js')


if __name__ == '__main__':
    main()
