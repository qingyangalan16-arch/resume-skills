#!/usr/bin/env python3
"""将结构化简历 JSON 渲染为高还原单页 Word (.docx) + PDF + 视觉检查 PNG。

用法：
    python3 render_resume.py <resume.json> -o <输出.docx> [选项]

常用选项：
    --template <母版.docx>     从已有简历 .docx 自动提取证件照（除非指定 --no-photo 或 --photo）
    --photo <证件照.jpg|.png>  显式指定右上角证件照
    --no-photo                 不放证件照（英文/海外简历默认开启）
    --density <relaxed|normal|compact|tight>
                               排版松紧度，默认 normal；若刚好溢出 1–3 行可切 compact / tight
    --no-pdf                   仅生成 .docx，不调用 LibreOffice 转 PDF
    --png-dir <目录>           指定预览 PNG 输出目录（默认与输出 .docx 同目录的 _preview/ 下，
                               或用 --no-png 跳过转图）
    --no-png                   不生成预览 PNG
    --allow-multipage          允许超过 1 页不报非零退出码

依赖：
- .docx 生成：python-docx
- .pdf 转换：LibreOffice (soffice)
- 页数与排版填充率检测：PyMuPDF (fitz) / pdftoppm / Pillow（均优雅降级）
"""
import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Cm, Emu, Pt
except ImportError:
    print(
        '缺少依赖 python-docx，请先运行: pip install -r requirements.txt '
        '(Missing dependency python-docx; run: pip install -r requirements.txt)',
        file=sys.stderr,
    )
    sys.exit(2)

# 密度预设（对齐经典中文单页投行/咨询版式：段内紧行距、段间大呼吸感、正文五号/小五）
DENSITY_PRESETS = {
    'relaxed': dict(
        margin_t=0.85, margin_b=0.70, margin_lr=0.95,
        name_pt=13.0, contact_pt=10.5, sec_pt=12.0, body_pt=10.5,
        line_pt=14.4, sec_before=8.5, sec_after=2.5,
        item_after=0.8, entry_gap=7.5, entry_before=0.0,
    ),
    'normal': dict(
        margin_t=0.78, margin_b=0.62, margin_lr=0.95,
        name_pt=12.5, contact_pt=10.0, sec_pt=12.0, body_pt=10.5,
        line_pt=13.6, sec_before=7.5, sec_after=2.2,
        item_after=0.5, entry_gap=6.8, entry_before=0.0,
    ),
    'compact': dict(
        margin_t=0.68, margin_b=0.52, margin_lr=0.85,
        name_pt=12.0, contact_pt=9.5, sec_pt=11.5, body_pt=10.0,
        line_pt=12.8, sec_before=6.5, sec_after=1.8,
        item_after=0.4, entry_gap=6.0, entry_before=0.0,
    ),
    'tight': dict(
        margin_t=0.58, margin_b=0.45, margin_lr=0.75,
        name_pt=11.5, contact_pt=9.5, sec_pt=11.0, body_pt=9.5,
        line_pt=12.1, sec_before=5.5, sec_after=1.5,
        item_after=0.2, entry_gap=5.2, entry_before=0.0,
    ),
}


def resolve_zh_fonts() -> Tuple[str, str]:
    """跨平台解析中文宋体/楷体名称，确保 macOS LibreOffice 真正嵌入宋体/楷体（含真实粗体）而非回退无衬线黑体。"""
    if sys.platform == 'darwin':
        # macOS 简中环境下 LibreOffice 需按本地化中文名“宋体-简 / 楷体-简”才能命中 STSongti-SC 与 STKaitiSC（含 Regular/Bold）
        fc = shutil.which('fc-match')
        if fc:
            try:
                out_s = subprocess.run([fc, '宋体'], capture_output=True, text=True, timeout=3).stdout
                out_sc = subprocess.run([fc, 'Songti SC'], capture_output=True, text=True, timeout=3).stdout
                body = '宋体' if ('SimSun' in out_s) else ('宋体-简' if 'Songti' in out_sc else '华文宋体')
                out_k = subprocess.run([fc, '楷体'], capture_output=True, text=True, timeout=3).stdout
                out_kc = subprocess.run([fc, 'Kaiti SC'], capture_output=True, text=True, timeout=3).stdout
                head = '楷体' if ('KaiTi' in out_k) else ('楷体-简' if 'Kaiti' in out_kc else '华文楷体')
                return body, head
            except Exception:
                pass
        return '宋体-简', '楷体-简'
    return '宋体', '楷体'

