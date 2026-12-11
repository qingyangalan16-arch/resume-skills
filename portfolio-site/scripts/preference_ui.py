#!/usr/bin/env python3
"""Interactive Design Preference Studio & Live Mini-Portfolio Preview server.

Zero-dependency (Python 3.9+ stdlib only) local HTTP studio that lets a candidate
explore AI-tailored design proposals, fine-tune custom design tokens (palette,
typography, layout, surface style, density, radius), test interactive effects
live, configure modules/assets/language/privacy boundaries, and confirm their
preferences back to ``<work_dir>/preferences.json``.

Usage:
    python3 preference_ui.py <work_dir>
    python3 preference_ui.py <work_dir> --daemon [--no-browser] [--port 5150]
    python3 preference_ui.py <work_dir> --wait-only [--wait-timeout 600]
    python3 preference_ui.py <work_dir> --shutdown
    python3 preference_ui.py <work_dir> --export-html /tmp/preferences-studio.html
"""
from __future__ import annotations

import argparse
import atexit
import base64
import binascii
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_PORT = 5150
PUBLIC_HOST = '127.0.0.1'
LOCK_FILE_NAME = '.preference_ui.lock'
PROPOSALS_FILE_NAME = 'proposals.json'
PREFERENCES_FILE_NAME = 'preferences.json'
MAX_BODY_BYTES = 256 * 1024
MAX_UPLOAD_BODY_BYTES = 12 * 1024 * 1024
MAX_DECODED_IMAGE_BYTES = 8 * 1024 * 1024
WAIT_TIMEOUT_DEFAULT = 600
IDLE_TIMEOUT_DEFAULT = 900

UPLOAD_SLOTS = ('portrait', 'gallery', 'logos')
MIME_TO_EXT = {
    'image/png': '.png',
    'image/jpeg': '.jpg',
    'image/jpg': '.jpg',
    'image/webp': '.webp',
    'image/gif': '.gif',
    'image/svg+xml': '.svg',
}
EXT_TO_MIME = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
    '.svg': 'image/svg+xml',
}
DATA_URL_RE = re.compile(r'^data:(image/[a-zA-Z0-9+.-]+);base64,([A-Za-z0-9+/=\s]+)$')
UNSAFE_SVG_RE = re.compile(r'<\s*script\b|javascript\s*:|\bon[a-z]+\s*=', re.I)

VALID_THEMES = (
    'editorial-warm',
    'editorial-sage',
    'studio-noir',
    'swiss-bento',
    'playful-zine',
)
VALID_TYPOGRAPHIES = ('editorial-serif', 'swiss-sans', 'mono-tech', 'zine-display')
VALID_LAYOUTS = ('editorial', 'bento', 'zine', 'minimal')
VALID_SURFACES = ('minimal', 'elevated', 'bordered', 'brutalist')
VALID_DENSITIES = ('compact', 'balanced', 'airy')
VALID_EFFECTS = (
    'slot-machine',
    'pull-lamp',
    'custom-cursor',
    'stamp',
    'polaroid-gallery',
    'scroll-progress',
    'card-tilt',
    'magnetic-buttons',
    'typewriter-headline',
    'confetti-contact',
)
VALID_LANG_MODES = ('bilingual', 'zh-only', 'en-only')
VALID_DEFAULT_LANGS = ('zh', 'en')
VALID_BUILD_MODES = ('renderer', 'bespoke')
PALETTE_KEYS = ('background', 'surface', 'text', 'accent', 'accent_secondary', 'muted')
MODULE_KEYS = ('about', 'experience', 'skills', 'projects', 'ai_qa', 'gallery', 'contact')
ASSET_KEYS = ('use_portrait', 'auto_fetch_logos', 'use_gallery')

HEX_COLOR_RE = re.compile(r'^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$')
ALLOWED_HOSTS = {PUBLIC_HOST, 'localhost', '::1', '[::1]'}
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

PRESETS: Dict[str, Dict[str, Any]] = {
    'editorial-warm': {
        'id': 'editorial-warm',
        'label': {'zh': '暖纸杂志', 'en': 'Editorial Warm'},
        'theme_base': 'editorial-warm',
        'design_tokens': {
            'palette': {
                'background': '#f5f1e9',
                'surface': '#faf7f1',
                'text': '#29202d',
                'accent': '#b7432b',
                'accent_secondary': '#d97757',
                'muted': '#716771',
            },
            'typography': 'editorial-serif',
            'radius': 4,
            'surface_style': 'bordered',
            'density': 'balanced',
            'layout': 'editorial',
        },
        'effects': ['pull-lamp', 'slot-machine'],
    },
    'editorial-sage': {
        'id': 'editorial-sage',
        'label': {'zh': '鼠尾草极简', 'en': 'Editorial Sage'},
        'theme_base': 'editorial-sage',
        'design_tokens': {
            'palette': {
                'background': '#fafaf9',
                'surface': '#fdfdfb',
                'text': '#242624',
                'accent': '#526546',
                'accent_secondary': '#849b74',
                'muted': '#62665e',
            },
            'typography': 'editorial-serif',
            'radius': 12,
            'surface_style': 'minimal',
            'density': 'airy',
            'layout': 'editorial',
        },
        'effects': ['pull-lamp'],
    },
    'studio-noir': {
        'id': 'studio-noir',
        'label': {'zh': '暗房美术馆', 'en': 'Studio Noir'},
        'theme_base': 'studio-noir',
        'design_tokens': {
            'palette': {
                'background': '#0e0f12',
                'surface': '#17191f',
                'text': '#f3efe6',
                'accent': '#e2a857',
                'accent_secondary': '#94a3b8',
                'muted': '#a29d93',
            },
            'typography': 'editorial-serif',
            'radius': 2,
            'surface_style': 'bordered',
            'density': 'balanced',
            'layout': 'minimal',
        },
        'effects': ['pull-lamp', 'custom-cursor'],
    },
    'swiss-bento': {
        'id': 'swiss-bento',
        'label': {'zh': '瑞士网格 Bento', 'en': 'Swiss Bento'},
        'theme_base': 'swiss-bento',
        'design_tokens': {
            'palette': {
                'background': '#f4f5f7',
                'surface': '#ffffff',
                'text': '#111318',
                'accent': '#1d4ed8',
                'accent_secondary': '#0ea5e9',
                'muted': '#525866',
            },
            'typography': 'swiss-sans',
            'radius': 16,
            'surface_style': 'elevated',
            'density': 'balanced',
            'layout': 'bento',
        },
        'effects': ['slot-machine', 'custom-cursor'],
    },
    'playful-zine': {
        'id': 'playful-zine',
        'label': {'zh': '独立 Zine 拼贴', 'en': 'Playful Zine'},
        'theme_base': 'playful-zine',
        'design_tokens': {
            'palette': {
                'background': '#fffaf0',
                'surface': '#ffffff',
                'text': '#1c1917',
                'accent': '#ff4d4f',
                'accent_secondary': '#2563eb',
                'muted': '#57534e',
            },
            'typography': 'zine-display',
            'radius': 10,
            'surface_style': 'brutalist',
            'density': 'balanced',
            'layout': 'zine',
        },
        'effects': ['stamp', 'slot-machine'],
    },
}

DEFAULT_PROPOSALS_DATA: Dict[str, Any] = {
    'lang': 'zh',
    'candidate': {
        'name': {'zh': '林明', 'en': 'Lin Ming'},
        'role': {'zh': '运营产品 · 商业数据分析', 'en': 'Operations Product & Analytics'},
        'headline': {
            'zh': '把一线痛点拆成可验证的工具',
            'en': 'Turning frontline friction into verifiable tools',
        },
        'stats': [
            {'value': '3+', 'label': {'zh': '代表开源项目', 'en': 'Open Projects'}},
            {'value': '300+', 'label': {'zh': '工作坊人次', 'en': 'Workshop Reach'}},
            {'value': '3.72', 'label': {'zh': '专业绩点', 'en': 'Major GPA'}},
        ],
        'orgs': ['星云咖啡', '青岚科技', '某理工大学'],
    },
    'detected_assets': {
        'has_portrait': False,
        'has_gallery': False,
        'suggested_redact_terms': ['内部代号北极星'],
    },
    'proposals': [
        {
            'id': 'proposal-swiss-bento',
            'name': {'zh': '清晰结构 · 瑞士 Bento 工程风', 'en': 'Structured Swiss Bento'},
            'tagline': {
                'zh': '模块化信息卡片 + 理性国际蓝，突出数据拆解与原型落地能力',
                'en': 'Modular Bento grid with crisp cobalt accents highlighting analytical rigor.',
            },
            'theme_base': 'swiss-bento',
            'design_tokens': PRESETS['swiss-bento']['design_tokens'],
            'effects': ['slot-machine', 'custom-cursor'],
            'rationale': {
                'zh': '适合产品经理、商业分析与技术交叉背景，信息密度清晰、HR 10 秒即可扫读核心亮点。',
                'en': 'Great for product & analytics profiles where scannable KPIs and structured proof matter.',
            },
        },
        {
            'id': 'proposal-editorial-warm',
            'name': {'zh': '叙事质感 · 暖纸编辑部风', 'en': 'Warm Editorial Storytelling'},
            'tagline': {
                'zh': '米白暖纸与朱砂红点缀，强调“从观察到工具”的思考脉络',
                'en': 'Warm paper tones and serif headings that foreground narrative clarity.',
            },
            'theme_base': 'editorial-warm',
            'design_tokens': PRESETS['editorial-warm']['design_tokens'],
            'effects': ['pull-lamp', 'slot-machine'],
            'rationale': {
                'zh': '弱化冰冷模板感，通过杂志排版节奏把实习观察与独立项目串成连贯个人叙事。',
                'en': 'Replaces cookie-cutter templates with an editorial reading flow and warm personality.',
            },
        },
        {
            'id': 'proposal-studio-noir',
            'name': {'zh': '深邃极简 · 暗房画廊风', 'en': 'Studio Noir Gallery'},
            'tagline': {
                'zh': '深炭画布 + 琥珀金细线框，兼具技术极客感与高级作品集气场',
                'en': 'Deep charcoal canvas with amber accents for focused, high-contrast storytelling.',
            },
            'theme_base': 'studio-noir',
            'design_tokens': PRESETS['studio-noir']['design_tokens'],
            'effects': ['pull-lamp', 'custom-cursor'],
            'rationale': {
                'zh': '适合偏重独立开发、数据工程或夜间阅读偏好的候选人，聚光反白卡片极具记忆点。',
                'en': 'Ideal for technical builders seeking high contrast and memorable spotlight cards.',
            },
        },
    ],
}


# ---------------------------------------------------------------- helpers

