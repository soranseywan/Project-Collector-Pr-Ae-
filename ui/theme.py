"""
theme.py - Dynamic Studio Multi-Theme System with 3 Pro Palettes & Live Switching.

Palettes:
1. DaVinci Gold: Cinema Amber & Radiant Gold on Deep Obsidian.
2. Creative Studio: Modern Adobe Indigo/Violet & Premiere Orange.
3. Cyber Emerald: Slate Dark & Neon Mint/Emerald.
"""

import json
import os
from pathlib import Path

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'settings.json')

PALETTES = {
    'DaVinci Gold': {
        'bg':         '#0d0f12',
        'card':       '#16191f',
        'card_alt':   '#1c2027',
        'card_hover': '#262d37',
        'border':     '#2b3340',
        'border_alt': '#3e495b',
        'accent':     '#f59e0b',  # Amber Gold
        'accent_h':   '#d97706',
        'gold':       '#fbbf24',
        'gold_bg':    '#451a03',
        'collect':    '#d97706',
        'collect_h':  '#b45309',
        'clean':      '#ef4444',
        'clean_h':    '#dc2626',
        'smart':      '#f59e0b',
        'smart_h':    '#d97706',
        'green':      '#10b981',
        'green_bg':   '#064e3b',
        'red':        '#f87171',
        'red_bg':     '#450a0a',
        'blue':       '#fbbf24',
        'blue_bg':    '#451a03',
        'amber':      '#fbbf24',
        'amber_bg':   '#451a03',
        'purple':     '#c084fc',
        'purple_bg':  '#3b0764',
        'pr_color':   '#f97316',
        'pr_bg':      '#431407',
        'ae_color':   '#a78bfa',
        'ae_bg':      '#2e1065',
        'row_sel':    '#382810',
        'row_even':   '#13161c',
        'row_odd':    '#181c24',
        'text':       '#f8fafc',
        'text_dim':   '#94a3b8',
        'text_muted': '#64748b',
    },
    'Creative Studio': {
        'bg':         '#0f1117',
        'card':       '#181b24',
        'card_alt':   '#202431',
        'card_hover': '#2b3142',
        'border':     '#2f3647',
        'border_alt': '#434d64',
        'accent':     '#6366f1',  # Adobe Modern Indigo / Violet
        'accent_h':   '#4f46e5',
        'gold':       '#818cf8',
        'gold_bg':    '#1e1b4b',
        'collect':    '#6366f1',
        'collect_h':  '#4f46e5',
        'clean':      '#f43f5e',  # Rose Red
        'clean_h':    '#e11d48',
        'smart':      '#8b5cf6',
        'smart_h':    '#7c3aed',
        'green':      '#22c55e',
        'green_bg':   '#052e16',
        'red':        '#f43f5e',
        'red_bg':     '#4c0519',
        'blue':       '#38bdf8',
        'blue_bg':    '#082f49',
        'amber':      '#f59e0b',
        'amber_bg':   '#451a03',
        'purple':     '#c084fc',
        'purple_bg':  '#3b0764',
        'pr_color':   '#f97316',
        'pr_bg':      '#431407',
        'ae_color':   '#818cf8',
        'ae_bg':      '#1e1b4b',
        'row_sel':    '#272545',
        'row_even':   '#141720',
        'row_odd':    '#1a1e2a',
        'text':       '#f8fafc',
        'text_dim':   '#94a3b8',
        'text_muted': '#64748b',
    },
    'Cyber Emerald': {
        'bg':         '#0a0e14',
        'card':       '#131a22',
        'card_alt':   '#1a232e',
        'card_hover': '#243140',
        'border':     '#283647',
        'border_alt': '#3c516b',
        'accent':     '#10b981',  # Emerald Mint
        'accent_h':   '#059669',
        'gold':       '#34d399',
        'gold_bg':    '#064e3b',
        'collect':    '#059669',
        'collect_h':  '#047857',
        'clean':      '#ef4444',
        'clean_h':    '#dc2626',
        'smart':      '#10b981',
        'smart_h':    '#059669',
        'green':      '#10b981',
        'green_bg':   '#064e3b',
        'red':        '#ef4444',
        'red_bg':     '#450a0a',
        'blue':       '#06b6d4',
        'blue_bg':    '#083344',
        'amber':      '#f59e0b',
        'amber_bg':   '#451a03',
        'purple':     '#a855f7',
        'purple_bg':  '#3b0764',
        'pr_color':   '#f97316',
        'pr_bg':      '#431407',
        'ae_color':   '#a78bfa',
        'ae_bg':      '#2e1065',
        'row_sel':    '#0e2b20',
        'row_even':   '#0f151c',
        'row_odd':    '#161e27',
        'text':       '#f8fafc',
        'text_dim':   '#94a3b8',
        'text_muted': '#64748b',
    },
}

# Active in-place mutable dictionary
THEME = dict(PALETTES['DaVinci Gold'])
_ACTIVE_THEME_NAME = 'DaVinci Gold'


def get_available_themes() -> list[str]:
    return list(PALETTES.keys())


def get_active_theme_name() -> str:
    global _ACTIVE_THEME_NAME
    return _ACTIVE_THEME_NAME


def set_theme(name: str):
    global _ACTIVE_THEME_NAME, THEME
    if name in PALETTES:
        _ACTIVE_THEME_NAME = name
        THEME.clear()
        THEME.update(PALETTES[name])
        _save_theme_preference(name)


def _load_theme_preference():
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
                th = data.get('theme', 'DaVinci Gold')
                if th in PALETTES:
                    set_theme(th)
    except Exception:
        pass


def _save_theme_preference(name: str):
    try:
        data = {}
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except Exception:
                data = {}
        data['theme'] = name
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


# Load saved theme on import
_load_theme_preference()

FONTS = {
    'hero':     ('Segoe UI', 24, 'bold'),
    'title':    ('Segoe UI', 15, 'bold'),
    'subtitle': ('Segoe UI', 12, 'bold'),
    'body':     ('Segoe UI', 10),
    'body_b':   ('Segoe UI', 10, 'bold'),
    'small':    ('Segoe UI', 9),
    'small_b':  ('Segoe UI', 9, 'bold'),
    'stat_num': ('Segoe UI', 18, 'bold'),
    'badge':    ('Segoe UI', 9, 'bold'),
}