FULLWIDTH_PUNCT = re.compile(r'[，。；：！？（）【】“”‘’、]')
BOLD_SPAN = re.compile(r'(\*\*[^*]+\*\*)')
URL_DOMAIN = re.compile(
    r'^(?:https?://)?([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?'
    r'(?:\.[a-zA-Z0-9-]+)*\.(?:com|cn|xin|site|io|ai|org|net|app|dev|co|me|edu|gov)(?:/[^\s]*)?)$'
)


def extract_clickable_url(text: str) -> Optional[str]:
    """如果整段文本是一个域名或 URL（如 example.com / https://...），返回规范化 https:// 链接。"""
    s = text.strip()
    if not s or ' ' in s or '@' in s:
        return None
    m = URL_DOMAIN.match(s)
    if not m:
        return None
    return s if s.startswith(('http://', 'https://')) else f'https://{s}'


def add_hyperlink_run(p, display_text: str, url: str, pt_size: float,
                      bold: bool = False, italic: bool = False,
                      east_asia: str = '宋体', ascii_font: str = 'Times New Roman'):
    """添加纯黑无下划线的极简可点击 Word/PDF 超链接，不破坏单页排版视觉。"""
    r_id = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement('w:hyperlink')
    hyperlink.set(qn('r:id'), r_id)

    new_run = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:ascii'), ascii_font)
    rFonts.set(qn('w:hAnsi'), ascii_font)
    rFonts.set(qn('w:cs'), ascii_font)
    rFonts.set(qn('w:eastAsia'), east_asia)
    rPr.append(rFonts)
    if bold:
        rPr.append(OxmlElement('w:b'))
    if italic:
        rPr.append(OxmlElement('w:i'))
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '000000')
    rPr.append(color)
    u = OxmlElement('w:u')
    u.set(qn('w:val'), 'none')
    rPr.append(u)
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), str(int(round(pt_size * 2))))
    rPr.append(sz)
    szCs = OxmlElement('w:szCs')
    szCs.set(qn('w:val'), str(int(round(pt_size * 2))))
    rPr.append(szCs)

    new_run.append(rPr)
    t = OxmlElement('w:t')
    t.text = display_text
    new_run.append(t)
    hyperlink.append(new_run)
    p._p.append(hyperlink)


def extract_photo_from_docx(template_path: Path) -> Optional[Tuple[bytes, str]]:
    """从母版 .docx 中提取第一张嵌入图片（证件照）。"""
    with zipfile.ZipFile(template_path) as z:
        media = sorted(
            n for n in z.namelist()
            if n.startswith('word/media/') and Path(n).suffix.lower() in {'.jpg', '.jpeg', '.png'}
        )
        if not media:
            return None
        return z.read(media[0]), Path(media[0]).suffix.lower()


def get_image_aspect(img_bytes: bytes) -> float:
    """返回图片宽高比 width / height。"""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            if h > 0:
                return w / h
    except Exception:
        pass
    return 0.75  # 标准证件照 3:4


def set_run_font(run, pt_size: float, bold: bool = False, italic: bool = False,
                 east_asia: str = '宋体', ascii_font: str = 'Times New Roman'):
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(pt_size)
    run.font.name = ascii_font
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.insert(0, rFonts)
    rFonts.set(qn('w:ascii'), ascii_font)
    rFonts.set(qn('w:hAnsi'), ascii_font)
    rFonts.set(qn('w:cs'), ascii_font)
    rFonts.set(qn('w:eastAsia'), east_asia)


def add_markdown_runs(p, text: str, pt_size: float, east_asia: str = '宋体',
                      ascii_font: str = 'Times New Roman', base_bold: bool = False,
                      base_italic: bool = False):
    """解析行内 **加粗** 片段并写入段落。"""
    for part in BOLD_SPAN.split(text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**') and len(part) > 4:
            r = p.add_run(part[2:-2])
            set_run_font(r, pt_size, bold=True, italic=base_italic,
                         east_asia=east_asia, ascii_font=ascii_font)
        else:
            r = p.add_run(part)
            set_run_font(r, pt_size, bold=base_bold, italic=base_italic,
                         east_asia=east_asia, ascii_font=ascii_font)


def add_bottom_border(p, sz: int = 6, color: str = '000000'):
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), str(sz))
    bottom.set(qn('w:space'), '2')
    bottom.set(qn('w:color'), color)
    pBdr.append(bottom)
    pPr.append(pBdr)