def normalize_hex_color(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not HEX_COLOR_RE.match(s):
        return None
    if len(s) == 4:
        return '#' + ''.join(ch * 2 for ch in s[1:]).lower()
    return s.lower()


def json_sha256(data: Any) -> str:
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def validate_port(port: int, allow_zero: bool = False) -> int:
    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError('port must be an integer')
    if allow_zero and port == 0:
        return 0
    if not 1 <= port <= 65535:
        raise ValueError(f'port must be between 1 and 65535: {port}')
    return port


def find_free_port(preferred: int = DEFAULT_PORT, host: str = PUBLIC_HOST, span: int = 50) -> int:
    preferred = validate_port(preferred)
    last_port = min(preferred + span - 1, 65535)
    for port in range(preferred, last_port + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f'No free TCP port on {host} in {preferred}..{last_port}')


def process_alive(pid: object) -> bool:
    try:
        pid_int = int(pid)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if pid_int <= 0:
        return False
    if os.name == 'nt':
        import ctypes
        import ctypes.wintypes

        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        handle = kernel32.OpenProcess(0x1000 | 0x00100000, False, pid_int)
        if not handle:
            return ctypes.get_last_error() == 5
        try:
            res = kernel32.WaitForSingleObject(handle, 0)
            return res == 0x00000102
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid_int, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def read_lock(lock_file: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(lock_file.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def lock_pid(lock: Optional[Dict[str, Any]]) -> int:
    if not lock:
        return 0
    raw_pid = lock.get('pid', 0)
    if isinstance(raw_pid, bool):
        return 0
    if isinstance(raw_pid, int):
        return raw_pid if raw_pid > 0 else 0
    if isinstance(raw_pid, str) and raw_pid.strip().isdigit():
        return int(raw_pid.strip())
    return 0


def claim_lock(lock_file: Path, port: int) -> Optional[Dict[str, Any]]:
    existing = read_lock(lock_file)
    if existing and process_alive(lock_pid(existing)):
        return existing
    write_json_atomic(lock_file, {'pid': os.getpid(), 'port': port})
    return None


def release_lock(lock_file: Path) -> None:
    try:
        current = read_lock(lock_file)
        if lock_pid(current) == os.getpid():
            lock_file.unlink(missing_ok=True)
    except OSError:
        pass


def clear_lock(lock_file: Path) -> None:
    try:
        lock_file.unlink(missing_ok=True)
    except OSError:
        pass


def open_browser(url: str) -> bool:
    try:
        if 'microsoft' in platform.release().lower() and not os.environ.get('BROWSER'):
            ps = shutil.which('powershell.exe') or '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
            if os.access(ps, os.X_OK):
                subprocess.Popen([ps, '-NoProfile', '-Command', f'Start-Process "{url}"'])
                return True
        return bool(webbrowser.open(url))
    except Exception:
        return False


def popen_detached(args: List[str]) -> subprocess.Popen:
    kwargs: Dict[str, Any] = {
        'stdin': subprocess.DEVNULL,
        'stdout': subprocess.DEVNULL,
        'stderr': subprocess.DEVNULL,
    }
    if os.name != 'nt':
        return subprocess.Popen(args, start_new_session=True, **kwargs)
    base_flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    breakaway = getattr(subprocess, 'CREATE_BREAKAWAY_FROM_JOB', 0x01000000)
    try:
        return subprocess.Popen(args, creationflags=base_flags | breakaway, **kwargs)
    except OSError:
        return subprocess.Popen(args, creationflags=base_flags, **kwargs)


def load_proposals_bundle(work_dir: Path) -> Tuple[Dict[str, Any], bool, str]:
    proposals_path = work_dir / PROPOSALS_FILE_NAME
    has_file = proposals_path.is_file()
    if has_file:
        try:
            raw = json.loads(proposals_path.read_text(encoding='utf-8-sig'))
            if not isinstance(raw, dict):
                raise ValueError('proposals.json must be a JSON object')
        except Exception as exc:
            raise ValueError(f'Invalid {proposals_path}: {exc}') from exc
    else:
        raw = json.loads(json.dumps(DEFAULT_PROPOSALS_DATA))

    data = normalize_proposals(raw)
    return data, has_file, json_sha256(data)


def normalize_proposals(raw: Dict[str, Any]) -> Dict[str, Any]:
    lang = raw.get('lang') if raw.get('lang') in VALID_DEFAULT_LANGS else 'zh'
    candidate_in = raw.get('candidate') if isinstance(raw.get('candidate'), dict) else {}
    def_cand = DEFAULT_PROPOSALS_DATA['candidate']
    candidate = {
        'name': candidate_in.get('name') or def_cand['name'],
        'role': candidate_in.get('role') or def_cand['role'],
        'headline': candidate_in.get('headline') or def_cand['headline'],
        'stats': candidate_in.get('stats') if isinstance(candidate_in.get('stats'), list) else def_cand['stats'],
        'orgs': candidate_in.get('orgs') if isinstance(candidate_in.get('orgs'), list) else def_cand['orgs'],
    }
    det_in = raw.get('detected_assets') if isinstance(raw.get('detected_assets'), dict) else {}
    detected_assets = {
        'has_portrait': bool(det_in.get('has_portrait', False)),
        'has_gallery': bool(det_in.get('has_gallery', False)),
        'suggested_redact_terms': [
            str(t).strip()
            for t in (det_in.get('suggested_redact_terms') or [])
            if isinstance(t, str) and str(t).strip()
        ],
    }
    raw_props = raw.get('proposals') if isinstance(raw.get('proposals'), list) else []
    proposals: List[Dict[str, Any]] = []
    for idx, p in enumerate(raw_props):
        if not isinstance(p, dict):
            continue
        t_base = p.get('theme_base') if p.get('theme_base') in VALID_THEMES else 'swiss-bento'
        preset_tokens = PRESETS[t_base]['design_tokens']
        dt_in = p.get('design_tokens') if isinstance(p.get('design_tokens'), dict) else {}
        pal_in = dt_in.get('palette') if isinstance(dt_in.get('palette'), dict) else {}
        palette = {}
        for key in PALETTE_KEYS:
            palette[key] = normalize_hex_color(pal_in.get(key)) or preset_tokens['palette'][key]
        try:
            radius_val = int(round(float(dt_in.get('radius', preset_tokens['radius']))))
        except (TypeError, ValueError):
            radius_val = preset_tokens['radius']
        radius_val = max(0, min(28, radius_val))
        design_tokens = {
            'palette': palette,
            'typography': dt_in.get('typography') if dt_in.get('typography') in VALID_TYPOGRAPHIES else preset_tokens['typography'],
            'radius': radius_val,
            'surface_style': dt_in.get('surface_style') if dt_in.get('surface_style') in VALID_SURFACES else preset_tokens['surface_style'],
            'density': dt_in.get('density') if dt_in.get('density') in VALID_DENSITIES else preset_tokens['density'],
            'layout': dt_in.get('layout') if dt_in.get('layout') in VALID_LAYOUTS else preset_tokens['layout'],
        }
        effects_in = p.get('effects') if isinstance(p.get('effects'), list) else []
        effects = []
        for eff in effects_in:
            e = str(eff).strip().lower()
            if e in VALID_EFFECTS and e not in effects:
                effects.append(e)
        proposals.append({
            'id': str(p.get('id') or f'proposal-{idx + 1}').strip(),
            'name': p.get('name') or f'Direction {idx + 1}',
            'tagline': p.get('tagline') or '',
            'theme_base': t_base,
            'design_tokens': design_tokens,
            'effects': effects,
            'rationale': p.get('rationale') or '',
        })
    if not proposals:
        proposals = json.loads(json.dumps(DEFAULT_PROPOSALS_DATA['proposals']))

    return {
        'lang': lang,
        'candidate': candidate,
        'detected_assets': detected_assets,
        'proposals': proposals,
    }


def validate_preferences_payload(payload: Any, proposals_sha256: str) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError('Payload must be a JSON object')

    selected_id = str(payload.get('selected_proposal_id') or 'custom').strip()[:120] or 'custom'
    theme_base = payload.get('theme_base')
    if theme_base not in VALID_THEMES:
        raise ValueError(f'theme_base must be one of {VALID_THEMES}')

    dt = payload.get('design_tokens')
    if not isinstance(dt, dict):
        raise ValueError('design_tokens must be an object')

    pal = dt.get('palette')
    if not isinstance(pal, dict):
        raise ValueError('design_tokens.palette must be an object')
    norm_palette: Dict[str, str] = {}
    for key in PALETTE_KEYS:
        norm_hex = normalize_hex_color(pal.get(key))
        if not norm_hex:
            raise ValueError(f'design_tokens.palette.{key} must be a valid hex color (#RGB or #RRGGBB)')
        norm_palette[key] = norm_hex

    typography = dt.get('typography')
    if typography not in VALID_TYPOGRAPHIES:
        raise ValueError(f'design_tokens.typography must be one of {VALID_TYPOGRAPHIES}')

    raw_radius = dt.get('radius')
    if isinstance(raw_radius, bool) or not isinstance(raw_radius, (int, float)):
        raise ValueError('design_tokens.radius must be a number between 0 and 28')
    radius = int(round(float(raw_radius)))
    if not 0 <= radius <= 28:
        raise ValueError('design_tokens.radius must be between 0 and 28')

    surface_style = dt.get('surface_style')
    if surface_style not in VALID_SURFACES:
        raise ValueError(f'design_tokens.surface_style must be one of {VALID_SURFACES}')

    density = dt.get('density')
    if density not in VALID_DENSITIES:
        raise ValueError(f'design_tokens.density must be one of {VALID_DENSITIES}')

    layout = dt.get('layout')
    if layout not in VALID_LAYOUTS:
        raise ValueError(f'design_tokens.layout must be one of {VALID_LAYOUTS}')

    raw_effects = payload.get('effects', [])
    if not isinstance(raw_effects, list):
        raise ValueError('effects must be an array')
    effects: List[str] = []
    for item in raw_effects:
        eff = str(item).strip().lower()
        if eff not in VALID_EFFECTS:
            raise ValueError(f'Unsupported effect: {eff}')
        if eff not in effects:
            effects.append(eff)

    custom_effects_note = str(payload.get('custom_effects_note') or '').strip()[:4000]

    lang_obj = payload.get('language')
    if not isinstance(lang_obj, dict):
        raise ValueError('language must be an object')
    lang_mode = lang_obj.get('mode')
    default_lang = lang_obj.get('default_lang')
    if lang_mode not in VALID_LANG_MODES:
        raise ValueError(f'language.mode must be one of {VALID_LANG_MODES}')
    if default_lang not in VALID_DEFAULT_LANGS:
        raise ValueError(f'language.default_lang must be one of {VALID_DEFAULT_LANGS}')
    if lang_mode == 'zh-only':
        default_lang = 'zh'
    elif lang_mode == 'en-only':
        default_lang = 'en'

    modules_in = payload.get('modules')
    if not isinstance(modules_in, dict):
        raise ValueError('modules must be an object')
    modules: Dict[str, bool] = {}
    for key in MODULE_KEYS:
        val = modules_in.get(key, True)
        if not isinstance(val, bool):
            raise ValueError(f'modules.{key} must be a boolean')
        modules[key] = val

    assets_in = payload.get('assets')
    if not isinstance(assets_in, dict):
        raise ValueError('assets must be an object')
    assets: Dict[str, Any] = {}
    for key in ASSET_KEYS:
        val = assets_in.get(key, key == 'auto_fetch_logos')
        if not isinstance(val, bool):
            raise ValueError(f'assets.{key} must be a boolean')
        assets[key] = val

    if 'uploaded' in assets_in and assets_in['uploaded'] is not None:
        up_in = assets_in['uploaded']
        if not isinstance(up_in, dict):
            raise ValueError('assets.uploaded must be an object')

        def _valid_rel(raw_p: Any, slot_name: str) -> str:
            if not isinstance(raw_p, str):
                raise ValueError(f'assets.uploaded.{slot_name} path must be a string')
            clean = raw_p.strip().replace('\\', '/')
            if not clean:
                return ''
            parts = clean.split('/')
            if '..' in parts or not clean.startswith(f'uploads/{slot_name}/'):
                raise ValueError(f'Invalid uploaded path for {slot_name}: {clean}')
            return clean

        portrait_rel = ''
        if up_in.get('portrait'):
            portrait_rel = _valid_rel(up_in.get('portrait'), 'portrait')

        gal_out: List[Dict[str, Any]] = []
        raw_gal = up_in.get('gallery', [])
        if not isinstance(raw_gal, list):
            raise ValueError('assets.uploaded.gallery must be an array')
        for item in raw_gal[:40]:
            if not isinstance(item, dict):
                raise ValueError('assets.uploaded.gallery entries must be objects')
            g_path = _valid_rel(item.get('path'), 'gallery')
            if not g_path:
                continue
            cap_in = item.get('caption') if isinstance(item.get('caption'), dict) else {}
            gal_out.append({
                'path': g_path,
                'caption': {
                    'zh': str(cap_in.get('zh') or '').strip()[:240],
                    'en': str(cap_in.get('en') or '').strip()[:240],
                },
            })

        logos_out: List[Dict[str, Any]] = []
        raw_logos = up_in.get('logos', [])
        if not isinstance(raw_logos, list):
            raise ValueError('assets.uploaded.logos must be an array')
        for item in raw_logos[:30]:
            if not isinstance(item, dict):
                raise ValueError('assets.uploaded.logos entries must be objects')
            l_path = _valid_rel(item.get('path'), 'logos')
            if not l_path:
                continue
            logos_out.append({
                'path': l_path,
                'label': str(item.get('label') or '').strip()[:120],
            })

        assets['uploaded'] = {
            'portrait': portrait_rel,
            'gallery': gal_out,
            'logos': logos_out,
        }

    privacy_in = payload.get('privacy')
    if not isinstance(privacy_in, dict):
        raise ValueError('privacy must be an object')
    allow_phone = privacy_in.get('allow_phone', False)
    if not isinstance(allow_phone, bool):
        raise ValueError('privacy.allow_phone must be a boolean')
    raw_terms = privacy_in.get('redact_terms', [])
    if not isinstance(raw_terms, list):
        raise ValueError('privacy.redact_terms must be an array')
    redact_terms: List[str] = []
    seen_terms = set()
    for term in raw_terms[:100]:
        if not isinstance(term, str):
            raise ValueError('privacy.redact_terms entries must be strings')
        t = term.strip()[:120]
        if t and t not in seen_terms:
            seen_terms.add(t)
            redact_terms.append(t)

    raw_urls = payload.get('reference_urls', [])
    if not isinstance(raw_urls, list):
        raise ValueError('reference_urls must be an array')
    reference_urls: List[str] = []
    for u in raw_urls[:20]:
        if not isinstance(u, str):
            raise ValueError('reference_urls entries must be strings')
        s = u.strip()[:500]
        if s:
            reference_urls.append(s)

    freeform_notes = str(payload.get('freeform_notes') or '').strip()[:4000]

    build_mode = payload.get('build_mode')
    if build_mode not in VALID_BUILD_MODES:
        raise ValueError(f'build_mode must be one of {VALID_BUILD_MODES}')

    confirmed_at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {
        'schema_version': 1,
        'status': 'confirmed',
        'confirmed_at': confirmed_at,
        'proposals_sha256': proposals_sha256,
        'selected_proposal_id': selected_id,
        'theme_base': theme_base,
        'design_tokens': {
            'palette': norm_palette,
            'typography': typography,
            'radius': radius,
            'surface_style': surface_style,
            'density': density,
            'layout': layout,
        },
        'effects': effects,
        'custom_effects_note': custom_effects_note,
        'language': {
            'mode': lang_mode,
            'default_lang': default_lang,
        },
        'modules': modules,
        'assets': assets,
        'privacy': {
            'allow_phone': allow_phone,
            'redact_terms': redact_terms,
        },
        'reference_urls': reference_urls,
        'freeform_notes': freeform_notes,
        'build_mode': build_mode,
    }


def read_confirmed_preferences(work_dir: Path, expected_sha256: Optional[str] = None) -> Optional[Dict[str, Any]]:
    pref_path = work_dir / PREFERENCES_FILE_NAME
    if not pref_path.is_file():
        return None
    try:
        data = json.loads(pref_path.read_text(encoding='utf-8-sig'))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get('status') != 'confirmed':
        return None
    if expected_sha256 and data.get('proposals_sha256') and data.get('proposals_sha256') != expected_sha256:
        return None
    return data


def _safe_upload_target(work_dir: Path, rel_path: str) -> Path:
    clean = rel_path.strip().replace('\\', '/')
    parts = clean.split('/')
    if len(parts) != 3 or parts[0] != 'uploads' or parts[1] not in UPLOAD_SLOTS or '..' in parts or not parts[2]:
        raise ValueError(f'Invalid upload path: {rel_path}')
    uploads_root = (work_dir / 'uploads').resolve()
    target = (work_dir / clean).resolve()
    if uploads_root not in target.parents:
        raise ValueError(f'Path escapes uploads directory: {rel_path}')
    return target


def save_uploaded_asset(work_dir: Path, slot: str, filename: str, data_url: str) -> Dict[str, str]:
    if slot not in UPLOAD_SLOTS:
        raise ValueError(f'slot must be one of {UPLOAD_SLOTS}')
    if not isinstance(data_url, str):
        raise ValueError('data_url must be a string')
    m = DATA_URL_RE.match(data_url.strip())
    if not m:
        raise ValueError('Invalid image data_url (expected base64 image data URL)')
    mime = m.group(1).lower()
    ext = MIME_TO_EXT.get(mime)
    if not ext:
        raise ValueError(f'Unsupported image MIME type: {mime}')
    try:
        raw_bytes = base64.b64decode(re.sub(r'\s+', '', m.group(2)), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f'Invalid base64 image data: {exc}') from exc
    if not raw_bytes or len(raw_bytes) > MAX_DECODED_IMAGE_BYTES:
        raise ValueError(f'Image size must be between 1 byte and {MAX_DECODED_IMAGE_BYTES // (1024 * 1024)} MiB')
    if mime == 'image/svg+xml':
        svg_text = raw_bytes.decode('utf-8', errors='replace')
        if UNSAFE_SVG_RE.search(svg_text):
            raise ValueError('SVG contains disallowed script or event-handler content')

    raw_stem = Path(str(filename or 'asset')).stem
    safe_stem = re.sub(r'[^a-zA-Z0-9_-]+', '-', raw_stem).strip('-_')[:48] or 'asset'
    unique = f'{int(time.time())}-{os.urandom(3).hex()}'
    safe_name = f'{safe_stem}-{unique}{ext}'

    slot_dir = (work_dir / 'uploads' / slot).resolve()
    slot_dir.mkdir(parents=True, exist_ok=True)
    dst = slot_dir / safe_name
    tmp = slot_dir / f'.{safe_name}.{os.getpid()}.tmp'
    try:
        tmp.write_bytes(raw_bytes)
        os.replace(tmp, dst)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass

    rel = f'uploads/{slot}/{safe_name}'
    return {
        'status': 'ok',
        'path': rel,
        'url': f'/{rel}',
        'filename': safe_name,
    }


def delete_uploaded_asset(work_dir: Path, rel_path: str) -> bool:
    target = _safe_upload_target(work_dir, rel_path)
    if not target.is_file():
        return False
    target.unlink(missing_ok=True)
    return True


def scan_uploaded_assets(work_dir: Path, existing_pref: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    prev_up = (
        (existing_pref or {}).get('assets', {}).get('uploaded', {})
        if isinstance((existing_pref or {}).get('assets'), dict)
        else {}
    )
    prev_gal_caps = {
        str(it.get('path')): it.get('caption')
        for it in (prev_up.get('gallery') or [])
        if isinstance(it, dict) and it.get('path') and isinstance(it.get('caption'), dict)
    }
    prev_logo_labels = {
        str(it.get('path')): str(it.get('label') or '')
        for it in (prev_up.get('logos') or [])
        if isinstance(it, dict) and it.get('path')
    }

    result: Dict[str, Any] = {'portrait': '', 'gallery': [], 'logos': []}
    uploads_dir = work_dir / 'uploads'
    if not uploads_dir.is_dir():
        return result

    portrait_dir = uploads_dir / 'portrait'
    if portrait_dir.is_dir():
        p_files = sorted(
            [f for f in portrait_dir.iterdir() if f.is_file() and f.suffix.lower() in EXT_TO_MIME and not f.name.startswith('.')],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if prev_up.get('portrait') and any(f'uploads/portrait/{f.name}' == prev_up['portrait'] for f in p_files):
            result['portrait'] = prev_up['portrait']
        elif p_files:
            result['portrait'] = f'uploads/portrait/{p_files[0].name}'

    gallery_dir = uploads_dir / 'gallery'
    if gallery_dir.is_dir():
        for f in sorted(gallery_dir.iterdir(), key=lambda p: p.name):
            if not f.is_file() or f.name.startswith('.') or f.suffix.lower() not in EXT_TO_MIME:
                continue
            rel = f'uploads/gallery/{f.name}'
            cap = prev_gal_caps.get(rel) or {'zh': '', 'en': ''}
            result['gallery'].append({
                'path': rel,
                'url': f'/{rel}',
                'filename': f.name,
                'caption': {'zh': str(cap.get('zh') or ''), 'en': str(cap.get('en') or '')},
            })

    logos_dir = uploads_dir / 'logos'
    if logos_dir.is_dir():
        for f in sorted(logos_dir.iterdir(), key=lambda p: p.name):
            if not f.is_file() or f.name.startswith('.') or f.suffix.lower() not in EXT_TO_MIME:
                continue
            rel = f'uploads/logos/{f.name}'
            result['logos'].append({
                'path': rel,
                'url': f'/{rel}',
                'filename': f.name,
                'label': prev_logo_labels.get(rel, ''),
            })

    return result


def format_pref_summary(pref: Dict[str, Any]) -> str:
    dt = pref.get('design_tokens') or {}
    effs = ','.join(pref.get('effects') or []) or 'none'
    lang = pref.get('language') or {}
    return (
        f"theme_base={pref.get('theme_base')} layout={dt.get('layout')} "
        f"typo={dt.get('typography')} surface={dt.get('surface_style')} "
        f"radius={dt.get('radius')}px effects=[{effs}] "
        f"lang={lang.get('mode')}/{lang.get('default_lang')} "
        f"build_mode={pref.get('build_mode')}"
    )


# ---------------------------------------------------------------- Studio HTML Builder

def build_studio_html(bootstrap: Dict[str, Any], offline_mode: bool = False) -> str:
    bootstrap_json = json.dumps(bootstrap, ensure_ascii=False).replace('</', '<\\/')
    offline_flag = 'true' if offline_mode else 'false'
    return f"""<!DOCTYPE html>
<html lang="{ 'en' if bootstrap.get('proposals_data', {}).get('lang') == 'en' else 'zh-CN' }">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Portfolio Design Preference Studio</title>
  <style>
    :root {{
      --ui-bg: #f4f5f7;
      --ui-surface: #ffffff;
      --ui-surface-2: #f8fafc;
      --ui-border: #e2e8f0;
      --ui-border-strong: #cbd5e1;
      --ui-text: #0f172a;
      --ui-muted: #64748b;
      --ui-accent: #1d4ed8;
      --ui-accent-soft: #dbeafe;
      --ui-ok: #059669;
      --ui-ok-bg: #ecfdf5;
      --ui-warn: #d97706;
      --ui-warn-bg: #fffbeb;
      --ui-danger: #dc2626;
      --ui-danger-bg: #fef2f2;
      --ui-radius: 14px;
      --ui-font: Inter, 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Microsoft YaHei', sans-serif;
    }}
    *, *::before, *::after {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--ui-bg);
      color: var(--ui-text);
      font-family: var(--ui-font);
      font-size: 14px;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }}
    button, input, select, textarea {{ font-family: inherit; }}
    .studio-header {{
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(255, 255, 255, 0.88);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--ui-border);
    }}
    .studio-header-inner {{
      max-width: 1440px;
      margin: 0 auto;
      padding: 12px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }}
    .studio-brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .studio-logo {{
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: linear-gradient(135deg, #1d4ed8, #0ea5e9);
      color: #fff;
      display: grid;
      place-items: center;
      font-weight: 700;
      font-size: 13px;
      letter-spacing: 0.04em;
    }}
    .studio-title {{ font-size: 15px; font-weight: 700; margin: 0; }}
    .studio-sub {{ font-size: 12px; color: var(--ui-muted); margin: 0; }}
    .header-actions {{ display: flex; align-items: center; gap: 10px; }}
    .pill-badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      background: var(--ui-accent-soft);
      color: var(--ui-accent);
    }}
    .pill-badge.is-offline {{ background: #f1f5f9; color: #475569; }}
    .btn-ui {{
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 7px 13px;
      border-radius: 9px;
      border: 1px solid var(--ui-border-strong);
      background: var(--ui-surface);
      color: var(--ui-text);
      font-size: 12.5px;
      font-weight: 600;
      transition: all 0.15s ease;
    }}
    .btn-ui:hover {{ background: var(--ui-surface-2); border-color: #94a3b8; }}
    .btn-ui.primary {{
      background: var(--ui-accent);
      border-color: var(--ui-accent);
      color: #fff;
    }}
    .btn-ui.primary:hover {{ filter: brightness(1.06); }}
    .btn-ui.primary:disabled {{ opacity: 0.6; cursor: wait; }}

    .studio-layout {{
      max-width: 1440px;
      margin: 0 auto;
      padding: 20px 24px 96px;
      display: grid;
      grid-template-columns: minmax(0, 1.15fr) minmax(360px, 0.85fr);
      gap: 24px;
      align-items: start;
    }}
    @media (max-width: 1080px) {{
      .studio-layout {{ grid-template-columns: 1fr; }}
      .preview-sticky {{ position: static !important; }}
    }}

    .panel-card {{
      background: var(--ui-surface);
      border: 1px solid var(--ui-border);
      border-radius: var(--ui-radius);
      margin-bottom: 16px;
      overflow: hidden;
      box-shadow: 0 2px 10px -6px rgba(15, 23, 42, 0.08);
    }}
    .panel-head {{
      width: 100%;
      background: transparent;
      border: 0;
      padding: 15px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      cursor: pointer;
      text-align: left;
      color: inherit;
    }}
    .panel-head:hover {{ background: var(--ui-surface-2); }}
    .panel-head-left {{ display: flex; align-items: center; gap: 10px; }}
    .step-num {{
      width: 24px;
      height: 24px;
      border-radius: 7px;
      background: var(--ui-accent-soft);
      color: var(--ui-accent);
      display: grid;
      place-items: center;
      font-size: 12px;
      font-weight: 700;
      flex-shrink: 0;
    }}
    .panel-title {{ font-size: 14.5px; font-weight: 700; }}
    .panel-desc {{ font-size: 12px; color: var(--ui-muted); }}
    .panel-chev {{ font-size: 12px; color: var(--ui-muted); transition: transform 0.2s; }}
    .panel-card.is-collapsed .panel-body {{ display: none; }}
    .panel-card.is-collapsed .panel-chev {{ transform: rotate(-90deg); }}
    .panel-body {{ padding: 4px 18px 18px; border-top: 1px solid var(--ui-border); }}

    .proposal-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
      margin-top: 14px;
    }}
    .proposal-card {{
      border: 1.5px solid var(--ui-border);
      border-radius: 12px;
      padding: 13px;
      cursor: pointer;
      background: var(--ui-surface);
      transition: all 0.16s ease;
      display: flex;
      flex-direction: column;
      gap: 8px;
      text-align: left;
    }}
    .proposal-card:hover {{ border-color: #94a3b8; transform: translateY(-1px); }}
    .proposal-card.is-selected {{
      border-color: var(--ui-accent);
      box-shadow: 0 0 0 3px var(--ui-accent-soft);
    }}
    .palette-bar {{
      display: flex;
      height: 12px;
      border-radius: 6px;
      overflow: hidden;
      border: 1px solid rgba(15,23,42,0.12);
    }}
    .palette-bar span {{ flex: 1; }}
    .prop-name {{ font-weight: 700; font-size: 13.5px; color: var(--ui-text); }}
    .prop-tag {{ font-size: 12px; color: var(--ui-muted); }}
    .prop-meta {{ display: flex; flex-wrap: wrap; gap: 5px; margin-top: auto; }}
    .mini-chip {{
      font-size: 11px;
      padding: 2px 7px;
      border-radius: 5px;
      background: #f1f5f9;
      color: #334155;
      font-weight: 500;
    }}

    .preset-strip {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      margin-top: 14px;
      padding-top: 12px;
      border-top: 1px dashed var(--ui-border);
    }}
    .preset-btn {{
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 10px;
      border-radius: 8px;
      border: 1px solid var(--ui-border-strong);
      background: var(--ui-surface);
      font-size: 12px;
      font-weight: 500;
    }}
    .preset-btn.is-active {{ border-color: var(--ui-accent); background: var(--ui-accent-soft); color: var(--ui-accent); font-weight: 600; }}
    .preset-dot {{ width: 10px; height: 10px; border-radius: 50%; border: 1px solid rgba(0,0,0,0.18); }}

    .palette-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
      gap: 10px;
      margin-top: 14px;
    }}
    .color-field {{
      border: 1px solid var(--ui-border);
      border-radius: 10px;
      padding: 9px 10px;
      background: var(--ui-surface-2);
    }}
    .color-field label {{ display: block; font-size: 11.5px; font-weight: 600; color: var(--ui-muted); margin-bottom: 6px; }}
    .color-input-row {{ display: flex; align-items: center; gap: 8px; }}
    .color-input-row input[type="color"] {{
      width: 30px; height: 28px; padding: 0; border: 1px solid var(--ui-border-strong); border-radius: 6px; background: none; cursor: pointer;
    }}
    .color-input-row input[type="text"] {{
      width: 100%; min-width: 0; padding: 4px 7px; border: 1px solid var(--ui-border-strong); border-radius: 6px; font-size: 12px; font-family: ui-monospace, Menlo, monospace; background: #fff;
    }}

    .contrast-bar {{
      margin-top: 12px;
      padding: 9px 12px;
      border-radius: 9px;
      background: var(--ui-surface-2);
      border: 1px solid var(--ui-border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    .wcag-pill {{
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 700;
    }}
    .wcag-aaa, .wcag-aa {{ background: var(--ui-ok-bg); color: var(--ui-ok); }}
    .wcag-low {{ background: var(--ui-danger-bg); color: var(--ui-danger); }}

    .field-group {{ margin-top: 14px; }}
    .field-label {{ display: flex; justify-content: space-between; align-items: center; font-size: 12.5px; font-weight: 600; margin-bottom: 7px; }}
    .seg-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; }}
    .seg-btn {{
      cursor: pointer;
      padding: 8px 10px;
      border: 1.5px solid var(--ui-border);
      border-radius: 9px;
      background: var(--ui-surface);
      text-align: left;
      transition: all 0.14s ease;
    }}
    .seg-btn:hover {{ border-color: #94a3b8; }}
    .seg-btn.is-active {{ border-color: var(--ui-accent); background: var(--ui-accent-soft); }}
    .seg-title {{ display: block; font-size: 12.5px; font-weight: 600; color: var(--ui-text); }}
    .seg-sub {{ display: block; font-size: 11px; color: var(--ui-muted); margin-top: 2px; }}

    .range-row {{ display: flex; align-items: center; gap: 12px; }}
    .range-row input[type="range"] {{ flex: 1; accent-color: var(--ui-accent); }}
    .range-val {{
      min-width: 48px; text-align: center; font-size: 12px; font-weight: 700;
      padding: 3px 8px; border-radius: 6px; background: var(--ui-surface-2); border: 1px solid var(--ui-border);
    }}

    .effects-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; margin-top: 12px; }}
    @media (max-width: 640px) {{ .effects-grid {{ grid-template-columns: 1fr; }} }}
    .effect-chip {{
      cursor: pointer;
      border: 1.5px solid var(--ui-border);
      border-radius: 10px;
      padding: 10px 11px;
      background: var(--ui-surface);
      text-align: left;
      display: flex;
      gap: 9px;
      align-items: flex-start;
    }}
    .effect-chip.is-active {{ border-color: var(--ui-accent); background: var(--ui-accent-soft); }}
    .effect-icon {{ font-size: 18px; line-height: 1.2; }}
    .effect-name {{ font-size: 12.5px; font-weight: 700; display: block; }}
    .effect-desc {{ font-size: 11px; color: var(--ui-muted); display: block; margin-top: 2px; }}

    /* Photo & Asset Upload Studio */
    .upload-slot {{
      margin-top: 14px;
      padding: 12px;
      border: 1px solid var(--ui-border);
      border-radius: 11px;
      background: var(--ui-surface-2);
    }}
    .upload-slot-head {{
      display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px;
    }}
    .upload-slot-title {{ font-size: 13px; font-weight: 700; }}
    .upload-slot-hint {{ font-size: 11.5px; color: var(--ui-muted); }}
    .dropzone {{
      border: 1.5px dashed var(--ui-border-strong);
      border-radius: 10px;
      padding: 14px;
      text-align: center;
      background: var(--ui-surface);
      cursor: pointer;
      font-size: 12.5px;
      color: var(--ui-muted);
      transition: border-color 0.15s ease, background 0.15s ease;
    }}
    .dropzone:hover, .dropzone.is-dragover {{
      border-color: var(--ui-accent);
      background: var(--ui-accent-soft);
      color: var(--ui-text);
    }}
    .upload-thumb-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
      gap: 10px;
      margin-top: 10px;
    }}
    .upload-item-card {{
      border: 1px solid var(--ui-border);
      border-radius: 9px;
      padding: 8px;
      background: var(--ui-surface);
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .upload-item-card img {{
      width: 100%;
      height: 92px;
      object-fit: cover;
      border-radius: 6px;
      background: #f1f5f9;
      border: 1px solid var(--ui-border);
    }}
    .upload-item-card.is-logo img {{ object-fit: contain; padding: 6px; background: #fff; }}
    .upload-item-card input[type="text"] {{
      width: 100%; padding: 4px 7px; border: 1px solid var(--ui-border-strong); border-radius: 6px; font-size: 11.5px;
    }}
    .upload-item-foot {{
      display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 11px; color: var(--ui-muted);
    }}
    .btn-mini-rm {{
      cursor: pointer; border: 1px solid #fecaca; background: var(--ui-danger-bg); color: var(--ui-danger);
      border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 600;
    }}
    .upload-offline-note {{
      margin-top: 10px; padding: 8px 11px; border-radius: 8px;
      background: var(--ui-warn-bg); color: #92400e; font-size: 11.5px; font-weight: 500;
    }}

    .check-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 8px; margin-top: 8px; }}
    .check-item {{
      display: flex; align-items: center; gap: 7px; padding: 7px 10px;
      border: 1px solid var(--ui-border); border-radius: 8px; background: var(--ui-surface-2); cursor: pointer; font-size: 12.5px;
    }}
    .check-item input {{ accent-color: var(--ui-accent); }}

    .tag-editor {{
      display: flex; flex-wrap: wrap; gap: 6px; padding: 8px;
      border: 1px solid var(--ui-border-strong); border-radius: 9px; background: #fff; min-height: 42px; align-items: center;
    }}
    .redact-chip {{
      display: inline-flex; align-items: center; gap: 5px;
      padding: 3px 8px; border-radius: 6px; background: var(--ui-danger-bg); color: var(--ui-danger);
      font-size: 12px; font-weight: 600;
    }}
    .redact-chip button {{
      border: 0; background: transparent; color: inherit; cursor: pointer; padding: 0 2px; font-weight: 700;
    }}
    .tag-input-inline {{
      border: 0; outline: none; flex: 1; min-width: 120px; font-size: 12.5px; padding: 3px 4px;
    }}

    textarea.ui-textarea, input.ui-input {{
      width: 100%; padding: 9px 11px; border: 1px solid var(--ui-border-strong); border-radius: 9px;
      font-size: 13px; background: #fff; color: var(--ui-text);
    }}
    textarea.ui-textarea:focus, input.ui-input:focus {{ outline: 2px solid var(--ui-accent-soft); border-color: var(--ui-accent); }}

    /* Right Sticky Live Mini-Portfolio Preview */
    .preview-sticky {{ position: sticky; top: 76px; }}
    .preview-shell {{
      background: var(--ui-surface);
      border: 1px solid var(--ui-border);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 14px 36px -18px rgba(15, 23, 42, 0.24);
    }}
    .preview-chrome {{
      padding: 9px 14px;
      background: #f8fafc;
      border-bottom: 1px solid var(--ui-border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    .chrome-dots {{ display: flex; gap: 6px; }}
    .chrome-dots span {{ width: 9px; height: 9px; border-radius: 50%; background: #cbd5e1; }}
    .chrome-title {{ font-size: 11.5px; font-weight: 600; color: var(--ui-muted); }}
    .mini-viewport {{
      position: relative;
      overflow: hidden;
      min-height: 520px;
      transition: background-color 0.25s ease, color 0.25s ease;
    }}
    .mini-viewport.is-zine-dots {{
      background-image: radial-gradient(rgba(28, 25, 23, 0.14) 1px, transparent 1px);
      background-size: 14px 14px;
    }}
    .mini-nav {{
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding: 10px 16px;
      border-bottom: 1px solid var(--pv-line);
      font-size: 11px;
    }}
    .mini-wordmark {{ font-weight: 700; font-size: 13px; }}
    .mini-nav-links {{ display: flex; gap: 8px; flex-wrap: wrap; opacity: 0.78; }}
    .mini-lang-pill {{
      padding: 2px 7px; border-radius: 5px; border: 1px solid var(--pv-line); font-size: 10px; font-weight: 600;
    }}
    .mini-content {{ padding: var(--pv-pad, 18px); display: grid; gap: var(--pv-gap, 14px); }}
    .mini-hero-grid {{ display: grid; gap: 12px; grid-template-columns: 1.35fr 0.85fr; align-items: stretch; }}
    .mini-hero-grid.is-minimal {{ grid-template-columns: 1fr; }}
    .mini-card {{
      background: var(--pv-surface);
      border: 1px solid var(--pv-line);
      border-radius: var(--pv-radius);
      padding: 14px;
      transition: all 0.2s ease;
    }}
    .mini-viewport.surf-minimal .mini-card {{ border-color: transparent; background: transparent; padding-left: 0; padding-right: 0; }}
    .mini-viewport.surf-minimal.lay-bento .mini-card {{ border: 1px solid var(--pv-line); background: var(--pv-surface); padding: 14px; }}
    .mini-viewport.surf-elevated .mini-card {{ box-shadow: 0 10px 24px -12px rgba(0,0,0,0.22); }}
    .mini-viewport.surf-brutalist .mini-card {{ border: 2px solid var(--pv-ink); box-shadow: 4px 4px 0 var(--pv-ink); }}
    .mini-eyebrow {{ font-size: 10px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--pv-accent); font-weight: 700; }}
    .mini-headline {{ margin: 6px 0; font-size: 20px; line-height: 1.18; font-weight: 700; }}
    .mini-sub {{ font-size: 11.5px; color: var(--pv-muted); margin: 0 0 10px; }}
    .mini-cta-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .mini-btn {{
      padding: 5px 11px; border-radius: var(--pv-btn-radius); font-size: 11px; font-weight: 600;
      border: 1px solid var(--pv-accent); background: var(--pv-accent); color: var(--pv-btn-text);
    }}
    .mini-btn.sec {{ background: transparent; color: var(--pv-text); border-color: var(--pv-line); }}
    .mini-viewport.surf-brutalist .mini-btn {{ border: 2px solid var(--pv-ink); box-shadow: 2px 2px 0 var(--pv-ink); }}
    .mini-stats {{ display: flex; gap: 14px; margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--pv-line); }}
    .mini-stat-v {{ font-size: 16px; font-weight: 700; display: block; }}
    .mini-stat-l {{ font-size: 10px; color: var(--pv-muted); display: block; }}

    .mini-monogram {{
      display: flex; flex-direction: column; justify-content: space-between; height: 100%;
      background: var(--pv-surface); border: 1px solid var(--pv-line); border-radius: var(--pv-radius); padding: 12px;
    }}
    .mini-viewport.surf-brutalist .mini-monogram {{ border: 2px solid var(--pv-ink); box-shadow: 4px 4px 0 var(--pv-ink); }}
    .mini-viewport.lay-zine .mini-monogram {{ transform: rotate(1.3deg); }}
    .mini-glyph {{ font-size: 36px; font-weight: 700; color: var(--pv-accent); line-height: 1; }}
    .mini-orgs {{ display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }}
    .mini-org-pill {{
      font-size: 10px; padding: 2px 7px; border-radius: 999px;
      background: var(--pv-accent-soft); color: var(--pv-text); font-weight: 600;
    }}

    /* Interactive effect mini widgets */
    .mini-slot {{
      display: inline-flex; align-items: center; gap: 8px; margin-top: 8px;
      padding: 4px 8px; border: 1px solid var(--pv-line); border-radius: var(--pv-btn-radius); background: var(--pv-bg);
    }}
    .mini-slot-val {{ font-size: 11px; font-weight: 600; min-width: 110px; }}
    .mini-slot-btn {{
      cursor: pointer; border: 0; border-radius: 5px; padding: 3px 8px; font-size: 10.5px; font-weight: 600;
      background: var(--pv-accent-soft); color: var(--pv-text);
    }}
    .mini-lamp {{
      position: absolute; top: 38px; right: 14px; z-index: 6; cursor: pointer;
      display: flex; flex-direction: column; align-items: center; background: transparent; border: 0; padding: 0;
    }}
    .mini-lamp-cord {{ width: 2px; height: 16px; background: var(--pv-muted); }}
    .mini-lamp-bulb {{
      width: 18px; height: 12px; border-radius: 4px 4px 8px 8px;
      background: var(--pv-accent); box-shadow: 0 3px 10px rgba(255, 200, 90, 0.45);
    }}
    .mini-lamp-glow {{
      position: absolute; inset: 0; pointer-events: none;
      background: radial-gradient(circle at 88% 12%, rgba(255, 210, 122, 0.25), transparent 55%);
    }}
    .mini-polaroids {{
      display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 4px;
    }}
    .mini-polaroid {{
      background: #fff; color: #1c1917; padding: 6px 6px 14px; border: 1px solid rgba(0,0,0,0.12);
      box-shadow: 0 6px 14px -8px rgba(0,0,0,0.35); font-size: 10px; text-align: center;
    }}
    .mini-polaroid:nth-child(odd) {{ transform: rotate(-2.2deg); }}
    .mini-polaroid:nth-child(even) {{ transform: rotate(2deg); }}
    .mini-polaroid-img {{ height: 34px; border-radius: 2px; margin-bottom: 5px; background: linear-gradient(135deg, var(--pv-accent-soft), var(--pv-accent-2)); }}
    .mini-stamp-dock {{
      position: absolute; right: 12px; bottom: 12px; z-index: 5;
      padding: 4px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 700;
      border: 1px solid var(--pv-line); background: var(--pv-surface); color: var(--pv-text); cursor: pointer;
    }}
    .mini-stamp-seal {{
      position: absolute; z-index: 4; pointer-events: none; padding: 2px 6px;
      border: 2px solid #b7432b; color: #b7432b; font-size: 9px; font-weight: 800;
      transform: translate(-50%, -50%) rotate(-8deg); border-radius: 3px; background: rgba(183,67,43,0.08);
    }}
    .mini-cursor-ring {{
      position: absolute; width: 20px; height: 20px; border: 1.5px solid var(--pv-accent);
      border-radius: 50%; pointer-events: none; z-index: 8; transform: translate(-50%, -50%); opacity: 0;
      transition: opacity 0.15s;
    }}
    .mini-viewport:hover .mini-cursor-ring {{ opacity: 0.9; }}
    .mini-scroll-bar {{
      position: absolute; top: 0; left: 0; right: 0; height: 3px; z-index: 9;
      background: rgba(148, 163, 184, 0.25); overflow: hidden;
    }}
    .mini-scroll-fill {{
      height: 100%; width: 58%; background: linear-gradient(90deg, var(--pv-accent), var(--pv-accent-2));
      animation: miniScrollSlide 3.4s ease-in-out infinite alternate;
    }}
    @keyframes miniScrollSlide {{ from {{ width: 18%; }} to {{ width: 92%; }} }}
    .mini-scroll-pill {{
      position: absolute; left: 10px; bottom: 10px; z-index: 6;
      padding: 2px 7px; border-radius: 999px; font-size: 9.5px; font-weight: 700;
      border: 1px solid var(--pv-line); background: var(--pv-surface); color: var(--pv-accent);
    }}
    .mini-typewriter {{
      display: inline-flex; align-items: center; gap: 6px; margin-bottom: 8px;
      padding: 3px 8px; border-radius: var(--pv-btn-radius); border: 1px solid var(--pv-line);
      background: var(--pv-bg); font-size: 11px; font-weight: 600;
    }}
    .mini-tw-caret {{
      width: 2px; height: 11px; background: var(--pv-accent); display: inline-block;
      animation: miniCaretBlink 0.9s steps(2, start) infinite;
    }}
    @keyframes miniCaretBlink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    .mini-confetti-btn {{
      cursor: pointer; display: inline-flex; align-items: center; gap: 5px;
      padding: 4px 9px; border-radius: var(--pv-btn-radius); border: 1px solid var(--pv-line);
      background: var(--pv-surface); color: var(--pv-text); font-size: 10.5px; font-weight: 600;
    }}
    .mini-confetti-dot {{
      position: absolute; width: 5px; height: 5px; border-radius: 1px; pointer-events: none; z-index: 12;
      transition: transform 0.55s ease-out, opacity 0.55s ease-out;
    }}
    .mini-portrait-img {{
      width: 100%; height: 112px; object-fit: cover; border-radius: calc(var(--pv-radius) * 0.7);
      border: 1px solid var(--pv-line); display: block; margin: 6px 0;
    }}
    .mini-polaroid-img img {{
      width: 100%; height: 100%; object-fit: cover; border-radius: 2px; display: block;
    }}

    .preview-meta-bar {{
      padding: 10px 14px;
      border-top: 1px solid var(--ui-border);
      background: #f8fafc;
      font-size: 11.5px;
      color: var(--ui-muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
    }}

    /* Sticky Action Bar */
    .actionbar {{
      position: fixed;
      left: 0; right: 0; bottom: 0;
      z-index: 50;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border-top: 1px solid var(--ui-border);
    }}
    .actionbar-inner {{
      max-width: 1440px;
      margin: 0 auto;
      padding: 11px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    .action-summary {{ font-size: 12.5px; color: var(--ui-muted); }}
    .action-buttons {{ display: flex; align-items: center; gap: 10px; }}
    .confirm-banner {{
      display: none;
      margin: 0 24px 12px;
      padding: 12px 16px;
      border-radius: 10px;
      background: var(--ui-ok-bg);
      border: 1px solid #a7f3d0;
      color: #065f46;
      font-weight: 600;
      font-size: 13px;
    }}
    .confirm-banner.is-visible {{ display: block; }}
    .error-banner {{
      display: none;
      margin: 0 24px 12px;
      padding: 10px 14px;
      border-radius: 10px;
      background: var(--ui-danger-bg);
      border: 1px solid #fecaca;
      color: var(--ui-danger);
      font-size: 12.5px;
      font-weight: 600;
    }}
    .error-banner.is-visible {{ display: block; }}
  </style>
</head>
<body>
  <header class="studio-header">
    <div class="studio-header-inner">
      <div class="studio-brand">
        <div class="studio-logo">PS</div>
        <div>
          <h1 class="studio-title" id="ui-title">Portfolio Design Studio</h1>
          <p class="studio-sub" id="ui-subtitle"></p>
        </div>
      </div>
      <div class="header-actions">
        <span class="pill-badge" id="mode-badge"></span>
        <button type="button" class="btn-ui" id="btn-ui-lang">中 / EN</button>
      </div>
    </div>
  </header>

  <main class="studio-layout">
    <section id="workspace-col">
      <!-- 1. Proposals & Presets -->
      <article class="panel-card" data-panel="proposals">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">1</span>
            <span>
              <span class="panel-title" data-i18n="p1_title"></span>
              <span class="panel-desc" data-i18n="p1_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div class="proposal-grid" id="proposal-grid"></div>
          <div class="preset-strip" id="preset-strip"></div>
        </div>
      </article>

      <!-- 2. Visual DNA & Palette -->
      <article class="panel-card" data-panel="visual">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">2</span>
            <span>
              <span class="panel-title" data-i18n="p2_title"></span>
              <span class="panel-desc" data-i18n="p2_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div class="palette-grid" id="palette-grid"></div>
          <div class="contrast-bar">
            <div>
              <span id="wcag-label" style="font-size:12px;font-weight:600;"></span>
              <span class="wcag-pill" id="wcag-badge"></span>
            </div>
            <button type="button" class="btn-ui" id="btn-invert-theme"></button>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_typo"></div>
            <div class="seg-grid" id="typo-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_layout"></div>
            <div class="seg-grid" id="layout-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_surface"></div>
            <div class="seg-grid" id="surface-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_density"></div>
            <div class="seg-grid" id="density-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label">
              <span data-i18n="lbl_radius"></span>
              <span class="range-val" id="radius-val">14px</span>
            </div>
            <div class="range-row">
              <span style="font-size:11px;color:var(--ui-muted)">0px</span>
              <input type="range" id="radius-range" min="0" max="28" step="1" value="14">
              <span style="font-size:11px;color:var(--ui-muted)">28px</span>
            </div>
          </div>
        </div>
      </article>

      <!-- 3. Interactive Effects -->
      <article class="panel-card" data-panel="effects">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">3</span>
            <span>
              <span class="panel-title" data-i18n="p3_title"></span>
              <span class="panel-desc" data-i18n="p3_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div class="effects-grid" id="effects-grid"></div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_custom_effects"></div>
            <textarea class="ui-textarea" id="custom-effects-note" rows="2"></textarea>
          </div>
        </div>
      </article>

      <!-- 4. Photo & Visual Asset Upload -->
      <article class="panel-card" data-panel="uploads">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">4</span>
            <span>
              <span class="panel-title" data-i18n="p_up_title"></span>
              <span class="panel-desc" data-i18n="p_up_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div id="upload-offline-note" class="upload-offline-note" style="display:none;" data-i18n="up_offline_note"></div>

          <div class="upload-slot">
            <div class="upload-slot-head">
              <span class="upload-slot-title" data-i18n="up_portrait_title"></span>
              <span class="upload-slot-hint" data-i18n="up_portrait_hint"></span>
            </div>
            <div class="dropzone" id="dz-portrait" tabindex="0" data-i18n="dz_portrait"></div>
            <input type="file" id="file-portrait" accept="image/png,image/jpeg,image/webp,image/gif" hidden>
            <div class="upload-thumb-grid" id="list-portrait"></div>
          </div>

          <div class="upload-slot">
            <div class="upload-slot-head">
              <span class="upload-slot-title" data-i18n="up_gallery_title"></span>
              <span class="upload-slot-hint" data-i18n="up_gallery_hint"></span>
            </div>
            <div class="dropzone" id="dz-gallery" tabindex="0" data-i18n="dz_gallery"></div>
            <input type="file" id="file-gallery" accept="image/png,image/jpeg,image/webp,image/gif" multiple hidden>
            <div class="upload-thumb-grid" id="list-gallery"></div>
          </div>

          <div class="upload-slot">
            <div class="upload-slot-head">
              <span class="upload-slot-title" data-i18n="up_logos_title"></span>
              <span class="upload-slot-hint" data-i18n="up_logos_hint"></span>
            </div>
            <div class="dropzone" id="dz-logos" tabindex="0" data-i18n="dz_logos"></div>
            <input type="file" id="file-logos" accept="image/svg+xml,image/png,image/jpeg,image/webp" multiple hidden>
            <div class="upload-thumb-grid" id="list-logos"></div>
          </div>
        </div>
      </article>

      <!-- 5. Modules, Assets, Language & Privacy -->
      <article class="panel-card" data-panel="content">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">5</span>
            <span>
              <span class="panel-title" data-i18n="p4_title"></span>
              <span class="panel-desc" data-i18n="p4_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_lang_mode"></div>
            <div class="seg-grid" id="lang-mode-grid"></div>
          </div>
          <div class="field-group" id="default-lang-group">
            <div class="field-label" data-i18n="lbl_default_lang"></div>
            <div class="seg-grid" id="default-lang-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_modules"></div>
            <div class="check-grid" id="modules-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_assets"></div>
            <div class="check-grid" id="assets-grid"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_privacy"></div>
            <label class="check-item" style="margin-bottom:10px;">
              <input type="checkbox" id="allow-phone-chk">
              <span data-i18n="lbl_allow_phone"></span>
            </label>
            <div class="field-label" style="font-size:12px;" data-i18n="lbl_redact_terms"></div>
            <div class="tag-editor" id="redact-editor">
              <input type="text" class="tag-input-inline" id="redact-input">
            </div>
          </div>
        </div>
      </article>

      <!-- 6. References & Build Mode -->
      <article class="panel-card" data-panel="build">
        <button type="button" class="panel-head">
          <span class="panel-head-left">
            <span class="step-num">6</span>
            <span>
              <span class="panel-title" data-i18n="p5_title"></span>
              <span class="panel-desc" data-i18n="p5_desc"></span>
            </span>
          </span>
          <span class="panel-chev">▼</span>
        </button>
        <div class="panel-body">
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_ref_urls"></div>
            <textarea class="ui-textarea" id="ref-urls-input" rows="2" placeholder="https://..."></textarea>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="lbl_freeform_notes"></div>
            <textarea class="ui-textarea" id="freeform-notes-input" rows="2"></textarea>
          </div>
          <div class="field-group">
            <div class="field-label">
              <span data-i18n="lbl_build_mode"></span>
              <span class="mini-chip" id="bespoke-hint" style="display:none;background:#fef3c7;color:#92400e;"></span>
            </div>
            <div class="seg-grid" id="build-mode-grid"></div>
          </div>
        </div>
      </article>
    </section>

    <!-- Sticky Right Live Mini-Portfolio Preview -->
    <aside class="preview-sticky" aria-label="Live Mini-Portfolio Preview">
      <div class="preview-shell">
        <div class="preview-chrome">
          <div class="chrome-dots"><span></span><span></span><span></span></div>
          <div class="chrome-title" id="pv-chrome-title">Live Mini-Portfolio Preview</div>
          <button type="button" class="btn-ui" id="pv-lang-toggle" style="padding:3px 9px;font-size:11px;">中 / EN</button>
        </div>
        <div class="mini-viewport" id="mini-viewport"></div>
        <div class="preview-meta-bar" id="preview-meta-bar"></div>
      </div>
    </aside>
  </main>

  <footer class="actionbar">
    <div class="confirm-banner" id="confirm-banner"></div>
    <div class="error-banner" id="error-banner"></div>
    <div class="actionbar-inner">
      <div class="action-summary" id="action-summary"></div>
      <div class="action-buttons" id="action-buttons"></div>
    </div>
  </footer>

  <script id="studio-bootstrap" type="application/json">{bootstrap_json}</script>
  <script>
  (() => {{
    'use strict';
    const IS_OFFLINE = {offline_flag};
    const BOOT = JSON.parse(document.getElementById('studio-bootstrap').textContent);
    const PRESETS = BOOT.presets;
    const PROPOSALS_DATA = BOOT.proposals_data;
    const PROPOSALS = PROPOSALS_DATA.proposals || [];
    const CANDIDATE = PROPOSALS_DATA.candidate || {{}};
    const DETECTED = PROPOSALS_DATA.detected_assets || {{}};
    const EXISTING_PREF = BOOT.existing_preferences || null;

    const I18N = {{
      zh: {{
        title: '电子简历设计偏好工作室',
        subtitle: '实时调校配色、字体、布局与互动特效，确认后回传给 AI 渲染生成',
        mode_live: '实时回传模式',
        mode_offline: '离线导出模式',
        p1_title: 'AI 量身定制提案 & 预设起点',
        p1_desc: '点击任意提案或 5 套预设作为起点，所有 Token 均可继续自由微调',
        p2_title: '视觉基因调音台（Visual DNA & Palette）',
        p2_desc: '6 色调色板 + WCAG 对比度实时检测 + 字体 / 骨架 / 表面 / 圆角',
        p3_title: '互动特效实验室（10 种内置特效）',
        p3_desc: '勾选即可在右侧实时预览体验（建议 1–3 个），也可补充定制动效',
        p_up_title: '📸 照片与素材上传（Photo & Asset Upload）',
        p_up_desc: '拖拽或点击上传个人形象照、作品集图集与补充 Logo，右侧预览实时生效',
        up_offline_note: '当前为离线导出模式：图片可即时在右侧实时预览，但持久化保存到项目目录需在本地启动 preference_ui.py 服务。',
        up_portrait_title: '1. 个人头像 / 形象照（portrait）',
        up_portrait_hint: '单张 · JPG / PNG / WebP / GIF',
        dz_portrait: '拖拽个人照片到此处，或点击浏览文件',
        up_gallery_title: '2. 作品 / 摄影 / 活动照片（gallery）',
        up_gallery_hint: '支持多张 · 上传后自动开启画廊板块',
        dz_gallery: '拖拽多张作品或活动照片到此处，或点击批量选择',
        up_logos_title: '3. 补充公司 / 高校 Logo（logos，选填）',
        up_logos_hint: 'SVG / PNG / JPG / WebP · 补充自动抓取',
        dz_logos: '拖拽机构或高校 Logo 到此处，或点击选择文件',
        p4_title: '内容板块、素材、语言与隐私红线',
        p4_desc: '勾选要保留的网站板块与脱敏词，手机号默认不上公网',
        p5_title: '灵感参考与构建模式',
        p5_desc: '补充参考站点或特殊要求，选择标准渲染器或 Agent 手工精雕',
        preset_label: '5 套预设快速切换：',
        invert_btn: '昼 / 夜快速反转',
        wcag_lbl: '正文对比度（Text vs Bg）：',
        lbl_typo: '字体气质（Typography）',
        lbl_layout: '版式骨架（Layout Skeleton）',
        lbl_surface: '卡片表面质感（Surface Style）',
        lbl_density: '呼吸密度（Density）',
        lbl_radius: '圆角半径（Border Radius）',
        lbl_custom_effects: '想要的其他定制特效（不限于以上 5 种，选填）',
        ph_custom_effects: '例如：滚动视差胶片条、命令行终端彩蛋、交互式技能雷达图...',
        lbl_lang_mode: '语言形态（Language Mode）',
        lbl_default_lang: '默认首屏语言（Default Language）',
        lbl_modules: '开启的内容板块（Modules）',
        lbl_assets: '视觉素材与 Logo（Assets）',
        lbl_privacy: '公网隐私边界（Privacy Guardrails）',
        lbl_allow_phone: '允许在公开网站展示手机号（默认关闭，强烈建议不勾选）',
        lbl_redact_terms: '脱敏拦截词（输入后按 Enter 添加，渲染时命中即阻断）：',
        ph_redact: '输入内部项目/代号后按回车...',
        lbl_ref_urls: '参考站点链接（每行一个，选填）',
        lbl_freeform_notes: '补充审美或内容要求（选填）',
        ph_notes: '例如：首屏想突出数据洞察，不要太花哨；或者希望加入某段个人摄影作品集...',
        lbl_build_mode: '生成模式（Build Mode）',
        bespoke_suggest: '检测到定制需求，已建议切换为 Bespoke',
        btn_copy: '复制 JSON',
        btn_copied: '已复制 JSON',
        btn_confirm: '确认偏好并回传给 AI',
        btn_confirming: '保存中...',
        btn_download: '下载 preferences.json',
        confirmed_msg: '✓ 已保存至 preferences.json，可以回到对话查看 AI 继续生成。',
        offline_done: '✓ 已准备好 preferences.json，请下载或复制后发给 AI。',
        custom_badge: '自定义调校',
      }},
      en: {{
        title: 'Portfolio Design Preference Studio',
        subtitle: 'Tune palette, typography, layout & interactive effects with live preview before build',
        mode_live: 'Live Round-Trip',
        mode_offline: 'Offline Export',
        p1_title: 'AI Tailored Proposals & Preset Baselines',
        p1_desc: 'Start from an AI proposal or any of the 5 presets — every token stays editable',
        p2_title: 'Visual DNA & Palette Tuner',
        p2_desc: '6-color palette + live WCAG contrast check + typography, layout, surface & radius',
        p3_title: 'Interactive Effects Playground (10 Effects)',
        p3_desc: 'Toggle built-in effects (try them live on the right) or describe custom ideas',
        p_up_title: '📸 Photo & Visual Asset Upload',
        p_up_desc: 'Drag & drop portrait, gallery photos, or org logos — previews update live on the right',
        up_offline_note: 'Offline export mode: local images preview immediately, while saving files to disk requires running preference_ui.py server locally.',
        up_portrait_title: '1. Portrait / Profile Photo (portrait)',
        up_portrait_hint: 'Single image · JPG / PNG / WebP / GIF',
        dz_portrait: 'Drop portrait photo here or click to browse',
        up_gallery_title: '2. Showcase / Gallery Photos (gallery)',
        up_gallery_hint: 'Multiple images · auto-enables gallery module',
        dz_gallery: 'Drop multiple project or photography shots here or click to browse',
        up_logos_title: '3. Company / University Logos (logos, optional)',
        up_logos_hint: 'SVG / PNG / JPG / WebP · complements auto-fetch',
        dz_logos: 'Drop org or school logos here or click to browse',
        p4_title: 'Modules, Assets, Language & Privacy',
        p4_desc: 'Choose visible sections, portrait/logo preferences, and redaction terms',
        p5_title: 'References & Build Mode',
        p5_desc: 'Add reference URLs or notes and choose Token Renderer vs Agent Bespoke build',
        preset_label: 'Quick Presets:',
        invert_btn: 'Invert Light / Dark',
        wcag_lbl: 'Contrast (Text vs Bg):',
        lbl_typo: 'Typography',
        lbl_layout: 'Layout Skeleton',
        lbl_surface: 'Surface Style',
        lbl_density: 'Density',
        lbl_radius: 'Border Radius',
        lbl_custom_effects: 'Custom Interactive Effect Wishes (optional)',
        ph_custom_effects: 'e.g., scroll parallax strip, terminal easter egg, interactive skill radar...',
        lbl_lang_mode: 'Language Mode',
        lbl_default_lang: 'Default Landing Language',
        lbl_modules: 'Visible Sections',
        lbl_assets: 'Assets & Logos',
        lbl_privacy: 'Public Privacy Boundaries',
        lbl_allow_phone: 'Allow phone number on public site (unchecked by default)',
        lbl_redact_terms: 'Redaction terms (press Enter to add — blocks rendering if leaked):',
        ph_redact: 'Add internal codename and press Enter...',
        lbl_ref_urls: 'Reference URLs (one per line, optional)',
        lbl_freeform_notes: 'Additional Creative Notes (optional)',
        ph_notes: 'Any extra layout, tone, or storytelling notes...',
        lbl_build_mode: 'Build Mode',
        bespoke_suggest: 'Custom wishes detected — Bespoke suggested',
        btn_copy: 'Copy JSON',
        btn_copied: 'Copied JSON',
        btn_confirm: 'Confirm & Send to AI',
        btn_confirming: 'Saving...',
        btn_download: 'Download preferences.json',
        confirmed_msg: '✓ Saved to preferences.json. Return to your AI chat to continue building.',
        offline_done: '✓ preferences.json ready — download or copy and share with your AI.',
        custom_badge: 'Custom Tuned',
      }}
    }};

    const COLOR_LABELS = {{
      background: {{ zh: '页面底色 Background', en: 'Background' }},
      surface: {{ zh: '卡片表面 Surface', en: 'Surface' }},
      text: {{ zh: '主文字 Text', en: 'Text' }},
      accent: {{ zh: '主强调色 Accent', en: 'Accent' }},
      accent_secondary: {{ zh: '辅助色 Secondary', en: 'Secondary Accent' }},
      muted: {{ zh: '次要文字 Muted', en: 'Muted Text' }},
    }};

    const TYPO_OPTIONS = [
      {{ id: 'editorial-serif', zh: '编辑部衬线', en: 'Editorial Serif', sub_zh: 'Cormorant + 无衬线中文', sub_en: 'Serif display + Sans body' }},
      {{ id: 'swiss-sans', zh: '瑞士几何无衬线', en: 'Swiss Grotesque', sub_zh: 'Space Grotesk + Inter', sub_en: 'Crisp geometric sans' }},
      {{ id: 'mono-tech', zh: '技术等宽', en: 'Mono Tech', sub_zh: 'JetBrains Mono 标题', sub_en: 'Monospace tech headers' }},
      {{ id: 'zine-display', zh: 'Zine 粗黑撞色', en: 'Zine Display', sub_zh: '高对比粗体张力', sub_en: 'Bold expressive display' }},
    ];
    const LAYOUT_OPTIONS = [
      {{ id: 'editorial', zh: '编辑部流式', en: 'Editorial Flow', sub_zh: '不对称叙事双栏', sub_en: 'Asymmetric narrative' }},
      {{ id: 'bento', zh: 'Bento 模块网格', en: 'Bento Grid', sub_zh: '分块高扫读效率', sub_en: 'Modular elevated tiles' }},
      {{ id: 'zine', zh: 'Zine 拼贴刊物', en: 'Playful Zine', sub_zh: '点阵纸 + 微倾张力', sub_en: 'Dot-grid & sticker energy' }},
      {{ id: 'minimal', zh: '极简单栏聚焦', en: 'Focused Minimal', sub_zh: '留白画廊窄栏', sub_en: 'Centered gallery focus' }},
    ];
    const SURFACE_OPTIONS = [
      {{ id: 'minimal', zh: '极简无框', en: 'Minimal', sub_zh: '克制细线无阴影', sub_en: 'Flat & airy' }},
      {{ id: 'elevated', zh: '柔和浮雕', en: 'Elevated', sub_zh: '轻盈投影层次', sub_en: 'Soft elevation' }},
      {{ id: 'bordered', zh: '锐利边框', en: 'Bordered', sub_zh: '清晰 1px 结构线', sub_en: 'Crisp 1px borders' }},
      {{ id: 'brutalist', zh: '硬核粗框', en: 'Brutalist', sub_zh: '2px 粗框 + 硬偏移阴影', sub_en: '2px ink + hard shadow' }},
    ];
    const DENSITY_OPTIONS = [
      {{ id: 'compact', zh: '紧凑高密度', en: 'Compact', sub_zh: '单屏信息更多', sub_en: 'Tighter rhythm' }},
      {{ id: 'balanced', zh: '均衡标准', en: 'Balanced', sub_zh: '推荐通用节奏', sub_en: 'Recommended pace' }},
      {{ id: 'airy', zh: '宽裕呼吸感', en: 'Airy', sub_zh: '画廊级大留白', sub_en: 'Generous whitespace' }},
    ];
    const EFFECT_OPTIONS = [
      {{ id: 'slot-machine', icon: '🎰', zh: '老虎机滚轮', en: 'Slot Machine', desc_zh: '首屏亮点标签点击摇一摇抽换', desc_en: 'Clickable highlight reel in Hero' }},
      {{ id: 'pull-lamp', icon: '🏮', zh: '物理拉绳拉灯', en: 'Pull Lamp', desc_zh: '右上角拉绳一键切换昼夜光晕', desc_en: 'Hanging cord toggles day/night glow' }},
      {{ id: 'custom-cursor', icon: '✨', zh: '定制光标', en: 'Custom Cursor', desc_zh: '桌面端平滑跟随圆环（自动避让触屏）', desc_en: 'Smooth desktop ring cursor' }},
      {{ id: 'stamp', icon: '💮', zh: '专属印章', en: 'Ink Stamp', desc_zh: '右下角印章按钮，点击卡片盖红印', desc_en: 'Click cards to stamp personal seal' }},
      {{ id: 'polaroid-gallery', icon: '🎞️', zh: '拍立得画廊', en: 'Polaroid Wall', desc_zh: '相纸白边与微倾角互动作品墙', desc_en: 'Tilted white-frame photo wall' }},
      {{ id: 'scroll-progress', icon: '📊', zh: '阅读进度光带', en: 'Scroll Progress', desc_zh: '顶部极细进度条 + 左下角百分比标', desc_en: 'Top accent bar & scroll % badge' }},
      {{ id: 'card-tilt', icon: '🧊', zh: '3D 磁吸微倾卡片', en: '3D Card Tilt', desc_zh: '桌面端悬停经历/作品卡片 3D 视差倾斜', desc_en: 'Pointer-driven 3D tilt on cards' }},
      {{ id: 'magnetic-buttons', icon: '🧲', zh: '磁吸按钮微动效', en: 'Magnetic Buttons', desc_zh: '按钮悬停轻吸附跟随与弹性回弹', desc_en: 'Gentle pointer attraction on CTAs' }},
      {{ id: 'typewriter-headline', icon: '⌨️', zh: '打字机动态标语', en: 'Typewriter Tagline', desc_zh: '首屏高亮短语循环打字与闪烁光标', desc_en: 'Cycling typed phrases with cursor' }},
      {{ id: 'confetti-contact', icon: '🎉', zh: '联系彩蛋礼花', en: 'Confetti Contact', desc_zh: '联系方式一键复制提示 + 品牌色礼花', desc_en: 'One-click copy + confetti burst' }},
    ];
    const MODULE_OPTIONS = [
      {{ id: 'about', zh: '关于与教育', en: 'About & Edu' }},
      {{ id: 'experience', zh: '经历时间轴', en: 'Experience' }},
      {{ id: 'skills', zh: '核心能力', en: 'Skills' }},
      {{ id: 'projects', zh: '代表作品', en: 'Projects' }},
      {{ id: 'ai_qa', zh: '按需 AI 问答', en: 'On-Demand AI Q&A' }},
      {{ id: 'gallery', zh: '作品画廊', en: 'Gallery' }},
      {{ id: 'contact', zh: '联系与页脚', en: 'Contact' }},
    ];
    const ASSET_OPTIONS = [
      {{ id: 'use_portrait', zh: '展示个人肖像（关闭则显示几何简标）', en: 'Show portrait (else monogram)' }},
      {{ id: 'auto_fetch_logos', zh: '自动搜集公司 / 高校官方 Logo', en: 'Auto-fetch org & school logos' }},
      {{ id: 'use_gallery', zh: '启用作品集 / 摄影画廊图片', en: 'Include gallery images' }},
    ];

    function biText(val, lang) {{
      if (val && typeof val === 'object') {{
        return String(val[lang] || val.zh || val.en || '');
      }}
      return String(val || '');
    }}

    function deepClone(obj) {{ return JSON.parse(JSON.stringify(obj)); }}

    const INITIAL_UPLOADED = BOOT.uploaded_assets || {{ portrait: '', gallery: [], logos: [] }};
    const EXISTING_UPLOADED = EXISTING_PREF?.assets?.uploaded || {{}};

    // Initial state from existing_preferences or proposal[0]
    const firstProp = PROPOSALS[0];
    let state = {{
      uiLang: PROPOSALS_DATA.lang === 'en' ? 'en' : 'zh',
      pvLang: PROPOSALS_DATA.lang === 'en' ? 'en' : 'zh',
      pvLampDark: false,
      buildModeManual: false,
      selected_proposal_id: EXISTING_PREF?.selected_proposal_id || firstProp.id,
      theme_base: EXISTING_PREF?.theme_base || firstProp.theme_base,
      design_tokens: deepClone(EXISTING_PREF?.design_tokens || firstProp.design_tokens),
      effects: deepClone(EXISTING_PREF?.effects || firstProp.effects || []),
      custom_effects_note: EXISTING_PREF?.custom_effects_note || '',
      language: deepClone(EXISTING_PREF?.language || {{ mode: 'bilingual', default_lang: PROPOSALS_DATA.lang === 'en' ? 'en' : 'zh' }}),
      modules: deepClone(EXISTING_PREF?.modules || {{
        about: true, experience: true, skills: true, projects: true, ai_qa: true,
        gallery: Boolean(DETECTED.has_gallery || (INITIAL_UPLOADED.gallery || []).length), contact: true
      }}),
      assets: deepClone(EXISTING_PREF?.assets || {{
        use_portrait: Boolean(DETECTED.has_portrait || INITIAL_UPLOADED.portrait),
        auto_fetch_logos: true,
        use_gallery: Boolean(DETECTED.has_gallery || (INITIAL_UPLOADED.gallery || []).length)
      }}),
      uploaded: {{
        portrait: INITIAL_UPLOADED.portrait || EXISTING_UPLOADED.portrait || '',
        portraitUrl: (INITIAL_UPLOADED.portrait || EXISTING_UPLOADED.portrait)
          ? '/' + (INITIAL_UPLOADED.portrait || EXISTING_UPLOADED.portrait) : '',
        gallery: (INITIAL_UPLOADED.gallery || []).length
          ? deepClone(INITIAL_UPLOADED.gallery)
          : (EXISTING_UPLOADED.gallery || []).map(g => ({{ path: g.path, url: '/' + g.path, filename: g.path.split('/').pop(), caption: g.caption || {{ zh: '', en: '' }} }})),
        logos: (INITIAL_UPLOADED.logos || []).length
          ? deepClone(INITIAL_UPLOADED.logos)
          : (EXISTING_UPLOADED.logos || []).map(l => ({{ path: l.path, url: '/' + l.path, filename: l.path.split('/').pop(), label: l.label || '' }})),
      }},
      privacy: deepClone(EXISTING_PREF?.privacy || {{
        allow_phone: false,
        redact_terms: deepClone(DETECTED.suggested_redact_terms || [])
      }}),
      reference_urls: deepClone(EXISTING_PREF?.reference_urls || []),
      freeform_notes: EXISTING_PREF?.freeform_notes || '',
      build_mode: EXISTING_PREF?.build_mode || 'renderer',
    }};
    if (EXISTING_PREF) state.buildModeManual = true;

    function hexToRgb(hex) {{
      const clean = String(hex || '').replace('#', '');
      const full = clean.length === 3 ? clean.split('').map(c => c + c).join('') : clean;
      if (!/^[0-9a-fA-F]{{6}}$/.test(full)) return [15, 23, 42];
      return [parseInt(full.slice(0,2),16), parseInt(full.slice(2,4),16), parseInt(full.slice(4,6),16)];
    }}
    function luminance(hex) {{
      const [r, g, b] = hexToRgb(hex).map(v => {{
        const c = v / 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
      }});
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }}
    function contrastRatio(h1, h2) {{
      const l1 = luminance(h1), l2 = luminance(h2);
      return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    }}
    function mixHex(h1, h2, w1) {{
      const a = hexToRgb(h1), b = hexToRgb(h2);
      const rgb = a.map((v, i) => Math.round(v * w1 + b[i] * (1 - w1)));
      return '#' + rgb.map(v => Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0')).join('');
    }}

    function t(key) {{ return (I18N[state.uiLang] || I18N.zh)[key] || key; }}

    function maybeAutoSuggestBespoke() {{
      const wantsBespoke = Boolean(
        state.custom_effects_note.trim() ||
        state.reference_urls.length > 0 ||
        state.freeform_notes.trim()
      );
      const hintEl = document.getElementById('bespoke-hint');
      if (wantsBespoke) {{
        hintEl.textContent = t('bespoke_suggest');
        hintEl.style.display = 'inline-block';
        if (!state.buildModeManual) state.build_mode = 'bespoke';
      }} else {{
        hintEl.style.display = 'none';
        if (!state.buildModeManual) state.build_mode = 'renderer';
      }}
    }}

    function buildPayload() {{
      const assetsPayload = {{
        use_portrait: Boolean(state.assets.use_portrait),
        auto_fetch_logos: Boolean(state.assets.auto_fetch_logos),
        use_gallery: Boolean(state.assets.use_gallery),
      }};
      if (!IS_OFFLINE) {{
        assetsPayload.uploaded = {{
          portrait: state.uploaded.portrait || '',
          gallery: (state.uploaded.gallery || []).filter(g => g.path).map(g => ({{
            path: g.path,
            caption: {{ zh: (g.caption?.zh || '').trim(), en: (g.caption?.en || '').trim() }},
          }})),
          logos: (state.uploaded.logos || []).filter(l => l.path).map(l => ({{
            path: l.path,
            label: (l.label || '').trim(),
          }})),
        }};
      }}
      return {{
        selected_proposal_id: state.selected_proposal_id,
        theme_base: state.theme_base,
        design_tokens: deepClone(state.design_tokens),
        effects: [...state.effects],
        custom_effects_note: state.custom_effects_note.trim(),
        language: deepClone(state.language),
        modules: deepClone(state.modules),
        assets: assetsPayload,
        privacy: {{
          allow_phone: Boolean(state.privacy.allow_phone),
          redact_terms: [...state.privacy.redact_terms],
        }},
        reference_urls: [...state.reference_urls],
        freeform_notes: state.freeform_notes.trim(),
        build_mode: state.build_mode,
      }};
    }}

    function buildOfflineReceipt() {{
      const p = buildPayload();
      return Object.assign({{
        schema_version: 1,
        status: 'confirmed',
        confirmed_at: new Date().toISOString().replace(/\\.\\d{{3}}Z$/, 'Z'),
        proposals_sha256: BOOT.proposals_sha256 || '',
      }}, p);
    }}

    function markCustomIfChanged() {{
      const matchedProp = PROPOSALS.find(p => p.id === state.selected_proposal_id);
      if (matchedProp) {{
        const same = JSON.stringify(matchedProp.design_tokens) === JSON.stringify(state.design_tokens) &&
                     matchedProp.theme_base === state.theme_base;
        if (!same) state.selected_proposal_id = 'custom';
      }}
    }}

    function renderStaticText() {{
      document.getElementById('ui-title').textContent = t('title');
      document.getElementById('ui-subtitle').textContent = t('subtitle');
      const mb = document.getElementById('mode-badge');
      mb.textContent = IS_OFFLINE ? t('mode_offline') : t('mode_live');
      mb.classList.toggle('is-offline', IS_OFFLINE);
      document.querySelectorAll('[data-i18n]').forEach(el => {{
        el.textContent = t(el.dataset.i18n);
      }});
      document.getElementById('btn-invert-theme').textContent = t('invert_btn');
      document.getElementById('wcag-label').textContent = t('wcag_lbl');
      document.getElementById('custom-effects-note').placeholder = t('ph_custom_effects');
      document.getElementById('redact-input').placeholder = t('ph_redact');
      document.getElementById('freeform-notes-input').placeholder = t('ph_notes');
    }}

    function renderProposalsAndPresets() {{
      const grid = document.getElementById('proposal-grid');
      grid.replaceChildren();
      PROPOSALS.forEach(prop => {{
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'proposal-card' + (state.selected_proposal_id === prop.id ? ' is-selected' : '');
        const bar = document.createElement('div');
        bar.className = 'palette-bar';
        Object.values(prop.design_tokens.palette).forEach(hex => {{
          const sw = document.createElement('span');
          sw.style.background = hex;
          bar.appendChild(sw);
        }});
        const nameEl = document.createElement('div');
        nameEl.className = 'prop-name';
        nameEl.textContent = biText(prop.name, state.uiLang);
        const tagEl = document.createElement('div');
        tagEl.className = 'prop-tag';
        tagEl.textContent = biText(prop.tagline, state.uiLang);
        const ratEl = document.createElement('div');
        ratEl.className = 'prop-tag';
        ratEl.style.fontSize = '11px';
        ratEl.textContent = biText(prop.rationale, state.uiLang);
        const meta = document.createElement('div');
        meta.className = 'prop-meta';
        [prop.design_tokens.typography, prop.design_tokens.layout, ...(prop.effects || [])].forEach(lbl => {{
          const c = document.createElement('span');
          c.className = 'mini-chip';
          c.textContent = lbl;
          meta.appendChild(c);
        }});
        card.append(bar, nameEl, tagEl, ratEl, meta);
        card.addEventListener('click', () => {{
          state.selected_proposal_id = prop.id;
          state.theme_base = prop.theme_base;
          state.design_tokens = deepClone(prop.design_tokens);
          state.effects = deepClone(prop.effects || []);
          state.pvLampDark = luminance(state.design_tokens.palette.background) < 0.35;
          renderAll();
        }});
        grid.appendChild(card);
      }});

      const strip = document.getElementById('preset-strip');
      strip.replaceChildren();
      const lbl = document.createElement('span');
      lbl.style.fontSize = '12px';
      lbl.style.fontWeight = '600';
      lbl.style.color = 'var(--ui-muted)';
      lbl.textContent = t('preset_label');
      strip.appendChild(lbl);
      Object.values(PRESETS).forEach(preset => {{
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'preset-btn' + (state.theme_base === preset.id ? ' is-active' : '');
        const dot = document.createElement('span');
        dot.className = 'preset-dot';
        dot.style.background = preset.design_tokens.palette.accent;
        const txt = document.createElement('span');
        txt.textContent = biText(preset.label, state.uiLang);
        btn.append(dot, txt);
        btn.addEventListener('click', () => {{
          state.selected_proposal_id = 'custom';
          state.theme_base = preset.theme_base;
          state.design_tokens = deepClone(preset.design_tokens);
          state.effects = deepClone(preset.effects || []);
          state.pvLampDark = luminance(state.design_tokens.palette.background) < 0.35;
          renderAll();
        }});
        strip.appendChild(btn);
      }});
      if (state.selected_proposal_id === 'custom') {{
        const cb = document.createElement('span');
        cb.className = 'mini-chip';
        cb.style.background = '#e0e7ff';
        cb.style.color = '#1e40af';
        cb.textContent = t('custom_badge');
        strip.appendChild(cb);
      }}
    }}

    function renderPaletteAndTokens() {{
      const pGrid = document.getElementById('palette-grid');
      pGrid.replaceChildren();
      Object.keys(COLOR_LABELS).forEach(key => {{
        const box = document.createElement('div');
        box.className = 'color-field';
        const lbl = document.createElement('label');
        lbl.textContent = biText(COLOR_LABELS[key], state.uiLang);
        const row = document.createElement('div');
        row.className = 'color-input-row';
        const picker = document.createElement('input');
        picker.type = 'color';
        picker.value = state.design_tokens.palette[key];
        const hexIn = document.createElement('input');
        hexIn.type = 'text';
        hexIn.value = state.design_tokens.palette[key];
        picker.addEventListener('input', () => {{
          state.design_tokens.palette[key] = picker.value.toLowerCase();
          hexIn.value = picker.value.toLowerCase();
          markCustomIfChanged();
          renderContrastAndPreview();
        }});
        hexIn.addEventListener('change', () => {{
          const v = hexIn.value.trim();
          if (/^#(?:[0-9a-fA-F]{{3}}|[0-9a-fA-F]{{6}})$/.test(v)) {{
            const full = v.length === 4 ? '#' + v.slice(1).split('').map(c => c + c).join('').toLowerCase() : v.toLowerCase();
            state.design_tokens.palette[key] = full;
            picker.value = full;
            hexIn.value = full;
            markCustomIfChanged();
            renderContrastAndPreview();
          }} else {{
            hexIn.value = state.design_tokens.palette[key];
          }}
        }});
        row.append(picker, hexIn);
        box.append(lbl, row);
        pGrid.appendChild(box);
      }});

      renderSegmented('typo-grid', TYPO_OPTIONS, state.design_tokens.typography, val => {{
        state.design_tokens.typography = val;
        markCustomIfChanged();
        renderAll();
      }});
      renderSegmented('layout-grid', LAYOUT_OPTIONS, state.design_tokens.layout, val => {{
        state.design_tokens.layout = val;
        markCustomIfChanged();
        renderAll();
      }});
      renderSegmented('surface-grid', SURFACE_OPTIONS, state.design_tokens.surface_style, val => {{
        state.design_tokens.surface_style = val;
        markCustomIfChanged();
        renderAll();
      }});
      renderSegmented('density-grid', DENSITY_OPTIONS, state.design_tokens.density, val => {{
        state.design_tokens.density = val;
        markCustomIfChanged();
        renderAll();
      }});

      const rInput = document.getElementById('radius-range');
      rInput.value = state.design_tokens.radius;
      document.getElementById('radius-val').textContent = state.design_tokens.radius + 'px';
    }}

    function renderSegmented(containerId, options, activeId, onPick) {{
      const el = document.getElementById(containerId);
      el.replaceChildren();
      options.forEach(opt => {{
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'seg-btn' + (activeId === opt.id ? ' is-active' : '');
        const tEl = document.createElement('span');
        tEl.className = 'seg-title';
        tEl.textContent = state.uiLang === 'en' ? opt.en : opt.zh;
        btn.appendChild(tEl);
        if (opt.sub_zh || opt.sub_en) {{
          const sEl = document.createElement('span');
          sEl.className = 'seg-sub';
          sEl.textContent = state.uiLang === 'en' ? opt.sub_en : opt.sub_zh;
          btn.appendChild(sEl);
        }}
        btn.addEventListener('click', () => onPick(opt.id));
        el.appendChild(btn);
      }});
    }}

    function renderEffects() {{
      const el = document.getElementById('effects-grid');
      el.replaceChildren();
      EFFECT_OPTIONS.forEach(eff => {{
        const active = state.effects.includes(eff.id);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'effect-chip' + (active ? ' is-active' : '');
        const icon = document.createElement('span');
        icon.className = 'effect-icon';
        icon.textContent = eff.icon;
        const body = document.createElement('span');
        const nm = document.createElement('span');
        nm.className = 'effect-name';
        nm.textContent = state.uiLang === 'en' ? eff.en : eff.zh;
        const ds = document.createElement('span');
        ds.className = 'effect-desc';
        ds.textContent = state.uiLang === 'en' ? eff.desc_en : eff.desc_zh;
        body.append(nm, ds);
        btn.append(icon, body);
        btn.addEventListener('click', () => {{
          if (active) state.effects = state.effects.filter(x => x !== eff.id);
          else state.effects.push(eff.id);
          renderAll();
        }});
        el.appendChild(btn);
      }});
      document.getElementById('custom-effects-note').value = state.custom_effects_note;
    }}

    function fileToDataUrl(file) {{
      return new Promise((resolve, reject) => {{
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => reject(new Error('Failed to read file'));
        reader.readAsDataURL(file);
      }});
    }}

    async function handleUploadFiles(slot, fileList) {{
      const files = [...(fileList || [])];
      if (!files.length) return;
      const eb = document.getElementById('error-banner');
      eb.classList.remove('is-visible');
      for (const file of files) {{
        try {{
          const dataUrl = await fileToDataUrl(file);
          if (IS_OFFLINE) {{
            if (slot === 'portrait') {{
              state.uploaded.portrait = '';
              state.uploaded.portraitUrl = dataUrl;
              state.assets.use_portrait = true;
            }} else if (slot === 'gallery') {{
              state.uploaded.gallery.push({{ path: '', url: dataUrl, filename: file.name, caption: {{ zh: '', en: '' }} }});
              state.modules.gallery = true;
              state.assets.use_gallery = true;
            }} else if (slot === 'logos') {{
              state.uploaded.logos.push({{ path: '', url: dataUrl, filename: file.name, label: file.name.replace(/\\.[^.]+$/, '') }});
            }}
            continue;
          }}
          const resp = await fetch('/api/upload', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ slot, filename: file.name, data_url: dataUrl }}),
          }});
          const res = await resp.json();
          if (!resp.ok || res.status !== 'ok') {{
            throw new Error(res.error || 'Upload failed');
          }}
          if (slot === 'portrait') {{
            if (state.uploaded.portrait && state.uploaded.portrait !== res.path) {{
              fetch('/api/upload?path=' + encodeURIComponent(state.uploaded.portrait), {{ method: 'DELETE' }}).catch(() => {{}});
            }}
            state.uploaded.portrait = res.path;
            state.uploaded.portraitUrl = res.url;
            state.assets.use_portrait = true;
          }} else if (slot === 'gallery') {{
            state.uploaded.gallery.push({{ path: res.path, url: res.url, filename: res.filename, caption: {{ zh: '', en: '' }} }});
            state.modules.gallery = true;
            state.assets.use_gallery = true;
          }} else if (slot === 'logos') {{
            state.uploaded.logos.push({{ path: res.path, url: res.url, filename: res.filename, label: file.name.replace(/\\.[^.]+$/, '') }});
          }}
        }} catch (err) {{
          eb.textContent = String(err.message || err);
          eb.classList.add('is-visible');
        }}
      }}
      renderAll();
    }}

    async function removeUploadedItem(slot, idx) {{
      let targetPath = '';
      if (slot === 'portrait') {{
        targetPath = state.uploaded.portrait;
        state.uploaded.portrait = '';
        state.uploaded.portraitUrl = '';
      }} else if (slot === 'gallery') {{
        targetPath = state.uploaded.gallery[idx]?.path || '';
        state.uploaded.gallery.splice(idx, 1);
      }} else if (slot === 'logos') {{
        targetPath = state.uploaded.logos[idx]?.path || '';
        state.uploaded.logos.splice(idx, 1);
      }}
      if (!IS_OFFLINE && targetPath) {{
        fetch('/api/upload?path=' + encodeURIComponent(targetPath), {{ method: 'DELETE' }}).catch(() => {{}});
      }}
      renderAll();
    }}

    function renderUploads() {{
      document.getElementById('upload-offline-note').style.display = IS_OFFLINE ? 'block' : 'none';

      const pList = document.getElementById('list-portrait');
      pList.replaceChildren();
      if (state.uploaded.portraitUrl) {{
        const card = document.createElement('div');
        card.className = 'upload-item-card';
        const img = document.createElement('img');
        img.src = state.uploaded.portraitUrl;
        img.alt = 'Portrait';
        const foot = document.createElement('div');
        foot.className = 'upload-item-foot';
        const nm = document.createElement('span');
        nm.textContent = (state.uploaded.portrait || 'portrait').split('/').pop();
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.className = 'btn-mini-rm';
        rm.textContent = state.uiLang === 'en' ? 'Remove' : '移除';
        rm.addEventListener('click', () => removeUploadedItem('portrait', 0));
        foot.append(nm, rm);
        card.append(img, foot);
        pList.appendChild(card);
      }}

      const gList = document.getElementById('list-gallery');
      gList.replaceChildren();
      state.uploaded.gallery.forEach((item, idx) => {{
        const card = document.createElement('div');
        card.className = 'upload-item-card';
        const img = document.createElement('img');
        img.src = item.url;
        img.alt = item.filename || 'Gallery';
        const capZh = document.createElement('input');
        capZh.type = 'text';
        capZh.placeholder = state.uiLang === 'en' ? 'Caption (ZH)' : '中文图注';
        capZh.value = item.caption?.zh || '';
        capZh.addEventListener('input', () => {{
          item.caption = item.caption || {{ zh: '', en: '' }};
          item.caption.zh = capZh.value;
          renderContrastAndPreview();
        }});
        const capEn = document.createElement('input');
        capEn.type = 'text';
        capEn.placeholder = state.uiLang === 'en' ? 'Caption (EN)' : '英文图注';
        capEn.value = item.caption?.en || '';
        capEn.addEventListener('input', () => {{
          item.caption = item.caption || {{ zh: '', en: '' }};
          item.caption.en = capEn.value;
          renderContrastAndPreview();
        }});
        const foot = document.createElement('div');
        foot.className = 'upload-item-foot';
        const nm = document.createElement('span');
        nm.textContent = '#' + String(idx + 1).padStart(2, '0');
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.className = 'btn-mini-rm';
        rm.textContent = state.uiLang === 'en' ? 'Remove' : '删除';
        rm.addEventListener('click', () => removeUploadedItem('gallery', idx));
        foot.append(nm, rm);
        card.append(img, capZh, capEn, foot);
        gList.appendChild(card);
      }});

      const lList = document.getElementById('list-logos');
      lList.replaceChildren();
      state.uploaded.logos.forEach((item, idx) => {{
        const card = document.createElement('div');
        card.className = 'upload-item-card is-logo';
        const img = document.createElement('img');
        img.src = item.url;
        img.alt = item.label || 'Logo';
        const lblIn = document.createElement('input');
        lblIn.type = 'text';
        lblIn.placeholder = state.uiLang === 'en' ? 'Org / School name' : '机构 / 高校名称';
        lblIn.value = item.label || '';
        lblIn.addEventListener('input', () => {{ item.label = lblIn.value; }});
        const foot = document.createElement('div');
        foot.className = 'upload-item-foot';
        const nm = document.createElement('span');
        nm.textContent = (item.filename || 'logo').slice(0, 14);
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.className = 'btn-mini-rm';
        rm.textContent = state.uiLang === 'en' ? 'Remove' : '删除';
        rm.addEventListener('click', () => removeUploadedItem('logos', idx));
        foot.append(nm, rm);
        card.append(img, lblIn, foot);
        lList.appendChild(card);
      }});
    }}

    function renderContentAndPrivacy() {{
      renderSegmented('lang-mode-grid', [
        {{ id: 'bilingual', zh: '中英双语切换', en: 'Bilingual Toggle' }},
        {{ id: 'zh-only', zh: '仅中文', en: 'Chinese Only' }},
        {{ id: 'en-only', zh: '仅英文', en: 'English Only' }},
      ], state.language.mode, val => {{
        state.language.mode = val;
        if (val === 'zh-only') state.language.default_lang = 'zh';
        if (val === 'en-only') state.language.default_lang = 'en';
        state.pvLang = state.language.default_lang;
        renderAll();
      }});

      const defGroup = document.getElementById('default-lang-group');
      defGroup.style.display = state.language.mode === 'bilingual' ? 'block' : 'none';
      renderSegmented('default-lang-grid', [
        {{ id: 'zh', zh: '中文优先 (zh-CN)', en: 'Chinese First' }},
        {{ id: 'en', zh: '英文优先 (en)', en: 'English First' }},
      ], state.language.default_lang, val => {{
        state.language.default_lang = val;
        state.pvLang = val;
        renderAll();
      }});

      const mGrid = document.getElementById('modules-grid');
      mGrid.replaceChildren();
      MODULE_OPTIONS.forEach(mod => {{
        const lbl = document.createElement('label');
        lbl.className = 'check-item';
        const chk = document.createElement('input');
        chk.type = 'checkbox';
        chk.checked = Boolean(state.modules[mod.id]);
        chk.addEventListener('change', () => {{
          state.modules[mod.id] = chk.checked;
          renderContrastAndPreview();
        }});
        const sp = document.createElement('span');
        sp.textContent = state.uiLang === 'en' ? mod.en : mod.zh;
        lbl.append(chk, sp);
        mGrid.appendChild(lbl);
      }});

      const aGrid = document.getElementById('assets-grid');
      aGrid.replaceChildren();
      ASSET_OPTIONS.forEach(ast => {{
        const lbl = document.createElement('label');
        lbl.className = 'check-item';
        const chk = document.createElement('input');
        chk.type = 'checkbox';
        chk.checked = Boolean(state.assets[ast.id]);
        chk.addEventListener('change', () => {{
          state.assets[ast.id] = chk.checked;
          renderContrastAndPreview();
        }});
        const sp = document.createElement('span');
        sp.textContent = state.uiLang === 'en' ? ast.en : ast.zh;
        lbl.append(chk, sp);
        aGrid.appendChild(lbl);
      }});

      const phoneChk = document.getElementById('allow-phone-chk');
      phoneChk.checked = Boolean(state.privacy.allow_phone);
      renderRedactChips();
    }}

    function renderRedactChips() {{
      const ed = document.getElementById('redact-editor');
      const input = document.getElementById('redact-input');
      [...ed.querySelectorAll('.redact-chip')].forEach(n => n.remove());
      state.privacy.redact_terms.forEach((term, idx) => {{
        const chip = document.createElement('span');
        chip.className = 'redact-chip';
        const txt = document.createElement('span');
        txt.textContent = term;
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.textContent = '×';
        rm.addEventListener('click', () => {{
          state.privacy.redact_terms.splice(idx, 1);
          renderRedactChips();
          renderActionBar();
        }});
        chip.append(txt, rm);
        ed.insertBefore(chip, input);
      }});
    }}

    function renderBuildAndRefs() {{
      document.getElementById('ref-urls-input').value = state.reference_urls.join('\\n');
      document.getElementById('freeform-notes-input').value = state.freeform_notes;
      maybeAutoSuggestBespoke();
      renderSegmented('build-mode-grid', [
        {{
          id: 'renderer',
          zh: 'render_portfolio.py 自定义 Token 渲染',
          en: 'render_portfolio.py Token Renderer',
          sub_zh: '零依赖、确定性审计、可重复维护 JSON',
          sub_en: 'Deterministic, fast & schema-driven'
        }},
        {{
          id: 'bespoke',
          zh: 'Agent 手工精雕 + --audit-only',
          en: 'Agent Bespoke + --audit-only',
          sub_zh: '专属定制版式与复杂原创交互动画',
          sub_en: 'Custom hand-crafted layout & animations'
        }},
      ], state.build_mode, val => {{
        state.buildModeManual = true;
        state.build_mode = val;
        renderBuildAndRefs();
        renderActionBar();
      }});
    }}

    let slotIdx = 0;
    let pvTypeTimer = 0;
    function renderContrastAndPreview() {{
      window.clearTimeout(pvTypeTimer);
      const pal = state.design_tokens.palette;
      const ratio = contrastRatio(pal.text, pal.background);
      const badge = document.getElementById('wcag-badge');
      const level = ratio >= 7 ? 'AAA' : ratio >= 4.5 ? 'AA' : 'Low';
      badge.textContent = ratio.toFixed(2) + ':1 · ' + level;
      badge.className = 'wcag-pill ' + (level === 'AAA' ? 'wcag-aaa' : level === 'AA' ? 'wcag-aa' : 'wcag-low');

      const vp = document.getElementById('mini-viewport');
      const isNight = state.effects.includes('pull-lamp') && state.pvLampDark;
      const bg = isNight && luminance(pal.background) >= 0.35 ? '#151418' : (isNight === false && luminance(pal.background) < 0.35 && state.effects.includes('pull-lamp') ? '#f6f3ec' : pal.background);
      const isDark = luminance(bg) < 0.35;
      const surf = isNight && luminance(pal.surface) >= 0.35 ? '#1e1c22' : (bg !== pal.background ? '#ffffff' : pal.surface);
      const txt = bg !== pal.background ? (isDark ? '#f3efe6' : '#141519') : pal.text;
      const muted = bg !== pal.background ? (isDark ? '#aea69b' : '#5b5954') : pal.muted;
      const acc = pal.accent;
      const btnText = contrastRatio(acc, '#ffffff') >= contrastRatio(acc, '#0e0f12') ? '#ffffff' : '#0e0f12';
      const line = mixHex(txt, bg, isDark ? 0.16 : 0.13);
      const accSoft = mixHex(acc, bg, isDark ? 0.24 : 0.14);

      vp.style.setProperty('--pv-bg', bg);
      vp.style.setProperty('--pv-surface', surf);
      vp.style.setProperty('--pv-text', txt);
      vp.style.setProperty('--pv-muted', muted);
      vp.style.setProperty('--pv-accent', acc);
      vp.style.setProperty('--pv-accent-2', pal.accent_secondary);
      vp.style.setProperty('--pv-accent-soft', accSoft);
      vp.style.setProperty('--pv-btn-text', btnText);
      vp.style.setProperty('--pv-line', line);
      vp.style.setProperty('--pv-ink', txt);
      vp.style.setProperty('--pv-radius', state.design_tokens.radius + 'px');
      vp.style.setProperty('--pv-btn-radius', Math.round(state.design_tokens.radius * 0.65) + 'px');

      const padMap = {{ compact: '12px', balanced: '18px', airy: '24px' }};
      const gapMap = {{ compact: '10px', balanced: '14px', airy: '20px' }};
      vp.style.setProperty('--pv-pad', padMap[state.design_tokens.density] || '18px');
      vp.style.setProperty('--pv-gap', gapMap[state.design_tokens.density] || '14px');

      const typoMap = {{
        'editorial-serif': "Georgia, 'Times New Roman', serif",
        'swiss-sans': "'Space Grotesk', Inter, 'Noto Sans SC', sans-serif",
        'mono-tech': "'JetBrains Mono', ui-monospace, Menlo, monospace",
        'zine-display': "'Space Grotesk', Impact, 'Noto Sans SC', sans-serif",
      }};
      vp.style.backgroundColor = bg;
      vp.style.color = txt;
      vp.className = 'mini-viewport surf-' + state.design_tokens.surface_style + ' lay-' + state.design_tokens.layout +
        (state.design_tokens.layout === 'zine' ? ' is-zine-dots' : '');

      const langBtn = document.getElementById('pv-lang-toggle');
      langBtn.style.display = state.language.mode === 'bilingual' ? 'inline-flex' : 'none';
      const L = state.language.mode === 'zh-only' ? 'zh' : state.language.mode === 'en-only' ? 'en' : state.pvLang;

      vp.replaceChildren();

      // Scroll progress preview bar
      if (state.effects.includes('scroll-progress')) {{
        const spBar = document.createElement('div');
        spBar.className = 'mini-scroll-bar';
        const spFill = document.createElement('div');
        spFill.className = 'mini-scroll-fill';
        spBar.appendChild(spFill);
        const spPill = document.createElement('div');
        spPill.className = 'mini-scroll-pill';
        spPill.textContent = '58%';
        vp.append(spBar, spPill);
      }}

      // Nav
      const nav = document.createElement('div');
      nav.className = 'mini-nav';
      const wm = document.createElement('span');
      wm.className = 'mini-wordmark';
      wm.style.fontFamily = typoMap[state.design_tokens.typography];
      wm.textContent = biText(CANDIDATE.name, L) || 'Lin Ming';
      const links = document.createElement('div');
      links.className = 'mini-nav-links';
      MODULE_OPTIONS.filter(m => state.modules[m.id] && m.id !== 'ai_qa' && m.id !== 'gallery').slice(0, 4).forEach(m => {{
        const a = document.createElement('span');
        a.textContent = L === 'en' ? m.en : m.zh;
        links.appendChild(a);
      }});
      nav.append(wm, links);
      if (state.language.mode === 'bilingual') {{
        const lp = document.createElement('span');
        lp.className = 'mini-lang-pill';
        lp.textContent = L === 'en' ? 'EN / 中' : '中 / EN';
        nav.appendChild(lp);
      }}
      vp.appendChild(nav);

      // Pull lamp
      if (state.effects.includes('pull-lamp')) {{
        const glow = document.createElement('div');
        glow.className = 'mini-lamp-glow';
        glow.style.opacity = isDark ? '1' : '0';
        const lampBtn = document.createElement('button');
        lampBtn.type = 'button';
        lampBtn.className = 'mini-lamp';
        lampBtn.title = L === 'en' ? 'Click to pull lamp' : '点击拉灯切换昼夜';
        const cord = document.createElement('span');
        cord.className = 'mini-lamp-cord';
        const bulb = document.createElement('span');
        bulb.className = 'mini-lamp-bulb';
        lampBtn.append(cord, bulb);
        lampBtn.addEventListener('click', e => {{
          e.stopPropagation();
          state.pvLampDark = !state.pvLampDark;
          renderContrastAndPreview();
        }});
        vp.append(glow, lampBtn);
      }}

      // Content
      const content = document.createElement('div');
      content.className = 'mini-content';

      const heroGrid = document.createElement('div');
      heroGrid.className = 'mini-hero-grid' + (state.design_tokens.layout === 'minimal' ? ' is-minimal' : '');

      const heroCard = document.createElement('div');
      heroCard.className = 'mini-card';
      const ey = document.createElement('div');
      ey.className = 'mini-eyebrow';
      ey.textContent = biText(CANDIDATE.role, L);
      const hl = document.createElement('div');
      hl.className = 'mini-headline';
      hl.style.fontFamily = typoMap[state.design_tokens.typography];
      hl.textContent = biText(CANDIDATE.headline, L);
      const sub = document.createElement('p');
      sub.className = 'mini-sub';
      sub.textContent = (biText(CANDIDATE.name, L) + ' · ' + biText(CANDIDATE.role, L));

      heroCard.append(ey, hl, sub);

      // Typewriter dynamic tagline preview
      if (state.effects.includes('typewriter-headline')) {{
        const twPhrases = [
          biText(CANDIDATE.role, L) || 'Product & Analytics',
          ...(CANDIDATE.orgs || []).slice(0, 2).map(o => biText(o, L)),
        ].filter(Boolean);
        const tw = document.createElement('div');
        tw.className = 'mini-typewriter';
        const twPrefix = document.createElement('span');
        twPrefix.style.color = 'var(--pv-accent)';
        twPrefix.textContent = '›';
        const twSpan = document.createElement('span');
        twSpan.textContent = twPhrases[0] || 'Portfolio';
        const twCaret = document.createElement('span');
        twCaret.className = 'mini-tw-caret';
        tw.append(twPrefix, twSpan, twCaret);
        heroCard.appendChild(tw);

        let pIdx = 0, cIdx = 0, del = false;
        const tickTw = () => {{
          if (!twSpan.isConnected) return;
          const phrase = twPhrases[pIdx % twPhrases.length] || '';
          if (!del) {{
            cIdx = Math.min(phrase.length, cIdx + 1);
            twSpan.textContent = phrase.slice(0, cIdx);
            if (cIdx >= phrase.length) {{ del = true; pvTypeTimer = window.setTimeout(tickTw, 1200); return; }}
            pvTypeTimer = window.setTimeout(tickTw, 65);
          }} else {{
            cIdx = Math.max(0, cIdx - 1);
            twSpan.textContent = phrase.slice(0, cIdx);
            if (cIdx <= 0) {{ del = false; pIdx = (pIdx + 1) % twPhrases.length; pvTypeTimer = window.setTimeout(tickTw, 250); return; }}
            pvTypeTimer = window.setTimeout(tickTw, 35);
          }}
        }};
        pvTypeTimer = window.setTimeout(tickTw, 400);
      }}

      // Slot machine widget
      if (state.effects.includes('slot-machine')) {{
        const items = (CANDIDATE.orgs || ['Product', 'Analytics', 'Prototype']).map(o => biText(o, L));
        if (!items.length) items.push('Portfolio');
        const slot = document.createElement('div');
        slot.className = 'mini-slot';
        const val = document.createElement('span');
        val.className = 'mini-slot-val';
        val.textContent = items[slotIdx % items.length];
        const sBtn = document.createElement('button');
        sBtn.type = 'button';
        sBtn.className = 'mini-slot-btn';
        sBtn.textContent = L === 'en' ? '🎰 Spin' : '🎰 摇一摇';
        sBtn.addEventListener('click', e => {{
          e.stopPropagation();
          slotIdx = (slotIdx + 1) % items.length;
          val.textContent = items[slotIdx];
        }});
        slot.append(val, sBtn);
        heroCard.appendChild(slot);
      }}

      const cta = document.createElement('div');
      cta.className = 'mini-cta-row';
      cta.style.marginTop = '10px';
      const b1 = document.createElement('span');
      b1.className = 'mini-btn';
      b1.textContent = L === 'en' ? 'Experience' : '查看经历';
      const b2 = document.createElement('span');
      b2.className = 'mini-btn sec';
      b2.textContent = L === 'en' ? 'Projects' : '代表作品';
      cta.append(b1, b2);
      if (state.effects.includes('confetti-contact')) {{
        const cBtn = document.createElement('button');
        cBtn.type = 'button';
        cBtn.className = 'mini-confetti-btn';
        cBtn.textContent = L === 'en' ? '🎉 Copy Email' : '🎉 复制邮箱';
        cBtn.addEventListener('click', e => {{
          e.stopPropagation();
          const rect = vp.getBoundingClientRect();
          const bRect = cBtn.getBoundingClientRect();
          const ox = bRect.left - rect.left + bRect.width / 2;
          const oy = bRect.top - rect.top + bRect.height / 2;
          const colors = [acc, pal.accent_secondary, '#facc15', '#34d399'];
          for (let i = 0; i < 12; i++) {{
            const dot = document.createElement('span');
            dot.className = 'mini-confetti-dot';
            dot.style.background = colors[i % colors.length];
            dot.style.left = ox + 'px';
            dot.style.top = oy + 'px';
            vp.appendChild(dot);
            const ang = (Math.PI * 2 * i) / 12;
            const d = 22 + Math.random() * 26;
            requestAnimationFrame(() => {{
              dot.style.transform = `translate(${{(Math.cos(ang)*d).toFixed(1)}}px, ${{(Math.sin(ang)*d - 8).toFixed(1)}}px) rotate(120deg)`;
              dot.style.opacity = '0';
            }});
            window.setTimeout(() => dot.remove(), 600);
          }}
        }});
        cta.appendChild(cBtn);
      }}
      if (state.effects.includes('magnetic-buttons')) {{
        [b1, b2].forEach(btn => {{
          btn.style.transition = 'transform 0.2s cubic-bezier(0.22,1,0.36,1)';
          btn.addEventListener('mousemove', e => {{
            const r = btn.getBoundingClientRect();
            const dx = ((e.clientX - r.left) / r.width - 0.5) * 8;
            const dy = ((e.clientY - r.top) / r.height - 0.5) * 6;
            btn.style.transform = `translate(${{dx.toFixed(1)}}px, ${{dy.toFixed(1)}}px)`;
          }});
          btn.addEventListener('mouseleave', () => {{ btn.style.transform = ''; }});
        }});
      }}
      heroCard.appendChild(cta);

      const stats = document.createElement('div');
      stats.className = 'mini-stats';
      (CANDIDATE.stats || []).slice(0, 3).forEach(st => {{
        const cell = document.createElement('div');
        const v = document.createElement('span');
        v.className = 'mini-stat-v';
        v.style.fontFamily = typoMap[state.design_tokens.typography];
        v.textContent = String(st.value || '');
        const l = document.createElement('span');
        l.className = 'mini-stat-l';
        l.textContent = biText(st.label, L);
        cell.append(v, l);
        stats.appendChild(cell);
      }});
      heroCard.appendChild(stats);
      heroGrid.appendChild(heroCard);

      if (state.design_tokens.layout !== 'minimal') {{
        const rightCard = document.createElement('div');
        rightCard.className = 'mini-monogram';
        const rk = document.createElement('div');
        rk.className = 'mini-eyebrow';
        rk.textContent = state.assets.use_portrait ? (L === 'en' ? 'PORTRAIT' : '个人肖像') : 'MONOGRAM';
        let visualEl;
        if (state.assets.use_portrait && state.uploaded.portraitUrl) {{
          visualEl = document.createElement('img');
          visualEl.className = 'mini-portrait-img';
          visualEl.src = state.uploaded.portraitUrl;
          visualEl.alt = biText(CANDIDATE.name, L) || 'Portrait';
        }} else {{
          visualEl = document.createElement('div');
          visualEl.className = 'mini-glyph';
          visualEl.style.fontFamily = typoMap[state.design_tokens.typography];
          const nm = biText(CANDIDATE.name, 'en') || 'LM';
          visualEl.textContent = state.assets.use_portrait ? '🖼️' : nm.split(/\\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase();
        }}
        const orgs = document.createElement('div');
        orgs.className = 'mini-orgs';
        (CANDIDATE.orgs || []).slice(0, 3).forEach(o => {{
          const op = document.createElement('span');
          op.className = 'mini-org-pill';
          op.textContent = biText(o, L);
          orgs.appendChild(op);
        }});
        rightCard.append(rk, visualEl, orgs);
        if (state.effects.includes('card-tilt')) {{
          rightCard.style.transition = 'transform 0.2s ease';
          rightCard.addEventListener('mousemove', e => {{
            const r = rightCard.getBoundingClientRect();
            const rx = ((e.clientX - r.left) / r.width - 0.5) * 8;
            const ry = ((e.clientY - r.top) / r.height - 0.5) * -8;
            rightCard.style.transform = `perspective(500px) rotateX(${{ry.toFixed(1)}}deg) rotateY(${{rx.toFixed(1)}}deg)`;
          }});
          rightCard.addEventListener('mouseleave', () => {{ rightCard.style.transform = ''; }});
        }}
        heroGrid.appendChild(rightCard);
      }}
      if (state.effects.includes('card-tilt')) {{
        heroCard.style.transition = 'transform 0.2s ease';
        heroCard.addEventListener('mousemove', e => {{
          const r = heroCard.getBoundingClientRect();
          const rx = ((e.clientX - r.left) / r.width - 0.5) * 6;
          const ry = ((e.clientY - r.top) / r.height - 0.5) * -6;
          heroCard.style.transform = `perspective(600px) rotateX(${{ry.toFixed(1)}}deg) rotateY(${{rx.toFixed(1)}}deg)`;
        }});
        heroCard.addEventListener('mouseleave', () => {{ heroCard.style.transform = ''; }});
      }}
      content.appendChild(heroGrid);

      // Polaroid / Gallery preview (uses real uploaded photos if available)
      if (state.effects.includes('polaroid-gallery') || (state.modules.gallery && state.assets.use_gallery)) {{
        const pWrap = document.createElement('div');
        pWrap.className = 'mini-polaroids';
        const realGallery = state.uploaded.gallery || [];
        if (realGallery.length) {{
          realGallery.slice(0, 3).forEach((g, idx) => {{
            const item = document.createElement('div');
            item.className = 'mini-polaroid';
            const im = document.createElement('div');
            im.className = 'mini-polaroid-img';
            const imgEl = document.createElement('img');
            imgEl.src = g.url;
            imgEl.alt = g.filename || 'Gallery';
            im.appendChild(imgEl);
            const cp = document.createElement('div');
            cp.textContent = biText(g.caption, L) || ('0' + (idx + 1));
            item.append(im, cp);
            pWrap.appendChild(item);
          }});
        }} else {{
          ['01 · Fieldwork', '02 · Prototype', '03 · Showcase'].forEach(cap => {{
            const item = document.createElement('div');
            item.className = 'mini-polaroid';
            const im = document.createElement('div');
            im.className = 'mini-polaroid-img';
            const cp = document.createElement('div');
            cp.textContent = cap;
            item.append(im, cp);
            pWrap.appendChild(item);
          }});
        }}
        content.appendChild(pWrap);
      }}

      vp.appendChild(content);

      // Stamp interactive preview
      if (state.effects.includes('stamp')) {{
        const stBtn = document.createElement('button');
        stBtn.type = 'button';
        stBtn.className = 'mini-stamp-dock';
        stBtn.textContent = L === 'en' ? '💮 Click preview to stamp' : '💮 点击预览盖章';
        vp.appendChild(stBtn);
        vp.onclick = e => {{
          if (e.target.closest('button')) return;
          const rect = vp.getBoundingClientRect();
          const seal = document.createElement('div');
          seal.className = 'mini-stamp-seal';
          seal.style.left = (e.clientX - rect.left) + 'px';
          seal.style.top = (e.clientY - rect.top) + 'px';
          seal.textContent = (biText(CANDIDATE.name, 'en') || 'VERIFIED').toUpperCase();
          vp.appendChild(seal);
        }};
      }} else {{
        vp.onclick = null;
      }}

      // Custom cursor preview ring
      if (state.effects.includes('custom-cursor')) {{
        const ring = document.createElement('div');
        ring.className = 'mini-cursor-ring';
        vp.appendChild(ring);
        vp.onmousemove = e => {{
          const rect = vp.getBoundingClientRect();
          ring.style.left = (e.clientX - rect.left) + 'px';
          ring.style.top = (e.clientY - rect.top) + 'px';
        }};
      }} else {{
        vp.onmousemove = null;
      }}

      const activeMods = MODULE_OPTIONS.filter(m => state.modules[m.id]).length;
      const metaBar = document.getElementById('preview-meta-bar');
      metaBar.textContent = `${{state.theme_base}} · ${{state.design_tokens.layout}} · ${{state.design_tokens.typography}} · ${{activeMods}}/7 modules · ${{state.privacy.redact_terms.length}} redacts`;
    }}

    function renderActionBar() {{
      const sum = document.getElementById('action-summary');
      sum.textContent = `${{state.theme_base}} | ${{state.design_tokens.layout}} | ${{state.design_tokens.typography}} | r=${{state.design_tokens.radius}}px | ${{state.effects.length}} effects | ${{state.build_mode}}`;

      const btns = document.getElementById('action-buttons');
      btns.replaceChildren();

      const copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'btn-ui';
      copyBtn.textContent = t('btn_copy');
      copyBtn.addEventListener('click', async () => {{
        const txt = JSON.stringify(buildOfflineReceipt(), null, 2);
        try {{
          await navigator.clipboard.writeText(txt);
          copyBtn.textContent = t('btn_copied');
          setTimeout(() => {{ copyBtn.textContent = t('btn_copy'); }}, 1600);
        }} catch (_) {{
          window.prompt('Copy JSON:', txt);
        }}
      }});
      btns.appendChild(copyBtn);

      if (IS_OFFLINE) {{
        const dlBtn = document.createElement('button');
        dlBtn.type = 'button';
        dlBtn.className = 'btn-ui primary';
        dlBtn.textContent = t('btn_download');
        dlBtn.addEventListener('click', () => {{
          const blob = new Blob([JSON.stringify(buildOfflineReceipt(), null, 2) + '\\n'], {{ type: 'application/json' }});
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = 'preferences.json';
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
          const cb = document.getElementById('confirm-banner');
          cb.textContent = t('offline_done');
          cb.classList.add('is-visible');
        }});
        btns.appendChild(dlBtn);
      }} else {{
        const cfBtn = document.createElement('button');
        cfBtn.type = 'button';
        cfBtn.className = 'btn-ui primary';
        cfBtn.textContent = t('btn_confirm');
        cfBtn.addEventListener('click', async () => {{
          const eb = document.getElementById('error-banner');
          const cb = document.getElementById('confirm-banner');
          eb.classList.remove('is-visible');
          cfBtn.disabled = true;
          cfBtn.textContent = t('btn_confirming');
          try {{
            const resp = await fetch('/api/confirm', {{
              method: 'POST',
              headers: {{ 'Content-Type': 'application/json' }},
              body: JSON.stringify(buildPayload()),
            }});
            const res = await resp.json();
            if (!resp.ok || res.status !== 'ok') {{
              throw new Error(res.error || 'Confirm failed');
            }}
            cb.textContent = t('confirmed_msg');
            cb.classList.add('is-visible');
          }} catch (err) {{
            eb.textContent = String(err.message || err);
            eb.classList.add('is-visible');
          }} finally {{
            cfBtn.disabled = false;
            cfBtn.textContent = t('btn_confirm');
          }}
        }});
        btns.appendChild(cfBtn);
      }}
    }}

    function renderAll() {{
      renderStaticText();
      renderProposalsAndPresets();
      renderPaletteAndTokens();
      renderEffects();
      renderUploads();
      renderContentAndPrivacy();
      renderBuildAndRefs();
      renderContrastAndPreview();
      renderActionBar();
    }}

    function bindDropzone(dzId, inputId, slot) {{
      const dz = document.getElementById(dzId);
      const inp = document.getElementById(inputId);
      if (!dz || !inp) return;
      dz.addEventListener('click', () => inp.click());
      dz.addEventListener('keydown', e => {{
        if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); inp.click(); }}
      }});
      inp.addEventListener('change', () => {{
        handleUploadFiles(slot, inp.files);
        inp.value = '';
      }});
      dz.addEventListener('dragover', e => {{ e.preventDefault(); dz.classList.add('is-dragover'); }});
      dz.addEventListener('dragleave', () => dz.classList.remove('is-dragover'));
      dz.addEventListener('drop', e => {{
        e.preventDefault();
        dz.classList.remove('is-dragover');
        handleUploadFiles(slot, e.dataTransfer?.files);
      }});
    }}
    bindDropzone('dz-portrait', 'file-portrait', 'portrait');
    bindDropzone('dz-gallery', 'file-gallery', 'gallery');
    bindDropzone('dz-logos', 'file-logos', 'logos');

    // Bind persistent inputs
    document.querySelectorAll('.panel-head').forEach(head => {{
      head.addEventListener('click', () => {{
        head.closest('.panel-card')?.classList.toggle('is-collapsed');
      }});
    }});
    document.getElementById('btn-ui-lang').addEventListener('click', () => {{
      state.uiLang = state.uiLang === 'zh' ? 'en' : 'zh';
      state.pvLang = state.uiLang;
      renderAll();
    }});
    document.getElementById('pv-lang-toggle').addEventListener('click', () => {{
      state.pvLang = state.pvLang === 'zh' ? 'en' : 'zh';
      renderContrastAndPreview();
    }});
    document.getElementById('btn-invert-theme').addEventListener('click', () => {{
      const isDark = luminance(state.design_tokens.palette.background) < 0.35;
      if (isDark) {{
        state.design_tokens.palette.background = '#f8fafc';
        state.design_tokens.palette.surface = '#ffffff';
        state.design_tokens.palette.text = '#0f172a';
        state.design_tokens.palette.muted = '#475569';
      }} else {{
        state.design_tokens.palette.background = '#0e0f12';
        state.design_tokens.palette.surface = '#17191f';
        state.design_tokens.palette.text = '#f3efe6';
        state.design_tokens.palette.muted = '#a29d93';
      }}
      state.selected_proposal_id = 'custom';
      state.pvLampDark = !isDark;
      renderAll();
    }});
    document.getElementById('radius-range').addEventListener('input', e => {{
      state.design_tokens.radius = Number(e.target.value);
      document.getElementById('radius-val').textContent = state.design_tokens.radius + 'px';
      markCustomIfChanged();
      renderContrastAndPreview();
      renderActionBar();
    }});
    document.getElementById('custom-effects-note').addEventListener('input', e => {{
      state.custom_effects_note = e.target.value;
      renderBuildAndRefs();
      renderActionBar();
    }});
    document.getElementById('allow-phone-chk').addEventListener('change', e => {{
      state.privacy.allow_phone = e.target.checked;
      renderActionBar();
    }});
    document.getElementById('redact-input').addEventListener('keydown', e => {{
      if (e.key === 'Enter' || e.key === ',') {{
        e.preventDefault();
        const val = e.target.value.replace(/,/g, '').trim();
        if (val && !state.privacy.redact_terms.includes(val)) {{
          state.privacy.redact_terms.push(val);
          renderRedactChips();
          renderActionBar();
        }}
        e.target.value = '';
      }}
    }});
    document.getElementById('ref-urls-input').addEventListener('input', e => {{
      state.reference_urls = e.target.value.split(/\\n+/).map(s => s.trim()).filter(Boolean);
      renderBuildAndRefs();
      renderActionBar();
    }});
    document.getElementById('freeform-notes-input').addEventListener('input', e => {{
      state.freeform_notes = e.target.value;
      renderBuildAndRefs();
      renderActionBar();
    }});

    renderAll();
  }})();
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------- HTTP Server

class StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        RequestHandlerClass: type,
        *,
        work_dir: Path,
        lock_file: Path,
        idle_timeout: int,
    ) -> None:
        self.work_dir = work_dir
        self.lock_file = lock_file
        self.idle_timeout = idle_timeout
        self.last_activity = time.time()
        self.actual_port = server_address[1]
        super().__init__(server_address, RequestHandlerClass)
        self.actual_port = int(self.server_address[1])


class StudioRequestHandler(BaseHTTPRequestHandler):
    server: StudioHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep stdout/stderr clean for CLI callers

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html_text: str) -> None:
        body = html_text.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _check_host_origin(self) -> bool:
        host = (self.headers.get('Host') or '').lower()
        if host.startswith('[') or host.count(':') == 1:
            host = re.sub(r':\d+$', '', host)
        if host not in ALLOWED_HOSTS:
            self._send_json(403, {'error': 'Forbidden Host header'})
            return False
        origin = self.headers.get('Origin')
        if origin is not None:
            try:
                origin_host = (urllib.parse.urlsplit(origin).hostname or '').lower()
            except ValueError:
                origin_host = ''
            if origin_host not in ALLOWED_HOSTS:
                self._send_json(403, {'error': 'Forbidden Origin header'})
                return False
        self.server.last_activity = time.time()
        return True

    def do_GET(self) -> None:
        if not self._check_host_origin():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == '/api/health':
            try:
                _, has_file, sha = load_proposals_bundle(self.server.work_dir)
                confirmed = read_confirmed_preferences(self.server.work_dir, expected_sha256=sha) is not None
            except ValueError as exc:
                self._send_json(500, {'status': 'error', 'error': str(exc)})
                return
            self._send_json(200, {
                'status': 'ok',
                'service': 'preference_ui',
                'pid': os.getpid(),
                'port': self.server.actual_port,
                'work_dir': str(self.server.work_dir),
                'has_proposals_file': has_file,
                'confirmed': confirmed,
            })
            return

        if path == '/api/proposals':
            try:
                proposals_data, has_file, sha = load_proposals_bundle(self.server.work_dir)
            except ValueError as exc:
                self._send_json(400, {'error': str(exc)})
                return
            existing_pref = read_confirmed_preferences(self.server.work_dir, expected_sha256=sha)
            self._send_json(200, {
                'proposals_data': proposals_data,
                'has_proposals_file': has_file,
                'proposals_sha256': sha,
                'presets': PRESETS,
                'existing_preferences': existing_pref,
                'uploaded_assets': scan_uploaded_assets(self.server.work_dir, existing_pref),
            })
            return

        if path.startswith('/uploads/'):
            rel_path = urllib.parse.unquote(path.lstrip('/'))
            try:
                target = _safe_upload_target(self.server.work_dir, rel_path)
            except ValueError:
                self._send_json(403, {'error': 'Invalid upload path'})
                return
            if not target.is_file():
                self._send_json(404, {'error': 'Uploaded file not found'})
                return
            mime = EXT_TO_MIME.get(target.suffix.lower())
            if not mime:
                self._send_json(403, {'error': 'Unsupported file type'})
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if mime == 'image/svg+xml':
                self.send_header('Content-Security-Policy', 'sandbox')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == '/' or path == '/index.html':
            try:
                proposals_data, has_file, sha = load_proposals_bundle(self.server.work_dir)
            except ValueError as exc:
                self._send_html(500, f'<h1>Invalid proposals.json</h1><pre>{exc}</pre>')
                return
            existing_pref = read_confirmed_preferences(self.server.work_dir, expected_sha256=sha)
            bootstrap = {
                'proposals_data': proposals_data,
                'has_proposals_file': has_file,
                'proposals_sha256': sha,
                'presets': PRESETS,
                'existing_preferences': existing_pref,
                'uploaded_assets': scan_uploaded_assets(self.server.work_dir, existing_pref),
            }
            self._send_html(200, build_studio_html(bootstrap, offline_mode=False))
            return

        self._send_json(404, {'error': 'Not found'})

    def do_DELETE(self) -> None:
        if not self._check_host_origin():
            return
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != '/api/upload':
            self._send_json(404, {'error': 'Not found'})
            return
        qs = urllib.parse.parse_qs(parsed.query)
        rel_path = (qs.get('path') or [''])[0]
        try:
            deleted = delete_uploaded_asset(self.server.work_dir, rel_path)
        except ValueError as exc:
            self._send_json(400, {'error': str(exc)})
            return
        self._send_json(200, {'status': 'ok', 'deleted': deleted})

    def do_POST(self) -> None:
        if not self._check_host_origin():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        max_allowed = MAX_UPLOAD_BODY_BYTES if path == '/api/upload' else MAX_BODY_BYTES
        raw_len = self.headers.get('Content-Length')
        if raw_len is not None:
            try:
                length = int(raw_len)
            except ValueError:
                self._send_json(400, {'error': 'Invalid Content-Length'})
                return
            if length < 0 or length > max_allowed:
                self._send_json(413, {'error': f'Payload exceeds {max_allowed} bytes'})
                return
            raw_body = self.rfile.read(length)
        else:
            raw_body = b''

        if path == '/api/upload':
            try:
                payload = json.loads(raw_body.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {'error': f'Invalid JSON body: {exc}'})
                return
            if not isinstance(payload, dict):
                self._send_json(400, {'error': 'Payload must be an object'})
                return
            try:
                res = save_uploaded_asset(
                    self.server.work_dir,
                    str(payload.get('slot') or '').strip(),
                    str(payload.get('filename') or 'asset'),
                    str(payload.get('data_url') or ''),
                )
            except ValueError as exc:
                self._send_json(400, {'error': str(exc)})
                return
            self._send_json(200, res)
            return

        if path == '/api/upload/delete':
            try:
                payload = json.loads(raw_body.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {'error': f'Invalid JSON body: {exc}'})
                return
            rel_path = str(payload.get('path') or '') if isinstance(payload, dict) else ''
            try:
                deleted = delete_uploaded_asset(self.server.work_dir, rel_path)
            except ValueError as exc:
                self._send_json(400, {'error': str(exc)})
                return
            self._send_json(200, {'status': 'ok', 'deleted': deleted})
            return

        if path == '/api/shutdown':
            self._send_json(200, {'status': 'ok'})

            def _stop() -> None:
                time.sleep(0.15)
                release_lock(self.server.lock_file)
                self.server.shutdown()

            threading.Thread(target=_stop, daemon=True).start()
            return

        if path == '/api/confirm':
            try:
                payload = json.loads(raw_body.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {'error': f'Invalid JSON body: {exc}'})
                return
            try:
                _, _, sha = load_proposals_bundle(self.server.work_dir)
                receipt = validate_preferences_payload(payload, sha)
            except ValueError as exc:
                self._send_json(400, {'error': str(exc)})
                return
            pref_path = self.server.work_dir / PREFERENCES_FILE_NAME
            write_json_atomic(pref_path, receipt)
            self._send_json(200, {
                'status': 'ok',
                'path': str(pref_path),
                'preferences': receipt,
            })
            return

        self._send_json(404, {'error': 'Not found'})


def run_server(work_dir: Path, port: Optional[int], timeout: int, open_browser_flag: bool) -> int:
    if port is None:
        bind_port = find_free_port(DEFAULT_PORT, PUBLIC_HOST)
    else:
        bind_port = validate_port(port, allow_zero=True)

    lock_file = work_dir / LOCK_FILE_NAME
    existing = read_lock(lock_file)
    if existing and process_alive(lock_pid(existing)):
        print(
            f'preference_ui already running for {work_dir} (pid={existing.get("pid")}, port={existing.get("port")})',
            file=sys.stderr,
        )
        return 1

    server = StudioHTTPServer(
        (PUBLIC_HOST, bind_port),
        StudioRequestHandler,
        work_dir=work_dir,
        lock_file=lock_file,
        idle_timeout=timeout,
    )
    actual_port = server.actual_port
    write_json_atomic(lock_file, {'pid': os.getpid(), 'port': actual_port})
    atexit.register(release_lock, lock_file)

    def _on_signal(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _on_signal)
        except (ValueError, OSError):
            pass

    if timeout > 0:
        def _watchdog() -> None:
            while True:
                time.sleep(5)
                if time.time() - server.last_activity > timeout:
                    server.shutdown()
                    return

        threading.Thread(target=_watchdog, daemon=True).start()

    url = f'http://{PUBLIC_HOST}:{actual_port}'
    if open_browser_flag:
        threading.Timer(0.25, open_browser, args=(url,)).start()
    print(f'URL: {url}', flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()
        release_lock(lock_file)
    return 0


def launch_daemon(work_dir: Path, port: Optional[int], timeout: int, open_browser_flag: bool) -> int:
    lock_file = work_dir / LOCK_FILE_NAME
    existing = read_lock(lock_file)
    if existing and process_alive(lock_pid(existing)):
        print(
            f'preference_ui already running (pid={existing.get("pid")}, port={existing.get("port")})',
            file=sys.stderr,
        )
        return 1
    clear_lock(lock_file)

    target_port = validate_port(port, allow_zero=True) if port is not None else find_free_port(DEFAULT_PORT, PUBLIC_HOST)
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        str(work_dir),
        '--port',
        str(target_port),
        '--timeout',
        str(timeout),
        '--no-browser',
    ]
    proc = popen_detached(cmd)

    deadline = time.time() + 10.0
    bound_port: Optional[int] = None
    while time.time() < deadline:
        if proc.poll() is not None:
            print(f'preference_ui daemon exited prematurely (code={proc.returncode})', file=sys.stderr)
            return 1
        lock = read_lock(lock_file)
        if lock and lock_pid(lock) == proc.pid and isinstance(lock.get('port'), int) and lock['port'] > 0:
            candidate_port = int(lock['port'])
            try:
                with _LOCAL_OPENER.open(f'http://{PUBLIC_HOST}:{candidate_port}/api/health', timeout=1.5) as resp:
                    if resp.status == 200:
                        bound_port = candidate_port
                        break
            except (urllib.error.URLError, PermissionError) as exc:
                reason = getattr(exc, 'reason', exc)
                if isinstance(exc, PermissionError) or isinstance(reason, PermissionError):
                    time.sleep(0.15)
                    recheck = read_lock(lock_file)
                    if (
                        proc.poll() is None
                        and recheck
                        and lock_pid(recheck) == proc.pid
                        and recheck.get('port') == candidate_port
                    ):
                        bound_port = candidate_port
                        break
            except OSError:
                pass
        time.sleep(0.12)

    if bound_port is None:
        try:
            proc.terminate()
        except OSError:
            pass
        clear_lock(lock_file)
        print('Timed out waiting for preference_ui daemon health check', file=sys.stderr)
        return 1

    url = f'http://{PUBLIC_HOST}:{bound_port}'
    if open_browser_flag:
        open_browser(url)
    print(f'URL: {url}')
    return 0


def wait_only(work_dir: Path, wait_timeout: int) -> int:
    try:
        _, _, expected_sha = load_proposals_bundle(work_dir)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    pref_path = work_dir / PREFERENCES_FILE_NAME
    existing = read_confirmed_preferences(work_dir, expected_sha256=expected_sha)
    if existing is not None:
        print(f'CONFIRMED: {pref_path} ({format_pref_summary(existing)})')
        return 0

    lock_file = work_dir / LOCK_FILE_NAME
    deadline = None if wait_timeout <= 0 else time.time() + wait_timeout
    while True:
        confirmed = read_confirmed_preferences(work_dir, expected_sha256=expected_sha)
        if confirmed is not None:
            print(f'CONFIRMED: {pref_path} ({format_pref_summary(confirmed)})')
            return 0
        lock = read_lock(lock_file)
        pid = lock_pid(lock)
        if not pid or not process_alive(pid):
            print('preference_ui server is not running and preferences.json is not confirmed', file=sys.stderr)
            return 1
        if deadline is not None and time.time() >= deadline:
            print(f'Timed out waiting for {pref_path}', file=sys.stderr)
            return 1
        time.sleep(0.4)


def shutdown_daemon(work_dir: Path) -> int:
    lock_file = work_dir / LOCK_FILE_NAME
    existing = read_lock(lock_file)
    if not existing:
        print('No preference_ui server running.')
        return 0
    pid = lock_pid(existing)
    port = existing.get('port')
    if not process_alive(pid):
        clear_lock(lock_file)
        print('Cleared stale preference_ui lock.')
        return 0

    if isinstance(port, int) and port > 0:
        try:
            req = urllib.request.Request(
                f'http://{PUBLIC_HOST}:{port}/api/shutdown',
                data=b'{"reason":"cli-shutdown"}',
                headers={
                    'Content-Type': 'application/json',
                    'Origin': f'http://{PUBLIC_HOST}:{port}',
                },
                method='POST',
            )
            _LOCAL_OPENER.open(req, timeout=3)
        except OSError:
            pass

    for _ in range(25):
        if not process_alive(pid):
            break
        time.sleep(0.1)

    if process_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        for _ in range(15):
            if not process_alive(pid):
                break
            time.sleep(0.1)

    clear_lock(lock_file)
    print(f'Stopped preference_ui server (pid={pid}).')
    return 0


def export_offline_html(work_dir: Path, out_html: Path) -> int:
    try:
        proposals_data, has_file, sha = load_proposals_bundle(work_dir)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    bootstrap = {
        'proposals_data': proposals_data,
        'has_proposals_file': has_file,
        'proposals_sha256': sha,
        'presets': PRESETS,
        'existing_preferences': read_confirmed_preferences(work_dir, expected_sha256=sha),
    }
    html_text = build_studio_html(bootstrap, offline_mode=True)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_text, encoding='utf-8')
    print(f'EXPORTED: {out_html} ({out_html.stat().st_size:,} bytes)')
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description='Interactive Portfolio Design Preference Studio (stdlib-only)')
    ap.add_argument('work_dir', type=Path, help='Workspace directory containing optional proposals.json')
    ap.add_argument('--daemon', action='store_true', help='Detach background server, wait for health, print URL, exit 0')
    ap.add_argument('--wait-only', action='store_true', help='Poll until preferences.json is confirmed')
    ap.add_argument('--shutdown', action='store_true', help='Idempotently stop daemon and clean lockfile')
    ap.add_argument('--port', type=int, default=None, help=f'Port to listen on (default: first free from {DEFAULT_PORT}; 0=ephemeral)')
    ap.add_argument('--no-browser', action='store_true', help='Do not auto-open browser')
    ap.add_argument('--timeout', type=int, default=IDLE_TIMEOUT_DEFAULT, help=f'Idle auto-shutdown seconds (default {IDLE_TIMEOUT_DEFAULT}; 0 disables)')
    ap.add_argument('--wait-timeout', type=int, default=WAIT_TIMEOUT_DEFAULT, help=f'Wait timeout seconds for --wait-only (default {WAIT_TIMEOUT_DEFAULT}; 0 disables)')
    ap.add_argument('--export-html', type=Path, default=None, help='Export standalone offline HTML file')
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)

    work_dir = args.work_dir.resolve()
    if args.export_html is not None:
        if not work_dir.exists():
            work_dir.mkdir(parents=True, exist_ok=True)
        return export_offline_html(work_dir, args.export_html.resolve())

    if not work_dir.is_dir():
        if args.shutdown or args.wait_only:
            print(f'Workspace directory not found: {work_dir}', file=sys.stderr)
            return 0 if args.shutdown else 1
        work_dir.mkdir(parents=True, exist_ok=True)

    if args.shutdown:
        return shutdown_daemon(work_dir)
    if args.wait_only:
        return wait_only(work_dir, args.wait_timeout)

    try:
        if args.port is not None:
            validate_port(args.port, allow_zero=True)
        load_proposals_bundle(work_dir)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.daemon:
        return launch_daemon(work_dir, args.port, args.timeout, not args.no_browser)
    return run_server(work_dir, args.port, args.timeout, not args.no_browser)


if __name__ == '__main__':
    raise SystemExit(main())