def configure_spacing(p, before: float = 0.0, after: float = 0.0,
                      line_pt: Optional[float] = None, line_mult: Optional[float] = None):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line_pt is not None:
        from docx.enum.text import WD_LINE_SPACING
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(line_pt)
    elif line_mult is not None:
        pf.line_spacing = line_mult


def add_floating_photo(p, img_bytes: bytes, printable_width_cm: float,
                       height_cm: float = 2.70):
    """在姓名段落中嵌入右上角浮动证件照。"""
    aspect = get_image_aspect(img_bytes)
    width_cm = min(height_cm * aspect, 2.25)
    height_cm = width_cm / aspect if aspect > 0 else height_cm

    cx = int(Cm(width_cm))
    cy = int(Cm(height_cm))
    # 右边缘与正文右对齐，留 0.10cm 余量，底部与首条分隔线保留清晰留白
    pos_x = int(Cm(printable_width_cm - width_cm - 0.10))
    pos_y = int(Cm(-0.48))

    run = p.add_run()
    run.add_picture(io.BytesIO(img_bytes), width=Emu(cx), height=Emu(cy))

    drawing = run._r.find(qn('w:drawing'))
    inline = drawing.find(qn('wp:inline'))
    graphic = inline.find('{http://schemas.openxmlformats.org/drawingml/2006/main}graphic')
    docPr = inline.find(qn('wp:docPr'))
    cNv = inline.find(qn('wp:cNvGraphicFramePr'))

    anchor_xml = (
        f'<wp:anchor {nsdecls("wp", "a", "pic", "r")} '
        f'distT="0" distB="0" distL="114300" distR="114300" simplePos="0" '
        f'relativeHeight="251659264" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="column"><wp:posOffset>{pos_x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph"><wp:posOffset>{pos_y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:wrapNone/>'
        f'</wp:anchor>'
    )
    anchor = parse_xml(anchor_xml)
    if docPr is not None:
        anchor.append(docPr)
    if cNv is not None:
        anchor.append(cNv)
    if graphic is not None:
        anchor.append(graphic)
    drawing.remove(inline)
    drawing.append(anchor)


def collect_english_warnings(data: Dict[str, Any]) -> List[str]:
    """英文简历检查：提示误混入的全角中文标点。"""
    warns: List[str] = []

    def walk(obj: Any, path: str):
        if isinstance(obj, str):
            m = FULLWIDTH_PUNCT.findall(obj)
            if m:
                warns.append(f'{path}: 检测到中文全角标点 {"".join(sorted(set(m)))} -> "{obj[:36]}"')
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f'{path}[{i}]')
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k in {'lang', 'density'}:
                    continue
                walk(v, f'{path}.{k}' if path else k)

    walk(data, '')
    return warns


def collect_structure_warnings(data: Dict[str, Any]) -> List[str]:
    """检查中文简历的标题规整度：一级标题建议统一 4 字；同段经历内小标题建议统一字数（4 字优先，或统一 6/8 字）。"""
    if str(data.get('lang', 'zh')).lower().startswith('en'):
        return []
    warns: List[str] = []
    for sec in data.get('sections', []):
        title = str(sec.get('title', '')).strip()
        if title and len(title) != 4:
            warns.append(f'一级标题「{title}」为 {len(title)} 字，建议规整为 4 字（如：教育经历 / 实习经历 / 项目经历 / 核心技能）。')
        if sec.get('type') == 'entries':
            for ent in sec.get('entries', []):
                labels = [
                    str(b.get('label', '')).strip().rstrip('：:')
                    for b in ent.get('bullets', [])
                    if isinstance(b, dict) and str(b.get('label', '')).strip()
                ]
                if len(labels) >= 2:
                    lens = {len(lb) for lb in labels}
                    if len(lens) > 1:
                        warns.append(
                            f'「{ent.get("title", "")[:16]}」小标题字数不统一：'
                            + ' / '.join(f'{lb}({len(lb)}字)' for lb in labels)
                            + '，建议同段统一为 4 字（或统一 6/8 字）。'
                        )
        elif sec.get('type') == 'skills':
            labels = [
                str(it.get('label', '')).strip().rstrip('：:')
                for it in sec.get('items', [])
                if isinstance(it, dict) and str(it.get('label', '')).strip()
            ]
            if len(labels) >= 2 and len({len(lb) for lb in labels}) > 1:
                warns.append(
                    '核心技能小标题字数不统一：'
                    + ' / '.join(f'{lb}({len(lb)}字)' for lb in labels)
                    + '，建议统一为 4 字。'
                )
    return warns


PAGE_SIZES = {
    'a4': (21.0, 29.7),
    'letter': (21.59, 27.94),
}


def build_docx(data: Dict[str, Any], out_path: Path, density: str,
               photo_bytes: Optional[bytes], page_size: str = 'a4') -> None:
    cfg = DENSITY_PRESETS[density]
    lang = str(data.get('lang', 'zh')).lower()
    is_en = lang.startswith('en')
    zh_body_font, zh_head_font = resolve_zh_fonts()
    body_ea = 'Times New Roman' if is_en else zh_body_font
    head_ea = 'Times New Roman' if is_en else zh_head_font
    ascii_font = 'Times New Roman'

    pw_cm, ph_cm = PAGE_SIZES[page_size]
    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Cm(pw_cm)
    sec.page_height = Cm(ph_cm)
    sec.top_margin = Cm(cfg['margin_t'])
    sec.bottom_margin = Cm(cfg['margin_b'])
    sec.left_margin = Cm(cfg['margin_lr'])
    sec.right_margin = Cm(cfg['margin_lr'])

    printable_w_cm = pw_cm - 2 * cfg['margin_lr']
    center_tab = Cm(printable_w_cm * 0.48)
    right_tab = Cm(printable_w_cm)

    # 设置默认样式
    normal_style = doc.styles['Normal']
    normal_style.font.name = ascii_font
    normal_style.font.size = Pt(cfg['body_pt'])
    normal_style._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), body_ea)

    # ---- 顶部：姓名 + 可选证件照 + 联系方式 ----
    header = data.get('header', {})
    p_name = doc.add_paragraph()
    p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    configure_spacing(p_name, before=0.0, after=2.5 if photo_bytes else 2.0, line_pt=cfg['name_pt'] + 3.5)
    if photo_bytes is not None:
        add_floating_photo(p_name, photo_bytes, printable_w_cm)
    r_name = p_name.add_run(header.get('name', ''))
    set_run_font(r_name, cfg['name_pt'], bold=True, east_asia=body_ea, ascii_font=ascii_font)

    raw_contacts = header.get('contacts', [])
    if isinstance(raw_contacts, str):
        contact_rows = [[raw_contacts]] if raw_contacts.strip() else []
    elif raw_contacts and all(isinstance(x, list) for x in raw_contacts):
        contact_rows = [
            [str(c).strip() for c in row if str(c).strip()]
            for row in raw_contacts
        ]
        contact_rows = [r for r in contact_rows if r]
    else:
        flat = [str(c).strip() for c in raw_contacts if str(c).strip()]
        contact_rows = [flat] if flat else []

    sep = '  |  '
    # 居中条件：无照片，或双行及以上（双行单行宽度短，居中与上方居中姓名对称且远离右上角照片）
    center_contacts = (photo_bytes is None) or (len(contact_rows) >= 2)
    for r_idx, row_items in enumerate(contact_rows):
        p_contact = doc.add_paragraph()
        p_contact.alignment = WD_ALIGN_PARAGRAPH.CENTER if center_contacts else WD_ALIGN_PARAGRAPH.LEFT
        is_last_row = (r_idx == len(contact_rows) - 1)
        configure_spacing(
            p_contact,
            before=1.0 if r_idx == 0 else 0.5,
            after=(3.0 if photo_bytes else 2.0) if is_last_row else 1.0,
            line_pt=cfg['contact_pt'] + 3.5,
        )
        for c_idx, item in enumerate(row_items):
            if c_idx > 0:
                r_sep = p_contact.add_run(sep)
                set_run_font(r_sep, cfg['contact_pt'], east_asia=body_ea, ascii_font=ascii_font)
            # 支持 "个人网站：example.com" / "Portfolio: https://..." / 裸域名 "example.com" 自动生成可点击超链接
            m_kv = re.match(r'^([^：:]{1,12}[：:]\s*)(\S+)$', item)
            if m_kv and extract_clickable_url(m_kv.group(2)):
                r_lbl = p_contact.add_run(m_kv.group(1))
                set_run_font(r_lbl, cfg['contact_pt'], east_asia=body_ea, ascii_font=ascii_font)
                add_hyperlink_run(
                    p_contact, m_kv.group(2), extract_clickable_url(m_kv.group(2)),
                    cfg['contact_pt'], east_asia=body_ea, ascii_font=ascii_font,
                )
            elif extract_clickable_url(item):
                add_hyperlink_run(
                    p_contact, item, extract_clickable_url(item),
                    cfg['contact_pt'], east_asia=body_ea, ascii_font=ascii_font,
                )
            else:
                add_markdown_runs(p_contact, item, cfg['contact_pt'], east_asia=body_ea, ascii_font=ascii_font)

    # 仅在有证件照且联系方式只有 1 行时补一个极小垫片，避免照片压到首个分节线；双行联系方式已自然撑开高度
    if photo_bytes is not None and len(contact_rows) <= 1:
        p_pad = doc.add_paragraph()
        configure_spacing(p_pad, before=0.0, after=0.0, line_pt=7.0)

    # ---- 各内容分节 ----
    sections_data = data.get('sections', [])
    for s_idx, sec_obj in enumerate(sections_data):
        title = sec_obj.get('title', '')
        stype = sec_obj.get('type', 'entries')

        p_sec = doc.add_paragraph()
        configure_spacing(
            p_sec,
            before=cfg['sec_before'] if s_idx > 0 else 2.5,
            after=cfg['sec_after'],
            line_pt=cfg['sec_pt'] + 3.5,
        )
        add_bottom_border(p_sec, sz=6, color='000000')
        r_sec = p_sec.add_run(title)
        set_run_font(r_sec, cfg['sec_pt'], bold=True, east_asia=body_ea, ascii_font=ascii_font)

        if stype == 'education':
            for row in sec_obj.get('schools', []):
                p = doc.add_paragraph()
                configure_spacing(p, before=0.0, after=cfg['item_after'], line_pt=cfg['line_pt'])
                p.paragraph_format.tab_stops.add_tab_stop(center_tab, WD_TAB_ALIGNMENT.CENTER)
                p.paragraph_format.tab_stops.add_tab_stop(right_tab, WD_TAB_ALIGNMENT.RIGHT)

                r1 = p.add_run(row.get('school', ''))
                set_run_font(r1, cfg['body_pt'], bold=True, east_asia=head_ea, ascii_font=ascii_font)
                p.add_run('\t')
                r2 = p.add_run(row.get('degree', ''))
                set_run_font(r2, cfg['body_pt'], bold=True, east_asia=head_ea, ascii_font=ascii_font)
                p.add_run('\t')
                r3 = p.add_run(row.get('date', ''))
                set_run_font(r3, cfg['body_pt'], bold=True, east_asia=head_ea, ascii_font=ascii_font)

            details = sec_obj.get('details', [])
            for d_i, det in enumerate(details):
                p = doc.add_paragraph()
                if not is_en:
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                configure_spacing(
                    p, before=0.0,
                    after=cfg['item_after'] if d_i < len(details) - 1 else 0.5,
                    line_pt=cfg['line_pt'],
                )
                label = det.get('label', '')
                text = det.get('text', '')
                if label:
                    sep = ': ' if is_en and not label.endswith((':', '：')) else ('：' if not is_en and not label.endswith((':', '：')) else '')
                    rl = p.add_run(label + sep)
                    set_run_font(rl, cfg['body_pt'], bold=True, east_asia=body_ea, ascii_font=ascii_font)
                add_markdown_runs(p, text, cfg['body_pt'], east_asia=body_ea, ascii_font=ascii_font)

        elif stype == 'entries':
            entries = sec_obj.get('entries', [])
            for e_i, ent in enumerate(entries):
                # 第一行：公司/项目名（左） + 时间（右）
                p1 = doc.add_paragraph()
                configure_spacing(
                    p1,
                    before=cfg['entry_before'] if e_i > 0 else 0.0,
                    after=cfg['item_after'] * 0.4,
                    line_pt=cfg['line_pt'],
                )
                p1.paragraph_format.tab_stops.add_tab_stop(right_tab, WD_TAB_ALIGNMENT.RIGHT)
                rt1 = p1.add_run(ent.get('title', ''))
                set_run_font(rt1, cfg['body_pt'], bold=True, east_asia=head_ea, ascii_font=ascii_font)
                if ent.get('date'):
                    p1.add_run('\t')
                    rd1 = p1.add_run(ent.get('date', ''))
                    set_run_font(rd1, cfg['body_pt'], bold=True, east_asia=head_ea, ascii_font=ascii_font)

                # 第二行：角色/职位（左） + 地点/链接（右）
                role = ent.get('role', '')
                meta = ent.get('meta', '') or ent.get('location', '')
                if role or meta:
                    p2 = doc.add_paragraph()
                    configure_spacing(p2, before=0.0, after=cfg['item_after'] * 0.6, line_pt=cfg['line_pt'])
                    p2.paragraph_format.tab_stops.add_tab_stop(right_tab, WD_TAB_ALIGNMENT.RIGHT)
                    rr = p2.add_run(role)
                    set_run_font(rr, cfg['body_pt'], bold=False, italic=is_en,
                                 east_asia=head_ea, ascii_font=ascii_font)
                    if meta:
                        p2.add_run('\t')
                        url = extract_clickable_url(meta)
                        if url:
                            add_hyperlink_run(
                                p2, meta, url, cfg['body_pt'],
                                bold=not is_en, italic=is_en,
                                east_asia=head_ea, ascii_font=ascii_font,
                            )
                        else:
                            rm = p2.add_run(meta)
                            set_run_font(rm, cfg['body_pt'], bold=not is_en, italic=is_en,
                                         east_asia=head_ea, ascii_font=ascii_font)

                # 正文 bullets（中文两端对齐；不同段经历之间通过 entry_gap 拉开清晰呼吸感）
                bullets = ent.get('bullets', [])
                for b_i, b in enumerate(bullets):
                    is_last = (b_i == len(bullets) - 1) and (e_i < len(entries) - 1)
                    pb = doc.add_paragraph()
                    if not is_en:
                        pb.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    configure_spacing(
                        pb,
                        before=0.0,
                        after=cfg['entry_gap'] if is_last else cfg['item_after'],
                        line_pt=cfg['line_pt'],
                    )
                    if is_en:
                        pb.paragraph_format.left_indent = Cm(0.35)
                        pb.paragraph_format.first_line_indent = Cm(-0.22)
                        r_dot = pb.add_run('• ')
                        set_run_font(r_dot, cfg['body_pt'], bold=False, east_asia=body_ea, ascii_font=ascii_font)

                    if isinstance(b, dict):
                        label = b.get('label', '')
                        text = b.get('text', '')
                        if label:
                            sep = ': ' if is_en and not label.endswith((':', '：')) else ('：' if not is_en and not label.endswith((':', '：')) else '')
                            rl = pb.add_run(label + sep)
                            set_run_font(rl, cfg['body_pt'], bold=True, east_asia=body_ea, ascii_font=ascii_font)
                        add_markdown_runs(pb, text, cfg['body_pt'], east_asia=body_ea, ascii_font=ascii_font)
                    else:
                        add_markdown_runs(pb, str(b), cfg['body_pt'], east_asia=body_ea, ascii_font=ascii_font)

        elif stype == 'skills':
            items = sec_obj.get('items', [])
            for k_i, item in enumerate(items):
                pk = doc.add_paragraph()
                if not is_en:
                    pk.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                configure_spacing(
                    pk,
                    before=0.0,
                    after=cfg['item_after'] * 1.2 if k_i < len(items) - 1 else 0.0,
                    line_pt=cfg['line_pt'],
                )
                if isinstance(item, dict):
                    label = item.get('label', '')
                    text = item.get('text', '')
                    if label:
                        sep = ': ' if is_en and not label.endswith((':', '：')) else ('：' if not is_en and not label.endswith((':', '：')) else '')
                        rl = pk.add_run(label + sep)
                        set_run_font(rl, cfg['body_pt'], bold=True, east_asia=body_ea, ascii_font=ascii_font)
                    add_markdown_runs(pk, text, cfg['body_pt'], east_asia=body_ea, ascii_font=ascii_font)
                else:
                    add_markdown_runs(pk, str(item), cfg['body_pt'], east_asia=body_ea, ascii_font=ascii_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


def convert_to_pdf(docx_path: Path) -> Optional[Path]:
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if not soffice:
        print('警告：未找到 LibreOffice (soffice)，跳过 PDF 转换。', file=sys.stderr)
        return None
    res = subprocess.run(
        [soffice, '--headless', '--convert-to', 'pdf', '--outdir', str(docx_path.parent), str(docx_path)],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        print(f'LibreOffice 转换失败：{res.stderr}', file=sys.stderr)
        return None
    pdf_path = docx_path.with_suffix('.pdf')
    return pdf_path if pdf_path.exists() else None


def inspect_pdf_and_render_png(
    pdf_path: Path, png_dir: Optional[Path],
    printable_w_pt: Optional[float] = None,
) -> Tuple[int, Optional[float], List[Path], List[str]]:
    """返回 (页数, 第1页纵向填充率%, 生成的 PNG 路径列表, 排版半行/孤行提醒列表)。"""
    pages = 0
    fill_ratio: Optional[float] = None
    pngs: List[Path] = []
    layout_warns: List[str] = []

    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf_path))
        pages = len(doc)
        if pages > 0:
            p0 = doc[0]
            h = p0.rect.height
            blocks = p0.get_text('blocks')
            max_y = max((b[3] for b in blocks if b[4].strip()), default=0.0)
            fill_ratio = round(max_y / h * 100.0, 1) if h > 0 else None

            # 检测多行正文 bullet 的末行饱满度（拦截难看的半行/孤行尾巴，辅助倒金字塔调优）
            if printable_w_pt and printable_w_pt > 100:
                left_x = (p0.rect.width - printable_w_pt) / 2.0
                # 提取正文行（跳过顶部姓名联系方式），按行首含“：”或块边界切分段落
                raw_lines = []
                for b in p0.get_text('dict')['blocks']:
                    if 'lines' not in b:
                        continue
                    for ln in b['lines']:
                        txt = ''.join(s['text'] for s in ln['spans']).strip()
                        if not txt:
                            continue
                        x0, y0, x1, y1 = ln['bbox']
                        sz = ln['spans'][0]['size'] if ln['spans'] else 10.0
                        if y0 < 80:  # 顶部姓名与联系方式
                            continue
                        raw_lines.append((y0, x0, x1, sz, txt))
                raw_lines.sort(key=lambda r: (round(r[0], 1), r[1]))
                # 合并同一 y 坐标上的多段（如 Tab 分列的公司+日期）
                merged = []
                for r in raw_lines:
                    if merged and abs(r[0] - merged[-1][0]) < 2.2:
                        py, px0, px1, psz, ptxt = merged[-1]
                        merged[-1] = (py, min(px0, r[1]), max(px1, r[2]), psz, ptxt + '\t' + r[4])
                    else:
                        merged.append(r)

                # 按正文段聚合（以 `xxx：` 或 `• ` 开头且不含 Tab 分列）
                paras: List[List[Tuple[float, float, float, float, str]]] = []
                for r in merged:
                    y0, x0, x1, sz, txt = r
                    if '\t' in txt or sz >= 11.2 or abs(x0 - left_x) > 25:
                        if paras and paras[-1]:
                            paras.append([])
                        continue
                    starts_bullet = bool(re.match(r'^(?:•\s*|[\u4e00-\u9fffA-Za-z0-9/·+]{2,14}[：:])', txt))
                    if starts_bullet or not paras or not paras[-1]:
                        paras.append([r])
                    else:
                        # 仅当与上一行间距接近正文行距才归入同一 bullet
                        prev_y = paras[-1][-1][0]
                        if y0 - prev_y <= 17.5:
                            paras[-1].append(r)
                        else:
                            paras.append([r])

                for para in paras:
                    if len(para) >= 2:
                        last_x0, last_x1, last_txt = para[-1][1], para[-1][2], para[-1][4]
                        pct = (last_x1 - last_x0) / printable_w_pt * 100.0
                        head_preview = para[0][4][:14]
                        if pct < 58.0:
                            sev = '孤行' if pct < 32.0 else '半行'
                            layout_warns.append(
                                f'[{sev} {pct:.0f}%] {head_preview}… 末行偏短 -> "{last_txt[:28]}"'
                            )

        if png_dir is not None:
            png_dir.mkdir(parents=True, exist_ok=True)
            for idx, page in enumerate(doc, 1):
                pix = page.get_pixmap(dpi=150)
                out_png = png_dir / f'{pdf_path.stem}-p{idx}.png'
                pix.save(str(out_png))
                pngs.append(out_png)
        return pages, fill_ratio, pngs, layout_warns
    except ImportError:
        pass

    pdftoppm = shutil.which('pdftoppm')
    if pdftoppm and png_dir is not None:
        png_dir.mkdir(parents=True, exist_ok=True)
        prefix = png_dir / pdf_path.stem
        subprocess.run([pdftoppm, '-png', '-r', '150', str(pdf_path), str(prefix)], check=False)
        pngs = sorted(png_dir.glob(f'{pdf_path.stem}-*.png'))
        pages = len(pngs)
    return pages, fill_ratio, pngs, layout_warns


def main():
    ap = argparse.ArgumentParser(description='结构化简历 JSON → 单页 .docx + .pdf + 视觉自检工具')
    ap.add_argument('input_json', type=Path, help='简历内容 JSON 文件')
    ap.add_argument('-o', '--output', type=Path, required=True, help='输出 .docx 路径')
    ap.add_argument('--template', type=Path, default=None, help='用于提取证件照的母版 .docx')
    ap.add_argument('--photo', type=Path, default=None, help='显式指定证件照图片路径')
    ap.add_argument('--no-photo', action='store_true', help='不插入证件照（英文简历默认不插）')
    ap.add_argument('--density', choices=list(DENSITY_PRESETS.keys()), default=None, help='排版松紧度')
    ap.add_argument('--page-size', choices=list(PAGE_SIZES.keys()), default='a4', help='纸张尺寸（默认 a4，海外岗可选 letter）')
    ap.add_argument('--no-pdf', action='store_true', help='不生成 PDF')
    ap.add_argument('--no-png', action='store_true', help='不生成 PNG 预览')
    ap.add_argument('--png-dir', type=Path, default=None, help='PNG 预览输出目录')
    ap.add_argument('--min-fill', type=float, default=95.0, help='单页最小纵向填充率阈值（默认 95.0%%，低于该值触发留白提醒）')
    ap.add_argument('--allow-multipage', action='store_true', help='允许超过 1 页')
    args = ap.parse_args()

    data = json.loads(args.input_json.read_text(encoding='utf-8'))
    lang = str(data.get('lang', 'zh')).lower()
    is_en = lang.startswith('en')
    density = args.density or data.get('density', 'normal')
    if density not in DENSITY_PRESETS:
        print(f'无效 density: {density}', file=sys.stderr)
        sys.exit(2)

    if is_en:
        for w in collect_english_warnings(data):
            print(f'[EN 标点提醒] {w}', file=sys.stderr)
    else:
        for w in collect_structure_warnings(data):
            print(f'[标题规整提醒] {w}', file=sys.stderr)

    # 决定证件照：显式 --no-photo 或 英文简历默认无照（除非显式 --photo）
    photo_bytes: Optional[bytes] = None
    if not args.no_photo:
        if args.photo and args.photo.exists():
            photo_bytes = args.photo.read_bytes()
        elif not is_en and args.template and args.template.exists():
            extracted = extract_photo_from_docx(args.template)
            if extracted:
                photo_bytes = extracted[0]

    build_docx(data, args.output, density, photo_bytes, page_size=args.page_size)
    print(f'DOCX: {args.output} (lang={lang}, page={args.page_size}, density={density}, photo={"yes" if photo_bytes else "no"})')

    if args.no_pdf:
        return

    pdf_path = convert_to_pdf(args.output)
    if not pdf_path:
        return

    cfg = DENSITY_PRESETS[density]
    pw_cm, _ = PAGE_SIZES[args.page_size]
    printable_w_pt = (pw_cm - 2 * cfg['margin_lr']) / 2.54 * 72.0

    png_dir = None if args.no_png else (args.png_dir or (args.output.parent / '_preview'))
    pages, fill_ratio, pngs, layout_warns = inspect_pdf_and_render_png(pdf_path, png_dir, printable_w_pt=printable_w_pt)
    print(f'PDF:  {pdf_path}')
    fill_str = f'{fill_ratio}%' if fill_ratio is not None else '未知'
    print(f'检查：共 {pages} 页｜第 1 页纵向填充率 {fill_str}')
    for lw in layout_warns:
        print(f'⚠️ 版面质感提醒：{lw}')
    for p in pngs:
        print(f'PNG:  {p}')

    if pages > 1:
        print('⚠️ 溢出提醒：超过 1 页！请精简字数或改用 --density compact / tight 重跑。', file=sys.stderr)
        if not args.allow_multipage:
            sys.exit(1)
    elif fill_ratio is not None and fill_ratio < args.min_fill:
        print(
            f'⚠️ 留白提醒：页面纵向填充率偏低（{fill_ratio}% < {args.min_fill:.1f}%），底部有明显留白；'
            '请优先从素材库补充高相关经历/项目模块或扩展一手可证成果细节，尽量将单页自然写满至 ≥'
            f'{args.min_fill:.0f}%（其次再考虑调整 density）。'
        )
    elif fill_ratio is not None and fill_ratio > 97.4:
        print('ℹ️ 紧凑提示：底部余量极紧（>97.4%），建议肉眼检查 PNG 确认 Word 打开不换页。')


if __name__ == '__main__':
    main()
