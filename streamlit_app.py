"""
ZenATM — Giao diện mô phỏng ATM FinTech cao cấp (Obsidian Noir · Champagne Gold · Emerald Jade)

Chạy cục bộ:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import csv
import html
import io
import os
import textwrap
import time
from datetime import datetime
from typing import Any, Optional

import streamlit as st

from atm_core import (
    ATM,
    DEMO_ACCOUNTS,
    DENOM,
    LIM_DAY,
    LIM_TXN,
    MAX_TRIES,
    MIN_BAL,
    PIN_LEN,
    chay_benchmark,
    chuan_hoa_so_the,
    format_vnd,
    kiem_tra_dinh_dang_pin,
    parse_vnd_amount,
    sap_xep,
    tao_atm_mau,
    tim_nhi_phan_co_buoc,
    tim_tuan_tu_co_buoc,
    top_k,
)

# ---------------------------------------------------------------------------
# Cấu hình trang & Helpers HTML an toàn
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ZenATM — Ngân hàng mô phỏng cao cấp",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _html(markup: str) -> None:
    """Hiển thị HTML an toàn, loại bỏ thụt lề đầu dòng để Markdown không biến thẻ thành code block."""
    cleaned = "\n".join(line.lstrip() for line in textwrap.dedent(markup).splitlines() if line.strip() != "")
    st.markdown(cleaned, unsafe_allow_html=True)


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _fmt_bal(amount: int, suffix: str = " đ") -> str:
    if st.session_state.get("hide_balance", False):
        return f"••••••{suffix}"
    return format_vnd(amount, suffix)


def _get_admin_pin() -> str:
    """Đọc ADMIN_PIN từ Streamlit Secrets, biến môi trường, hoặc mặc định mô phỏng."""
    try:
        if "ADMIN_PIN" in st.secrets:
            return str(st.secrets["ADMIN_PIN"]).strip()
    except Exception:
        pass
    return os.environ.get("ADMIN_PIN", "999999").strip()


# ---------------------------------------------------------------------------
# SVG Icons tối giản (dùng trong nội dung và data-URI cho floating dock)
# ---------------------------------------------------------------------------
SVG_ICONS: dict[str, str] = {
    "home": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-6h5v6"/></svg>',
    "withdraw": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="5" width="19" height="11" rx="2"/><circle cx="12" cy="10.5" r="2.2"/><path d="M12 16v5m0 0-3-3m3 3 3-3"/></svg>',
    "transfer": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h15l-3.5-3.5"/><path d="M20 16H5l3.5 3.5"/></svg>',
    "history": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
    "security": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 5 6v5.5c0 4.5 3 8.1 7 9.5 4-1.4 7-5 7-9.5V6l-7-3Z"/><path d="m9.2 12.2 2 2 3.8-4.2"/></svg>',
    "admin": '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>',
    "lock": '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 1 1 8 0v4"/></svg>',
    "cpu": '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M9 1v3m6-3v3M9 20v3m6-3v3M1 9h3m-3 6h3m16-6h3m-3 6h3"/></svg>',
    "shield_key": '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 8.7-8.7M16.5 6.5l3 3M19 4l2 2"/></svg>',
    "file_check": '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="m9 15 2 2 4-4"/></svg>',
    "undo": '<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10h11a5 5 0 0 1 0 10H9"/><path d="m7 6-4 4 4 4"/></svg>',
}


def _svg_data_uri(name: str, color: str) -> str:
    raw = SVG_ICONS[name].format(c=color)
    encoded = raw.replace("#", "%23").replace('"', "'").replace("<", "%3C").replace(">", "%3E")
    return f'url("data:image/svg+xml;utf8,{encoded}")'


# ---------------------------------------------------------------------------
# Hệ thống CSS — Bảng màu sáng Pastel ZenZ (đồng bộ từ v3) + Animations
# ---------------------------------------------------------------------------
def inject_luxury_css(active_tab: str) -> None:
    dock_rules = []
    tab_order = ["home", "withdraw", "transfer", "history", "security", "admin"]
    # Thanh điều hướng viên thuốc nổi: mục thường chỉ có icon, mục đang mở hiện thêm tên
    nav = ".stApp .st-key-zen_dock"
    row = f'{nav} div[data-testid="stHorizontalBlock"]'
    colors = [("#6e56f5", "#9b6cfa"), ("#e8590c", "#ff8a4c"), ("#2f6bea", "#5b9bff"),
              ("#b7791f", "#eaa23a"), ("#0c8f6e", "#20bd91"), ("#d6397f", "#f56ba6")]
    dock_rules.append(f"""
@keyframes zenDockFloat {{ 50% {{ translate:0 -5px; }} }}
@keyframes zenLabelIn {{ from {{ opacity:0; transform:translateX(-8px); }} }}
{nav} {{ width:max-content !important; max-width:98vw !important; padding:8px 10px !important; border-radius:999px !important;
    bottom:calc(18px + env(safe-area-inset-bottom,0px)) !important; animation:zenDockFloat 4.5s ease-in-out infinite;
    box-shadow:0 24px 45px -14px rgba(84,56,224,.42), 0 8px 18px -8px rgba(34,26,62,.18), inset 0 1px 0 #fff !important; }}
{row} {{ flex-direction:row !important; flex-wrap:nowrap !important; gap:4px !important; align-items:center !important; }}
{row} > div {{ flex:0 0 auto !important; width:auto !important; min-width:0 !important; }}
{row} div[data-testid="stButton"] > button[data-testid] {{ display:flex !important; flex-direction:row !important; align-items:center !important;
    justify-content:center !important; width:54px !important; min-height:50px !important; padding:0 !important; gap:0 !important;
    border:0 !important; border-radius:999px !important; background:transparent !important; box-shadow:none !important;
    transition:background .25s ease, transform .2s ease; }}
{row} div[data-testid="stButton"] > button[data-testid]:hover {{ background:#f4f1ff !important; transform:translateY(-3px) !important; }}
{row} button:focus-visible {{ outline:2px solid #7c5cfa !important; }}
{row} > div, {row} > div div[data-testid="stElementContainer"], {row} > div div[data-testid="stButton"] {{ width:max-content !important; }}
{row} button div {{ display:flex !important; align-items:center !important; margin:0 !important; padding:0 !important; min-width:0 !important; }}
{row} button > * {{ flex:0 0 0 !important; width:0 !important; overflow:hidden !important; }}
{row} button p {{ line-height:1 !important; font-size:0 !important; margin:0 !important; white-space:nowrap !important; }}
{row} button::before {{ content:""; display:block; width:25px !important; min-width:25px !important; height:25px !important; margin:0 !important;
    background-repeat:no-repeat; background-position:center; background-size:contain; }}
@media (prefers-reduced-motion:reduce) {{ {nav}, {row} button p {{ animation:none !important; }} }}
@media (max-width:480px) {{
    {nav} {{ padding:6px !important; }} {row} {{ gap:0 !important; }}
    {row} div[data-testid="stButton"] > button[data-testid] {{ width:43px !important; min-height:46px !important; }}
    {row} button::before {{ width:22px !important; min-width:22px !important; height:22px !important; }}
}}
""")
    for idx, (t_key, (dark, light)) in enumerate(zip(tab_order, colors), start=1):
        is_act = t_key == active_tab
        btn = f'{row} > div:nth-child({idx}) div[data-testid="stButton"] > button[data-testid]'
        dock_rules.append(f'{btn}::before {{ background-image:{_svg_data_uri(t_key, "#ffffff" if is_act else dark)} !important; }}')
        if is_act:
            dock_rules.append(f"""
{btn}, {btn}:hover {{ width:auto !important; padding:0 20px 0 17px !important; gap:9px !important;
    background:linear-gradient(135deg,{dark},{light}) !important; box-shadow:0 10px 20px -8px {dark} !important; }}
{btn} > * {{ flex:0 0 auto !important; width:auto !important; overflow:visible !important; }}
{btn} p {{ font-size:14px !important; font-weight:700 !important; color:#fff !important; animation:zenLabelIn .35s ease both; }}
@media (max-width:480px) {{ {btn} {{ padding:0 12px !important; gap:6px !important; }} {btn} p {{ font-size:12px !important; }} }}""")

    css = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

:root {{
    --font-ui: 'Be Vietnam Pro', system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    --font-mono: 'JetBrains Mono', ui-monospace, 'SFMono-Regular', 'Cascadia Code', Consolas, Menlo, monospace;

    /* Tokens chuẩn ZenZ từ v3 */
    --zp: #6e56f5;
    --zp-dark: #5438e0;
    --zp-soft: #f0ebff;
    --zk: #f065a6;
    --zo: #ffad7a;
    --zm: #16b38b;
    --zm-soft: #e3f9f2;

    --ink: #221a3e;
    --ink-2: #4a406e;
    --mut: #726992;
    --line: #eae3fc;
    --glass: rgba(255, 255, 255, 0.84);
    --glass-strong: rgba(255, 255, 255, 0.95);

    --ok: #129152;
    --ok-soft: #e5f9ef;
    --bad: #dc3c4b;
    --bad-soft: #fdebed;
    --warn: #c47606;
    --warn-soft: #fff3da;

    /* Ánh xạ biến giao diện sang bảng màu sáng */
    --bg-noir: #faf6ff;
    --bg-surface: var(--glass);
    --bg-surface-strong: var(--glass-strong);
    --gold: var(--zp);
    --gold-light: var(--zp-dark);
    --gold-dim: rgba(110, 86, 245, 0.16);
    --jade: var(--zm);
    --jade-light: var(--ok);
    --jade-dim: var(--ok-soft);
    --rose: var(--bad);
    --amber: var(--warn);
    --text-main: var(--ink);
    --text-soft: var(--ink-2);
    --text-mute: var(--mut);
    --border-glass: var(--line);
}}

html, body, .stApp {{
    font-family: var(--font-ui);
    color: var(--ink);
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: optimizeLegibility;
}}

.stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp select,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
.stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stWidgetLabel"] p,
.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stExpander"] summary p,
.stApp .stButton > button p,
.stApp [data-testid="stFormSubmitButton"] > button p,
.stApp [data-testid="stAlert"] p,
.stApp .zen-card, .stApp .zen-receipt, .stApp .zen-kpi, .stApp .zen-txn-row {{
    font-family: var(--font-ui);
}}

/* Bảo vệ font icon Material Symbols của Streamlit */
[data-testid="stIconMaterial"],
.material-symbols-rounded,
.material-symbols-outlined,
.material-icons,
[class*="material-symbols"],
span[translate="no"] {{
    font-family: 'Material Symbols Rounded', 'Material Symbols Outlined', 'Material Icons' !important;
    font-weight: normal !important;
    font-style: normal !important;
    letter-spacing: normal !important;
    text-transform: none !important;
}}

.stApp {{
    background:
        radial-gradient(800px 440px at 94% -4%, #ffd6eb 0%, transparent 62%),
        radial-gradient(720px 460px at -10% 8%, #dad0ff 0%, transparent 58%),
        radial-gradient(640px 420px at 50% 108%, #ffe5d6 0%, transparent 60%),
        linear-gradient(180deg, #faf6ff 0%, #fff6f3 100%) !important;
    background-attachment: fixed !important;
    color: var(--ink) !important;
}}

/* Ẩn thành phần thừa của Streamlit */
header[data-testid="stHeader"], #MainMenu, footer {{
    visibility: hidden;
    height: 0 !important;
}}

.block-container {{
    max-width: 1080px !important;
    padding: 1.6rem 1.4rem 7.5rem 1.4rem !important;
}}

.mono {{
    font-family: var(--font-ui) !important;
    font-variant-numeric: tabular-nums lining-nums !important;
    letter-spacing: 0.01em;
}}
code, pre {{
    font-family: var(--font-mono) !important;
    font-variant-numeric: tabular-nums !important;
}}

.stApp code {{
    background: var(--zp-soft) !important;
    color: var(--zp-dark) !important;
    border: 1px solid #e1d7ff !important;
    border-radius: 6px !important;
    padding: 1px 6px !important;
    font-size: 0.9em !important;
}}

.stApp [data-testid="stWidgetLabel"] p,
.stApp label {{
    color: var(--ink) !important;
    font-weight: 600 !important;
}}

.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stCaptionContainer"] p {{
    color: var(--mut) !important;
}}

/* Thanh đầu trang */
.zen-topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 14px 20px;
    margin-bottom: 22px;
    border-radius: 20px;
    background: rgba(255, 255, 255, 0.86);
    border: 1px solid rgba(255, 255, 255, 0.96);
    box-shadow: 0 16px 36px -22px rgba(110, 86, 245, 0.36), 0 2px 6px rgba(34, 26, 62, 0.03);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
}}
.zen-brand {{
    display: flex;
    align-items: center;
    gap: 12px;
    white-space: nowrap;
}}
.zen-logo-mark {{
    width: 38px;
    height: 38px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #6e56f5 0%, #ee63a3 100%);
    color: #ffffff;
    font-weight: 800;
    font-size: 18px;
    box-shadow: 0 10px 22px -8px rgba(110, 86, 245, 0.65);
}}
.zen-brand-title {{
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 0.02em;
    color: var(--ink);
    line-height: 1.2;
}}
.zen-brand-sub {{
    font-size: 11px;
    font-weight: 600;
    color: var(--zp);
    letter-spacing: 0.14em;
    text-transform: uppercase;
}}
.zen-status-pill {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 6px 13px;
    border-radius: 999px;
    background: var(--ok-soft);
    border: 1px solid #b8edd3;
    color: #0e7642;
    font-size: 12px;
    font-weight: 700;
    white-space: nowrap;
}}
.zen-dot-live {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--zm);
    box-shadow: 0 0 8px rgba(22, 179, 139, 0.7);
    animation: pulseLive 1.9s ease-in-out infinite;
}}

/* Thẻ thủy tinh sáng pastel */
.zen-card {{
    background: var(--glass);
    border: 1px solid rgba(255, 255, 255, 0.94);
    border-radius: 22px;
    padding: 24px 26px;
    margin-bottom: 18px;
    box-shadow: 0 16px 36px -22px rgba(110, 86, 245, 0.34), 0 2px 6px rgba(34, 26, 62, 0.03);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    line-height: 1.55;
    color: var(--ink);
}}
.zen-card-gold {{
    background: var(--glass-strong);
    border-color: #ded2ff;
    box-shadow: 0 18px 40px -22px rgba(110, 86, 245, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}}
.zen-section-title {{
    font-size: 18px;
    font-weight: 700;
    color: var(--ink);
    margin: 0 0 6px 0;
    letter-spacing: -0.01em;
}}
.zen-section-sub {{
    font-size: 13px;
    color: var(--mut);
    margin: 0 0 18px 0;
    line-height: 1.55;
}}

/* Thẻ ATM Hero Gradient tím - hồng chuẩn ZenZ v3 */
.atm-card-visual {{
    position: relative;
    overflow: hidden;
    border-radius: 26px;
    padding: 26px 28px;
    min-height: 214px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    color: #ffffff;
    background:
        radial-gradient(280px 180px at 90% 8%, rgba(255, 230, 245, 0.36), transparent 65%),
        radial-gradient(260px 180px at 8% 95%, rgba(255, 173, 122, 0.28), transparent 68%),
        linear-gradient(135deg, #6850f2 0%, #9b64f5 48%, #f06ba8 100%);
    border: 1px solid rgba(255, 255, 255, 0.42);
    box-shadow: 0 24px 46px -22px rgba(110, 86, 245, 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.42);
    animation: cardFloat 6s ease-in-out infinite;
}}
.atm-card-visual::after {{
    content: "";
    position: absolute;
    top: -60%;
    left: -80%;
    width: 55%;
    height: 220%;
    background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.20), transparent);
    transform: rotate(24deg);
    animation: cardShimmer 5.2s ease-in-out infinite;
    pointer-events: none;
}}
.atm-chip {{
    width: 44px;
    height: 32px;
    border-radius: 7px;
    background: linear-gradient(135deg, #ffe9b0 0%, #eab136 100%);
    box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.48), 0 4px 10px -4px rgba(0, 0, 0, 0.22);
    position: relative;
}}
.atm-chip::before {{
    content: "";
    position: absolute;
    inset: 6px;
    border: 1px solid rgba(98, 66, 0, 0.28);
    border-radius: 3px;
}}
.atm-card-locked {{
    background:
        radial-gradient(260px 180px at 88% 12%, rgba(255, 200, 208, 0.26), transparent 65%),
        linear-gradient(135deg, #5d4575 0%, #8f3d5e 52%, #c94658 100%) !important;
    border-color: rgba(255, 210, 216, 0.72) !important;
    box-shadow: 0 22px 46px -22px rgba(220, 60, 75, 0.55) !important;
}}
.atm-card-number {{
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 0.14em;
    color: #ffffff;
    margin: 18px 0 8px 0;
    text-shadow: 0 2px 10px rgba(34, 26, 62, 0.18);
}}
.atm-card-balance {{
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 27px;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: -0.01em;
    text-shadow: 0 2px 10px rgba(34, 26, 62, 0.16);
}}

/* Lưới KPI */
.zen-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 18px;
}}
.zen-kpi-grid-4 {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 18px;
}}
.zen-kpi {{
    padding: 18px 20px;
    border-radius: 18px;
    background: var(--glass-strong);
    border: 1px solid #ede7fc;
    box-shadow: 0 10px 24px -20px rgba(110, 86, 245, 0.36);
    line-height: 1.4;
    transition: transform 0.18s ease, border-color 0.18s ease;
}}
.zen-kpi:hover {{
    transform: translateY(-2px);
    border-color: #d3c4ff;
}}
.zen-kpi-label {{
    font-size: 11.5px;
    color: var(--mut);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    font-weight: 700;
    white-space: nowrap;
    margin-bottom: 6px;
}}
.zen-kpi-val {{
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 20px;
    font-weight: 700;
    color: var(--ink);
    white-space: nowrap;
}}
.zen-kpi-sub {{
    font-size: 12px;
    color: var(--ok);
    margin-top: 5px;
    font-weight: 500;
}}

/* Thanh tiến trình */
.zen-bar-wrap {{
    width: 100%;
    height: 9px;
    border-radius: 999px;
    background: #efeaff;
    overflow: hidden;
    margin: 10px 0 6px 0;
}}
.zen-bar-fill-gold {{
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #6e56f5, #f065a6);
    transition: width 0.6s ease;
}}
.zen-bar-fill-jade {{
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #16b38b, #45d9b2);
    transition: width 0.6s ease;
}}

/* Animation xác thực hoàn tất & biên lai */
.zen-success-burst {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 36px 24px;
    border-radius: 24px;
    background: radial-gradient(circle at 50% 35%, #e5f9ef 0%, #f7f4ff 100%);
    border: 1px solid #b8edd3;
    box-shadow: 0 20px 44px -26px rgba(18, 145, 82, 0.35);
    margin: 14px 0 18px 0;
    text-align: center;
}}
.zen-check-svg {{
    width: 82px;
    height: 82px;
    margin-bottom: 14px;
}}
.zen-check-circle {{
    stroke: #16b38b;
    stroke-width: 2.8;
    fill: rgba(22, 179, 139, 0.12);
    stroke-dasharray: 166;
    stroke-dashoffset: 166;
    animation: drawCircle 0.55s cubic-bezier(0.65, 0, 0.45, 1) forwards;
}}
.zen-check-tick {{
    stroke: #129152;
    stroke-width: 3.4;
    stroke-linecap: round;
    stroke-linejoin: round;
    fill: none;
    stroke-dasharray: 48;
    stroke-dashoffset: 48;
    animation: drawTick 0.38s 0.38s cubic-bezier(0.65, 0, 0.45, 1) forwards;
}}

/* Mô phỏng khe nhả tiền ATM */
.zen-slot-anim {{
    position: relative;
    width: 220px;
    height: 58px;
    margin: 12px auto 4px auto;
    display: flex;
    flex-direction: column;
    align-items: center;
}}
.zen-slot-bar {{
    width: 196px;
    height: 9px;
    border-radius: 999px;
    background: #2f2552;
    border: 1px solid #cabdff;
    box-shadow: 0 0 14px rgba(110, 86, 245, 0.28);
    z-index: 2;
}}
.zen-banknote {{
    width: 152px;
    height: 38px;
    margin-top: -4px;
    border-radius: 7px;
    background: linear-gradient(135deg, #129152, #16b38b, #0e7642);
    border: 1px solid rgba(255, 255, 255, 0.65);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #ffffff;
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.06em;
    box-shadow: 0 12px 22px -8px rgba(14, 118, 66, 0.45);
    animation: cashDispense 1.05s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}}

/* Biên lai điện tử */
.zen-receipt {{
    position: relative;
    max-width: 540px;
    margin: 0 auto 20px auto;
    padding: 26px 28px;
    border-radius: 26px;
    background: #ffffff;
    border: 1px solid #e4dbfb;
    box-shadow: 0 24px 50px -26px rgba(34, 26, 62, 0.24);
    animation: receiptSlideUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}}
.zen-receipt-head {{
    text-align: center;
    padding-bottom: 16px;
    margin-bottom: 16px;
    border-bottom: 1px dashed #d8cbfb;
}}
.zen-receipt-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    padding: 9px 0;
    border-bottom: 1px solid #f2ecff;
    font-size: 13.5px;
}}
.zen-receipt-row:last-child {{
    border-bottom: none;
}}
.zen-receipt-k {{
    color: var(--mut);
    white-space: nowrap;
}}
.zen-receipt-v {{
    color: var(--ink);
    font-weight: 600;
    text-align: right;
}}

/* Dòng lịch sử & nhãn trạng thái không xuống dòng */
.zen-txn-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 15px 18px;
    margin-bottom: 10px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.90);
    border: 1px solid #ede7fc;
    box-shadow: 0 8px 20px -18px rgba(110, 86, 245, 0.28);
    transition: border-color 0.2s ease, transform 0.2s ease;
}}
.zen-txn-row:hover {{
    border-color: #c9b8ff;
    transform: translateY(-1px);
}}
.zen-txn-left {{
    display: flex;
    align-items: center;
    gap: 14px;
    min-width: 0;
    flex: 1;
}}
.zen-txn-ico {{
    width: 38px;
    height: 38px;
    min-width: 38px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 15px;
    font-weight: 700;
}}
.zen-txn-title {{
    font-size: 14px;
    font-weight: 600;
    color: var(--ink);
    line-height: 1.4;
    margin-bottom: 3px;
}}
.zen-txn-meta {{
    font-size: 12px;
    color: var(--mut);
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}}
.zen-txn-right {{
    text-align: right;
    flex-shrink: 0;
}}
.zen-txn-amt {{
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 14.5px;
    font-weight: 700;
    white-space: nowrap;
    margin-bottom: 5px;
}}
.zen-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
    white-space: nowrap !important;
    word-break: keep-all !important;
}}
.pill-jade {{
    background: var(--ok-soft);
    color: #0e7642;
    border: 1px solid #b7ecd2;
}}
.pill-gold {{
    background: var(--zp-soft);
    color: #5438e0;
    border: 1px solid #d7cbff;
}}
.pill-rose {{
    background: var(--bad-soft);
    color: #b42331;
    border: 1px solid #f7c5cb;
}}
.pill-slate {{
    background: #f4f1fb;
    color: #4a406e;
    border: 1px solid #e2daf7;
}}
.pill-hero {{
    background: rgba(255, 255, 255, 0.22);
    color: #ffffff;
    border: 1px solid rgba(255, 255, 255, 0.45);
}}

/* Lưới bảo mật 2x2 */
.zen-sec-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    margin-top: 16px;
}}
.zen-sec-card {{
    padding: 20px 22px;
    border-radius: 18px;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #ede7fc;
    box-shadow: 0 10px 24px -20px rgba(110, 86, 245, 0.30);
    display: flex;
    flex-direction: column;
    gap: 10px;
    line-height: 1.5;
}}
.zen-sec-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
}}
.zen-sec-ico-box {{
    width: 38px;
    height: 38px;
    min-width: 38px;
    border-radius: 11px;
    background: var(--zp-soft);
    border: 1px solid #dad0ff;
    display: flex;
    align-items: center;
    justify-content: center;
}}

/* Nút luồng dữ liệu tương tác */
.zen-flow-node-meta {{
    font-size: 11.5px;
    color: var(--mut);
    text-align: center;
    margin-top: 4px;
    white-space: nowrap;
}}
.zen-flow-connector {{
    height: 3px;
    width: 100%;
    background: linear-gradient(90deg, #dad0ff, #6e56f5, #f065a6, #16b38b);
    margin: 4px 0 12px 0;
    border-radius: 999px;
}}

/* Nút chuẩn, expander & ô nhập liệu */
.stTextInput input, .stNumberInput input, .stSelectbox div[data-baseweb="select"] > div {{
    background-color: #ffffff !important;
    border: 1px solid #ddd3fa !important;
    border-radius: 13px !important;
    color: var(--ink) !important;
    font-family: var(--font-ui) !important;
    font-size: 14.5px !important;
    padding: 10px 14px !important;
    box-shadow: 0 2px 6px rgba(110, 86, 245, 0.04) !important;
}}
.stTextInput input::placeholder, .stNumberInput input::placeholder {{
    color: #9389b0 !important;
}}
.stTextInput input:focus, .stNumberInput input:focus {{
    border-color: var(--zp) !important;
    box-shadow: 0 0 0 3px rgba(110, 86, 245, 0.16) !important;
}}
div[data-testid="stExpander"] {{
    background: rgba(255, 255, 255, 0.80) !important;
    border: 1px solid #e6defc !important;
    border-radius: 16px !important;
}}
div[data-testid="stExpander"] summary {{
    color: var(--ink) !important;
    font-weight: 600 !important;
}}
div.stButton > button {{
    border-radius: 13px !important;
    font-weight: 600 !important;
    font-size: 13.5px !important;
    padding: 0.56rem 1.05rem !important;
    border: 1px solid #dfd6fb !important;
    background: rgba(255, 255, 255, 0.94) !important;
    color: var(--ink) !important;
    box-shadow: 0 6px 16px -14px rgba(110, 86, 245, 0.45) !important;
    transition: all 0.2s ease !important;
    white-space: nowrap !important;
}}
div.stButton > button:hover {{
    border-color: #b7a4fc !important;
    background: #f5f1ff !important;
    color: var(--zp-dark) !important;
    transform: translateY(-1px);
}}
div.stButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {{
    background: linear-gradient(95deg, #6e56f5 0%, #ee63a3 100%) !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    border: 0 !important;
    box-shadow: 0 14px 26px -14px rgba(110, 86, 245, 0.82) !important;
}}
div.stButton > button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
    filter: brightness(1.04);
    color: #ffffff !important;
    background: linear-gradient(95deg, #6349f2 0%, #ea5599 100%) !important;
}}
div.stButton > button[kind="primary"] p,
button[data-testid="stBaseButton-primary"] p,
button[data-testid="stBaseButton-primaryFormSubmit"] p {{
    color: #ffffff !important;
}}
div.stDownloadButton > button {{
    border-radius: 13px !important;
    background: #f0ebff !important;
    border: 1px solid #d5c6ff !important;
    color: var(--zp-dark) !important;
    font-weight: 600 !important;
}}
div.stDownloadButton > button:hover {{
    background: #e6ddff !important;
    color: var(--zp-dark) !important;
}}

/* Thanh điều hướng dock nổi dạng viên thuốc kính sáng dưới cùng (chuẩn v3) */
.st-key-zen_dock {{
    position: fixed !important;
    bottom: 16px !important;
    left: 50% !important;
    transform: translateX(-50%) !important;
    z-index: 9999 !important;
    width: min(95vw, 840px) !important;
    padding: 7px 10px !important;
    border-radius: 999px !important;
    background: rgba(255, 255, 255, 0.88) !important;
    border: 1px solid rgba(234, 227, 252, 0.96) !important;
    box-shadow: 0 20px 48px -18px rgba(110, 86, 245, 0.36), 0 4px 12px rgba(34, 26, 62, 0.06) !important;
    backdrop-filter: blur(22px) !important;
    -webkit-backdrop-filter: blur(22px) !important;
}}
.st-key-zen_dock div[data-testid="stHorizontalBlock"] {{
    gap: 6px !important;
    align-items: center !important;
    flex-wrap: nowrap !important;
}}
.st-key-zen_dock div[data-testid="column"] {{
    min-width: 0 !important;
    padding: 0 !important;
}}
.st-key-zen_dock button {{
    width: 100% !important;
    border-radius: 999px !important;
    padding: 0.50rem 0.65rem !important;
    font-size: 12.2px !important;
    font-weight: 600 !important;
    white-space: nowrap !important;
    word-break: keep-all !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    color: var(--ink-2) !important;
    box-shadow: none !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-height: 40px !important;
}}
.st-key-zen_dock button p {{
    margin: 0 !important;
    white-space: nowrap !important;
    font-size: 12.2px !important;
    line-height: 1 !important;
}}
.st-key-zen_dock button:hover {{
    background: #f5f1ff !important;
    border-color: #dfd5ff !important;
    color: var(--zp-dark) !important;
    transform: none !important;
}}
{"".join(dock_rules)}

/* Bảng quản trị HTML */
.zen-table-wrap {{
    overflow-x: auto;
    border-radius: 16px;
    border: 1px solid #e6defc;
    background: rgba(255, 255, 255, 0.92);
}}
.zen-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}}
.zen-table th {{
    background: #f4efff;
    color: var(--zp-dark);
    font-weight: 700;
    text-align: left;
    padding: 12px 14px;
    white-space: nowrap;
    border-bottom: 1px solid #dfd4fc;
}}
.zen-table td {{
    padding: 12px 14px;
    border-bottom: 1px solid #f2ecff;
    color: #2e264a;
    vertical-align: middle;
}}
.zen-table tr:last-child td {{
    border-bottom: none;
}}

/* Keyframes */
@keyframes pulseLive {{
    0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: 0.45; transform: scale(0.82); }}
}}
@keyframes cardFloat {{
    0%, 100% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(-4px); }}
}}
@keyframes cardShimmer {{
    0% {{ left: -90%; }}
    55%, 100% {{ left: 155%; }}
}}
@keyframes drawCircle {{
    to {{ stroke-dashoffset: 0; }}
}}
@keyframes drawTick {{
    to {{ stroke-dashoffset: 0; }}
}}
@keyframes cashDispense {{
    0% {{ transform: translateY(-34px); opacity: 0; }}
    40% {{ opacity: 1; }}
    100% {{ transform: translateY(8px); opacity: 1; }}
}}
@keyframes receiptSlideUp {{
    0% {{ transform: translateY(22px); opacity: 0; }}
    100% {{ transform: translateY(0); opacity: 1; }}
}}

/* Hiệu ứng chuyển tab & giao dịch mượt mà */
@keyframes zenPageIn {{
    0% {{ opacity: 0; transform: translateY(10px); }}
    100% {{ opacity: 1; transform: translateY(0); }}
}}
@keyframes zenFloatSoft {{
    0%, 100% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(-6px); }}
}}
@keyframes zenSparkle {{
    0%, 100% {{ transform: scale(1) rotate(0deg); opacity: 0.92; }}
    50% {{ transform: scale(1.16) rotate(12deg); opacity: 1; }}
}}
@keyframes zenCoinBobA {{
    0%, 100% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(-5px); }}
}}
@keyframes zenCoinBobB {{
    0%, 100% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(5px); }}
}}
.zen-page-enter {{
    animation: zenPageIn 0.36s cubic-bezier(.22, 1, .36, 1) both;
}}
.zen-card {{
    animation: zenPageIn 0.38s cubic-bezier(.22, 1, .36, 1) both;
}}
.zen-kpi-grid .zen-kpi, .zen-kpi-grid-4 .zen-kpi {{
    animation: zenPageIn 0.4s cubic-bezier(.22, 1, .36, 1) both;
}}
.zen-kpi-grid .zen-kpi:nth-child(2), .zen-kpi-grid-4 .zen-kpi:nth-child(2) {{ animation-delay: 0.04s; }}
.zen-kpi-grid .zen-kpi:nth-child(3), .zen-kpi-grid-4 .zen-kpi:nth-child(3) {{ animation-delay: 0.08s; }}
.zen-kpi-grid-4 .zen-kpi:nth-child(4) {{ animation-delay: 0.12s; }}
.zen-txn-row {{
    animation: zenPageIn 0.32s cubic-bezier(.22, 1, .36, 1) both;
}}
.zen-login-hero {{
    text-align: center;
    margin: 10px 0 24px 0;
    animation: zenPageIn 0.48s cubic-bezier(.22, 1, .36, 1) both;
}}
.zen-mascot-wrap {{
    width: 240px;
    height: 170px;
    margin: 12px auto 0 auto;
    animation: zenFloatSoft 4.2s ease-in-out infinite;
}}
.zen-coin-a {{ animation: zenCoinBobA 3.2s ease-in-out infinite; transform-origin: center; }}
.zen-coin-b {{ animation: zenCoinBobB 3.6s ease-in-out infinite; transform-origin: center; }}
.zen-spark-a {{ animation: zenSparkle 2.8s ease-in-out infinite; transform-origin: center; }}
.zen-spark-b {{ animation: zenSparkle 3.3s ease-in-out infinite; transform-origin: center; }}
@media (prefers-reduced-motion: reduce) {{
    .zen-page-enter, .zen-card, .zen-kpi, .zen-txn-row, .zen-mascot-wrap,
    .zen-coin-a, .zen-coin-b, .zen-spark-a, .zen-spark-b {{
        animation: none !important;
    }}
}}

/* Responsive */
@media (max-width: 780px) {{
    .zen-kpi-grid, .zen-kpi-grid-4, .zen-sec-grid {{
        grid-template-columns: 1fr !important;
    }}
    .st-key-zen_dock button p {{
        font-size: 10.5px !important;
    }}
    .st-key-zen_dock div[data-testid="stHorizontalBlock"] > div button::before {{
        margin-right: 3px !important;
        width: 13px !important;
        height: 13px !important;
        min-width: 13px !important;
    }}
    .zen-topbar {{
        flex-wrap: wrap;
    }}
}}

/* =====================================================================
   ZenATM Polish — Giao diện mượt mà, tinh tế & hiệu ứng biên lai mới
   ===================================================================== */
.zen-card {{
    background: rgba(255, 255, 255, 0.90) !important;
    backdrop-filter: blur(18px) saturate(140%);
    -webkit-backdrop-filter: blur(18px) saturate(140%);
    border: 1px solid rgba(213, 198, 255, 0.72) !important;
    border-radius: 22px !important;
    box-shadow:
        0 18px 42px -24px rgba(64, 42, 138, 0.28),
        0 2px 8px rgba(110, 86, 245, 0.05) !important;
    transition: transform 0.25s cubic-bezier(.22,1,.36,1), box-shadow 0.25s ease !important;
}}
.zen-card:hover {{
    box-shadow:
        0 22px 48px -24px rgba(64, 42, 138, 0.34),
        0 4px 12px rgba(110, 86, 245, 0.08) !important;
}}
.stButton > button,
[data-testid="stDownloadButton"] > button {{
    border-radius: 14px !important;
    font-weight: 600 !important;
    letter-spacing: 0.01em !important;
    transition: transform 0.18s cubic-bezier(.22,1,.36,1), box-shadow 0.2s ease, filter 0.2s ease !important;
}}
.stButton > button:hover,
[data-testid="stDownloadButton"] > button:hover {{
    transform: translateY(-1.5px) !important;
    box-shadow: 0 10px 22px -10px rgba(84, 56, 224, 0.38) !important;
}}
.stButton > button:active {{
    transform: translateY(0px) scale(0.985) !important;
}}

/* --- Hiệu ứng chuyển thành công (Step 1) --- */
@keyframes zenCardPop {{
    0% {{ opacity: 0; transform: translateY(16px) scale(0.96); }}
    65% {{ opacity: 1; transform: translateY(-3px) scale(1.01); }}
    100% {{ opacity: 1; transform: translateY(0) scale(1); }}
}}
@keyframes zenHaloPulse {{
    0% {{ box-shadow: 0 0 0 0 rgba(22, 179, 139, 0.38); }}
    70% {{ box-shadow: 0 0 0 22px rgba(22, 179, 139, 0); }}
    100% {{ box-shadow: 0 0 0 0 rgba(22, 179, 139, 0); }}
}}
@keyframes zenStrokeDraw {{
    to {{ stroke-dashoffset: 0; }}
}}
@keyframes zenReceiptPrint {{
    0% {{
        opacity: 0;
        transform: translateY(-28px) scaleY(0.86);
        clip-path: inset(0 0 100% 0 round 18px);
    }}
    100% {{
        opacity: 1;
        transform: translateY(0) scaleY(1);
        clip-path: inset(0 0 0% 0 round 18px);
    }}
}}
@keyframes zenSlotGlow {{
    0%, 100% {{ opacity: 0.72; }}
    50% {{ opacity: 1; }}
}}

.zen-success-stage {{
    max-width: 520px;
    margin: 22px auto 12px auto;
    padding: 34px 28px 28px 28px;
    text-align: center;
    background: linear-gradient(160deg, rgba(255,255,255,0.97) 0%, rgba(235,253,247,0.95) 100%);
    border: 1px solid rgba(22, 179, 139, 0.32);
    border-radius: 26px;
    box-shadow: 0 24px 52px -24px rgba(18, 145, 82, 0.30);
    animation: zenCardPop 0.55s cubic-bezier(.22,1,.36,1) both;
}}
.zen-success-ring {{
    width: 78px;
    height: 78px;
    margin: 0 auto 16px auto;
    border-radius: 50%;
    background: linear-gradient(135deg, #16b38b 0%, #0e9f76 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    animation: zenHaloPulse 1.4s ease-out infinite;
}}
.zen-success-ring svg {{
    width: 42px;
    height: 42px;
}}
.zen-success-ring path {{
    fill: none;
    stroke: #ffffff;
    stroke-width: 4.5;
    stroke-linecap: round;
    stroke-linejoin: round;
    stroke-dasharray: 48;
    stroke-dashoffset: 48;
    animation: zenStrokeDraw 0.45s 0.2s cubic-bezier(.65,0,.45,1) forwards;
}}
.zen-success-title {{
    font-size: 22px;
    font-weight: 800;
    color: #0d6e4c;
    margin-bottom: 6px;
    letter-spacing: -0.01em;
}}
.zen-success-amt {{
    font-family: var(--font-ui);
    font-variant-numeric: tabular-nums lining-nums;
    font-size: 28px;
    font-weight: 700;
    color: #221a3e;
    margin: 8px 0 6px 0;
}}
.zen-success-sub {{
    font-size: 13.5px;
    color: #5b537a;
    line-height: 1.5;
}}

/* --- Banner xác nhận gọn (hiển thị phía trên biên lai) --- */
.zen-done-banner {{
    max-width: 560px;
    margin: 18px auto 0 auto;
    padding: 14px 18px;
    border-radius: 16px;
    background: linear-gradient(135deg, #e5f9ef 0%, #f1fdf8 100%);
    border: 1px solid rgba(22, 179, 139, 0.34);
    display: flex;
    align-items: center;
    gap: 12px;
    box-shadow: 0 10px 24px -16px rgba(18, 145, 82, 0.35);
    animation: zenCardPop 0.38s cubic-bezier(.22,1,.36,1) both;
}}
.zen-done-dot {{
    width: 34px;
    height: 34px;
    min-width: 34px;
    border-radius: 50%;
    background: #16b38b;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    font-size: 17px;
    font-weight: 800;
}}

/* --- Khe in biên lai & tờ biên lai --- */
.zen-printer-slot {{
    max-width: 520px;
    height: 10px;
    margin: 16px auto -4px auto;
    border-radius: 999px;
    background: linear-gradient(90deg, #3b315d 0%, #5e508f 50%, #3b315d 100%);
    box-shadow: 0 4px 12px rgba(34, 26, 62, 0.25);
    animation: zenSlotGlow 1.8s ease-in-out infinite;
    position: relative;
    z-index: 2;
}}
.zen-receipt {{
    max-width: 500px !important;
    margin: 0 auto 18px auto !important;
    padding: 24px 24px 20px 24px !important;
    background: #ffffff !important;
    border: 1px solid #e6defa !important;
    border-top: none !important;
    border-radius: 0 0 20px 20px !important;
    box-shadow: 0 22px 46px -22px rgba(64, 42, 138, 0.26) !important;
    transform-origin: top center;
    animation: zenReceiptPrint 0.72s cubic-bezier(.22,1,.36,1) both !important;
}}
.zen-receipt-head {{
    text-align: center;
    padding-bottom: 14px;
    margin-bottom: 12px;
    border-bottom: 1.5px dashed #dcd2f8;
}}
.zen-receipt-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 9px 0 !important;
    border-bottom: 1px dashed #f0ebff !important;
    font-size: 13.5px;
}}
.zen-receipt-row:last-child {{
    border-bottom: none !important;
}}


/* =====================================================================
   ZenZ Mobile-Pastel Exact Theme Override (matched to ZenZ screenshot)
   - Mesh pastel background (lavender -> pink -> peach)
   - Gradient brand wordmark (purple -> pink -> coral)
   - Pill CTA button with gradient (#7C5CFA -> #FF7AA2 -> #FFA96B)
   - Floating white rounded cards (24px) & 4 pastel quick-action tiles
   - Bottom white floating nav dock
   ===================================================================== */

.stApp {{
    background:
        radial-gradient(920px 520px at 8% 0%, #dcd2ff 0%, transparent 60%),
        radial-gradient(880px 520px at 95% 2%, #ffd4e8 0%, transparent 58%),
        radial-gradient(860px 520px at 85% 98%, #ffe1cf 0%, transparent 62%),
        radial-gradient(760px 460px at 15% 100%, #e7dcff 0%, transparent 60%),
        linear-gradient(135deg, #f3ecff 0%, #fff3f8 50%, #fff4ec 100%) !important;
    background-attachment: fixed !important;
}}

/* Floating glass-white cards matching ZenZ screens */
.zen-card, .zen-card-gold, .zen-topbar {{
    background: rgba(255, 255, 255, 0.94) !important;
    border: 1px solid rgba(255, 255, 255, 0.98) !important;
    border-radius: 26px !important;
    box-shadow: 0 20px 48px -26px rgba(124, 92, 250, 0.28), 0 4px 14px rgba(34, 26, 62, 0.04) !important;
    backdrop-filter: blur(22px) !important;
    -webkit-backdrop-filter: blur(22px) !important;
}}

/* Brand logo gradient text like "ZenZ" */
.zen-brand-title {{
    background: linear-gradient(95deg, #6b5bff 0%, #c858f2 45%, #ff6b9d 80%, #ffa96b 100%);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 800 !important;
    letter-spacing: -0.02em !important;
}}

/* Primary Pill CTA buttons matching "Get Started ->" */
div.stButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {{
    background: linear-gradient(95deg, #7c5cfa 0%, #b464f8 36%, #ff7aa2 74%, #ffa96b 100%) !important;
    color: #ffffff !important;
    border: 0 !important;
    border-radius: 999px !important;
    padding: 0.72rem 1.45rem !important;
    font-weight: 700 !important;
    box-shadow: 0 14px 30px -12px rgba(124, 92, 250, 0.65), 0 8px 20px -14px rgba(255, 122, 162, 0.55) !important;
    transition: transform 0.18s ease, box-shadow 0.2s ease, filter 0.2s ease !important;
}}
div.stButton > button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
    background: linear-gradient(95deg, #6f4ef7 0%, #a955f5 36%, #ff6b98 74%, #ff9d57 100%) !important;
    transform: translateY(-2px) !important;
    box-shadow: 0 18px 34px -12px rgba(124, 92, 250, 0.72) !important;
}}

/* Soft rounded secondary buttons */
div.stButton > button:not([kind="primary"]) {{
    border-radius: 20px !important;
    background: rgba(255, 255, 255, 0.94) !important;
    border: 1px solid #ede7fc !important;
    color: #2b214d !important;
    box-shadow: 0 10px 24px -18px rgba(124, 92, 250, 0.35) !important;
}}
div.stButton > button:not([kind="primary"]):hover {{
    background: #f5f0ff !important;
    border-color: #d3c4ff !important;
    color: #5438e0 !important;
}}

/* Pastel KPI cards echoing ZenZ Subjects tiles (Blue / Pink / Amber / Mint) */
.zen-kpi {{
    border-radius: 22px !important;
    border: 1px solid rgba(255, 255, 255, 0.95) !important;
    box-shadow: 0 12px 26px -18px rgba(124, 92, 250, 0.26) !important;
}}
.zen-kpi-grid .zen-kpi:nth-child(1),
.zen-kpi-grid-4 .zen-kpi:nth-child(1) {{
    background: linear-gradient(155deg, #edf4ff 0%, #dbeaff 100%) !important;
    border-color: #cfe0ff !important;
}}
.zen-kpi-grid .zen-kpi:nth-child(2),
.zen-kpi-grid-4 .zen-kpi:nth-child(2) {{
    background: linear-gradient(155deg, #fff0f5 0%, #ffdde9 100%) !important;
    border-color: #ffcde0 !important;
}}
.zen-kpi-grid .zen-kpi:nth-child(3),
.zen-kpi-grid-4 .zen-kpi:nth-child(3) {{
    background: linear-gradient(155deg, #fff7eb 0%, #ffe8c8 100%) !important;
    border-color: #ffdfb0 !important;
}}
.zen-kpi-grid-4 .zen-kpi:nth-child(4) {{
    background: linear-gradient(155deg, #eafcf5 0%, #d2f7e8 100%) !important;
    border-color: #b8eed8 !important;
}}

/* Smart Insight Banner in soft lavender-pink */
.zen-smart-banner {{
    background: linear-gradient(120deg, rgba(243, 236, 255, 0.95) 0%, rgba(255, 239, 246, 0.95) 100%);
    border: 1px solid #e4d8ff;
    border-radius: 20px;
    padding: 13px 18px;
    margin-bottom: 14px;
    display: flex;
    align-items: center;
    gap: 12px;
    box-shadow: 0 10px 24px -18px rgba(124, 92, 250, 0.35);
    font-size: 13px;
    color: #2c224f;
}}
.zen-smart-badge {{
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    background: linear-gradient(95deg, #7c5cfa, #ff7aa2);
    color: #fff;
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 0.06em;
}}
.zen-limit-track {{
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: rgba(124, 92, 250, 0.14);
    margin-top: 8px;
    overflow: hidden;
}}
.zen-limit-fill {{
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #7c5cfa, #ff7aa2, #ffa96b);
}}

/* ATM Hero card matching ZenZ vibrant lavender-pink-coral card */
.atm-card-visual {{
    border-radius: 28px !important;
    background:
        radial-gradient(280px 180px at 92% 6%, rgba(255, 232, 245, 0.42), transparent 65%),
        radial-gradient(260px 180px at 6% 96%, rgba(255, 190, 145, 0.34), transparent 68%),
        linear-gradient(135deg, #7c5cfa 0%, #ad64f8 46%, #ff7aa2 100%) !important;
    box-shadow: 0 26px 52px -22px rgba(124, 92, 250, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.5) !important;
}}

/* Bottom floating dock — pure white pill with soft purple active tab */
.st-key-zen_dock {{
    background: rgba(255, 255, 255, 0.96) !important;
    border: 1px solid rgba(255, 255, 255, 1) !important;
    border-radius: 28px !important;
    box-shadow: 0 22px 50px -16px rgba(124, 92, 250, 0.34), 0 4px 16px rgba(34, 26, 62, 0.06) !important;
}}

/* Progress bar gradient */
.zen-bar-fill-gold {{
    background: linear-gradient(90deg, #7c5cfa, #ff7aa2, #ffa96b) !important;
}}

</style>
"""
    _html(css)


# ---------------------------------------------------------------------------
# Khởi tạo session state & Callbacks an toàn
# ---------------------------------------------------------------------------
def init_state() -> None:
    if "atm" not in st.session_state:
        st.session_state.atm = tao_atm_mau(seed_history=True)
    defaults: dict[str, Any] = {
        "current_tk": None,
        "active_tab": "home",
        "login_card": "TK001",
        "login_pin": "",
        "login_feedback": None,
        "session_start": None,
        "wd_amt_text": "500,000",
        "wd_note": "",
        "tf_to": "TK002",
        "tf_amt_text": "500,000",
        "tf_note": "",
        "last_receipt": None,
        "show_burst": False,
        "flow_selected": "auth",
        "admin_unlocked": False,
        "benchmark_data": None,
        "hist_filter": "Tất cả",
        "hist_sort": "Mới nhất",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _cb_format_amount(state_key: str) -> None:
    """Callback định dạng dấu phẩy tự động ngay khi người dùng nhập số tiền."""
    raw = str(st.session_state.get(state_key, ""))
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits:
        st.session_state[state_key] = f"{int(digits):,}"
    else:
        st.session_state[state_key] = ""


def _cb_set_amount(state_key: str, val: int) -> None:
    st.session_state[state_key] = f"{int(val):,}"


def _cb_select_demo_card(card_no: str, pin_code: str) -> None:
    st.session_state.login_card = card_no
    st.session_state.login_pin = pin_code
    st.session_state.login_feedback = None


def _cb_nav(tab_name: str) -> None:
    st.session_state.active_tab = tab_name
    st.session_state.show_burst = False
    if tab_name not in ("withdraw", "transfer"):
        st.session_state.last_receipt = None


def _cb_select_flow(stage_key: str) -> None:
    st.session_state.flow_selected = stage_key


def _cb_logout() -> None:
    st.session_state.current_tk = None
    st.session_state.login_pin = ""
    st.session_state.login_feedback = None
    st.session_state.session_start = None
    st.session_state.last_receipt = None
    st.session_state.show_burst = False
    st.session_state.active_tab = "home"


# ---------------------------------------------------------------------------
# Biểu đồ SVG sắc nét (không phụ thuộc pandas/pyarrow)
# ---------------------------------------------------------------------------
def render_donut_svg(segments: list[tuple[str, int, str]], center_label: str, center_value: str) -> str:
    total = sum(v for _, v, _ in segments)
    r = 66
    cx, cy = 88, 88
    circ = 2 * 3.14159265 * r
    arcs = []
    if total <= 0:
        arcs.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="rgba(110,86,245,0.10)" stroke-width="18" />')
    else:
        offset = 0.0
        for _, val, color in segments:
            if val <= 0:
                continue
            frac = val / total
            dash = frac * circ
            arcs.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
                f'stroke-width="18" stroke-dasharray="{dash:.2f} {circ:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})" '
                f'stroke-linecap="butt" />'
            )
            offset += dash

    legend_rows = []
    for label, val, color in segments:
        pct = (val / total * 100) if total > 0 else 0
        legend_rows.append(
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:14px;padding:7px 0;border-bottom:1px solid #f2ecff;">'
            f'<div style="display:flex;align-items:center;gap:9px;white-space:nowrap;">'
            f'<span style="width:10px;height:10px;border-radius:3px;background:{color};display:inline-block;"></span>'
            f'<span style="font-size:13px;color:#4a406e;">{_esc(label)}</span></div>'
            f'<div style="text-align:right;white-space:nowrap;">'
            f'<span class="mono" style="font-size:13px;font-weight:700;color:#221a3e;">{format_vnd(val)}</span>'
            f'<span style="font-size:11.5px;color:#726992;margin-left:7px;">({pct:.0f}%)</span></div></div>'
        )

    return (
        f'<div style="display:flex;align-items:center;gap:28px;flex-wrap:wrap;">'
        f'<div style="position:relative;width:176px;height:176px;flex-shrink:0;">'
        f'<svg viewBox="0 0 176 176" width="176" height="176">'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#f0ebff" stroke-width="18" />'
        f'{"".join(arcs)}'
        f'</svg>'
        f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 18px;">'
        f'<div style="font-size:10.5px;color:#726992;text-transform:uppercase;letter-spacing:0.06em;">{_esc(center_label)}</div>'
        f'<div class="mono" style="font-size:13.5px;font-weight:700;color:#5438e0;margin-top:3px;">{_esc(center_value)}</div>'
        f'</div></div>'
        f'<div style="flex:1;min-width:240px;">{"".join(legend_rows)}</div></div>'
    )


def render_shield_gauge_svg(score: int) -> str:
    score = max(0, min(100, int(score)))
    r = 68
    circ = 2 * 3.14159265 * r
    dash = (score / 100) * circ
    color = "#16b38b" if score >= 85 else ("#5438e0" if score >= 60 else "#dc3c4b")
    tier = "Rất an toàn" if score >= 85 else ("Khá an toàn" if score >= 60 else "Cần chú ý")
    return (
        f'<div style="position:relative;width:184px;height:184px;margin:0 auto;">'
        f'<svg viewBox="0 0 184 184" width="184" height="184">'
        f'<defs><linearGradient id="shieldGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="#5438e0"/><stop offset="100%" stop-color="{color}"/>'
        f'</linearGradient></defs>'
        f'<circle cx="92" cy="92" r="{r}" fill="rgba(22,179,139,0.06)" stroke="rgba(110,86,245,0.12)" stroke-width="13"/>'
        f'<circle cx="92" cy="92" r="{r}" fill="none" stroke="url(#shieldGrad)" stroke-width="13" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {circ:.2f}" transform="rotate(-90 92 92)"/>'
        f'</svg>'
        f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;">'
        f'<div class="mono" style="font-size:38px;font-weight:800;color:#221a3e;line-height:1;">{score}</div>'
        f'<div style="font-size:11px;color:#726992;margin-top:4px;letter-spacing:0.06em;text-transform:uppercase;">Shield Score</div>'
        f'<div style="font-size:12px;font-weight:700;color:{color};margin-top:4px;">{tier}</div>'
        f'</div></div>'
    )


def render_benchmark_chart_svg(
    title: str,
    ns: list[int],
    series_a: tuple[str, list[float], str],
    series_b: tuple[str, list[float], str],
) -> str:
    w, h = 440, 210
    pad_l, pad_r, pad_t, pad_b = 58, 20, 24, 38
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    max_y = max(max(series_a[1] + series_b[1], default=0.001), 0.001) * 1.15

    def px(i: int) -> float:
        if len(ns) == 1:
            return pad_l + plot_w / 2
        return pad_l + (i / (len(ns) - 1)) * plot_w

    def py(v: float) -> float:
        return pad_t + plot_h - (v / max_y) * plot_h

    grid = []
    for step in range(4):
        gy = pad_t + (step / 3) * plot_h
        gval = max_y * (1 - step / 3)
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#eae3fc" stroke-dasharray="3 3"/>'
            f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="#726992" font-size="10" font-family="JetBrains Mono, monospace">{gval:.3f}</text>'
        )

    x_labels = [
        f'<text x="{px(i):.1f}" y="{h - 12}" text-anchor="middle" fill="#4a406e" font-size="11" font-family="JetBrains Mono, monospace">n={n:,}</text>'
        for i, n in enumerate(ns)
    ]

    def draw_series(vals: list[float], color: str) -> str:
        pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))
        dots = "".join(
            f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="4" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>'
            for i, v in enumerate(vals)
        )
        return f'<polyline fill="none" stroke="{color}" stroke-width="2.6" points="{pts}"/>{dots}'

    return (
        f'<div class="zen-card" style="padding:18px 20px;margin-bottom:14px;">'
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px;flex-wrap:wrap;">'
        f'<div style="font-size:13.5px;font-weight:700;color:#221a3e;">{_esc(title)}</div>'
        f'<div style="display:flex;gap:12px;font-size:11px;white-space:nowrap;">'
        f'<span style="color:{series_a[2]};">● {_esc(series_a[0])}</span>'
        f'<span style="color:{series_b[2]};">● {_esc(series_b[0])}</span>'
        f'</div></div>'
        f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-height:220px;">'
        f'{"".join(grid)}{"".join(x_labels)}'
        f'{draw_series(series_a[1], series_a[2])}'
        f'{draw_series(series_b[1], series_b[2])}'
        f'<text x="{pad_l}" y="13" fill="#8d84ab" font-size="9.5" font-family="Be Vietnam Pro, sans-serif">Đơn vị: mili-giây (ms)</text>'
        f'</svg></div>'
    )


# ---------------------------------------------------------------------------
# Thành phần dùng chung: Card ATM, Topbar, Receipt, Success Burst, Dock
# ---------------------------------------------------------------------------
def render_card_visual(
    so_the: str,
    ten: str,
    hang_the: str = "Signature Noir",
    so_du: Optional[int] = None,
    locked: bool = False,
    hide_balance: Optional[bool] = None,
) -> str:
    cls = "atm-card-visual atm-card-locked" if locked else "atm-card-visual"
    badge = (
        '<span class="zen-pill pill-rose">ĐÃ KHÓA</span>'
        if locked
        else '<span class="zen-pill pill-hero">Hoạt động</span>'
    )
    hidden = st.session_state.get("hide_balance", False) if hide_balance is None else bool(hide_balance)
    bal_text = "•••••• đ" if (hidden or so_du is None) else format_vnd(so_du)
    balance_block = (
        f'<div style="font-size:11px;color:rgba(255,255,255,0.82);letter-spacing:0.08em;text-transform:uppercase;">Số dư khả dụng</div>'
        f'<div class="atm-card-balance">{bal_text}</div>'
        if so_du is not None
        else '<div style="font-size:12px;color:rgba(255,255,255,0.85);letter-spacing:0.06em;">Xác thực bảo mật bằng PBKDF2-SHA256</div>'
    )
    masked_num = f"{so_the[:2]}•• •••• •••• {so_the[-3:]}" if len(so_the) >= 5 else f"{so_the or 'TK•••'}"
    return (
        f'<div class="{cls}">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<div style="display:flex;align-items:center;gap:12px;">'
        f'<div class="atm-chip"></div>'
        f'<div><div style="font-size:13px;font-weight:800;letter-spacing:0.10em;color:#ffffff;">ZENATM</div>'
        f'<div style="font-size:10.5px;color:rgba(255,255,255,0.82);">{_esc(hang_the)}</div></div></div>'
        f'{badge}</div>'
        f'<div class="atm-card-number">{_esc(masked_num)}</div>'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;">'
        f'<div>{balance_block}</div>'
        f'<div style="text-align:right;">'
        f'<div style="font-size:10px;color:rgba(255,255,255,0.80);letter-spacing:0.08em;text-transform:uppercase;">Chủ tài khoản</div>'
        f'<div style="font-size:13.5px;font-weight:700;color:#ffffff;letter-spacing:0.03em;">{_esc(ten or "KHÁCH HÀNG ZENATM")}</div>'
        f'</div></div></div>'
    )


def render_success_and_receipt(receipt: dict[str, Any], with_burst: bool) -> None:
    is_wd = receipt["loai"] == "RUT"
    title_text = "Rút tiền thành công!" if is_wd else "Đã chuyển thành công!"
    sub_text = (
        f"Vui lòng nhận tiền mặt từ khay trả tiền. Đang chuẩn bị in biên lai..."
        if is_wd
        else f"Đã chuyển tức thời sang tài khoản <strong>{_esc(receipt['den'])}</strong> ({_esc(receipt['ten_nhan'])}). Đang in biên lai..."
    )

    if with_burst:
        stage_ph = st.empty()
        with stage_ph.container():
            _html(f"""
<div class="zen-success-stage">
<div class="zen-success-ring">
<svg viewBox="0 0 52 52"><path d="M14 27l8 8 16-17"/></svg>
</div>
<div class="zen-success-title">{title_text}</div>
<div class="zen-success-amt">{format_vnd(receipt["tien"])}</div>
<div class="zen-success-sub">{sub_text}</div>
</div>
""")
        time.sleep(1.35)
        stage_ph.empty()
        st.session_state.show_burst = False

    # Banner xác nhận gọn luôn hiển thị phía trên biên lai
    banner_sub = (
        f"Đã rút thành công từ tài khoản {_esc(receipt['tk'])}"
        if is_wd
        else f"Đã chuyển đến {_esc(receipt['den'])} — {_esc(receipt['ten_nhan'])}"
    )
    _html(f"""
<div class="zen-done-banner">
<div class="zen-done-dot">✓</div>
<div>
<div style="font-size:15px;font-weight:800;color:#0d6e4c;">{title_text}</div>
<div style="font-size:12.5px;color:#4a406e;margin-top:2px;">{banner_sub} · <span class="mono" style="font-weight:700;">{format_vnd(receipt["tien"])}</span></div>
</div>
</div>
<div class="zen-printer-slot"></div>
""")

    rows = [
        ("Mã giao dịch", f'<span class="mono" style="color:#5438e0;">{_esc(receipt["ma"])}</span>'),
        ("Loại giao dịch", "Rút tiền mặt" if is_wd else "Chuyển khoản nội bộ"),
        ("Tài khoản nguồn", f'<span class="mono">{_esc(receipt["tk"])}</span> — {_esc(receipt["ten_gui"])}'),
    ]
    if not is_wd and receipt.get("den"):
        rows.append(("Tài khoản nhận", f'<span class="mono">{_esc(receipt["den"])}</span> — {_esc(receipt["ten_nhan"])}'))
    rows.extend([
        ("Số tiền", f'<span class="mono" style="color:#0e9f76;font-size:15.5px;font-weight:700;">{format_vnd(receipt["tien"])}</span>'),
        ("Nội dung", _esc(receipt["noi_dung"])),
        ("Số dư sau giao dịch", f'<span class="mono">{format_vnd(receipt["so_du_sau"])}</span>'),
        ("Thời gian", receipt["tg"].strftime("%d/%m/%Y · %H:%M:%S")),
        ("Trạng thái", '<span class="zen-pill pill-jade">Thành công</span>'),
    ])
    row_html = "".join(
        f'<div class="zen-receipt-row"><span class="zen-receipt-k">{k}</span><span class="zen-receipt-v">{v}</span></div>'
        for k, v in rows
    )
    _html(f"""
<div class="zen-receipt">
<div class="zen-receipt-head">
<div style="font-size:15px;font-weight:800;color:#5438e0;letter-spacing:0.08em;">BIÊN LAI ĐIỆN TỬ ZENATM</div>
<div style="font-size:12px;color:#726992;margin-top:3px;">Xác nhận hạch toán hoàn tất trên hệ thống</div>
</div>
{row_html}
</div>
""")

    txt_lines = [
        "=== BIEN LAI GIAO DICH ZENATM ===",
        f"Ma giao dich       : {receipt['ma']}",
        f"Loai giao dich     : {'Rut tien mat' if is_wd else 'Chuyen khoan noi bo'}",
        f"Tai khoan nguon    : {receipt['tk']} - {receipt['ten_gui']}",
    ]
    if not is_wd and receipt.get("den"):
        txt_lines.append(f"Tai khoan nhan     : {receipt['den']} - {receipt['ten_nhan']}")
    txt_lines.extend([
        f"So tien            : {format_vnd(receipt['tien'], ' VND')}",
        f"Noi dung           : {receipt['noi_dung']}",
        f"So du sau giao dich: {format_vnd(receipt['so_du_sau'], ' VND')}",
        f"Thoi gian          : {receipt['tg'].strftime('%d/%m/%Y %H:%M:%S')}",
        "Trang thai         : THANH CONG",
    ])
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Tải biên lai (.txt)",
            data="\n".join(txt_lines).encode("utf-8"),
            file_name=f"BienLai_{receipt['ma']}.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with c2:
        if st.button("Đóng biên lai & giao dịch tiếp", use_container_width=True):
            st.session_state.last_receipt = None
            st.rerun()

def render_topbar(atm: ATM, tk: str) -> None:
    acc = atm.accounts[tk]
    col_l, col_r = st.columns([5, 1.3], vertical_alignment="center")
    with col_l:
        _html(f"""
<div class="zen-topbar" style="margin-bottom:0;">
<div class="zen-brand">
<div class="zen-logo-mark">◈</div>
<div>
<div class="zen-brand-title">ZenATM</div>
<div class="zen-brand-sub">Ngân hàng mô phỏng · ZenZ</div>
</div>
</div>
<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;justify-content:flex-end;">
<div style="text-align:right;font-size:12.5px;line-height:1.35;">
<div style="font-weight:700;color:#221a3e;">{_esc(acc["ten"])}</div>
<div class="mono" style="color:#726992;font-size:11.5px;">Tài khoản {_esc(tk)} · {atm.hom_nay().strftime("%d/%m/%Y")}</div>
</div>
<div class="zen-status-pill"><span class="zen-dot-live"></span>Trực tuyến</div>
</div>
</div>
""")
    with col_r:
        st.button("Đăng xuất", key="btn_logout_top", on_click=_cb_logout, use_container_width=True)
    _html('<div style="height:18px;"></div>')


def render_bottom_dock() -> None:
    items = [
        ("home", "Trang chủ"),
        ("withdraw", "Rút tiền"),
        ("transfer", "Chuyển khoản"),
        ("history", "Lịch sử"),
        ("security", "Bảo mật"),
        ("admin", "Quản trị"),
    ]
    with st.container(key="zen_dock"):
        cols = st.columns(len(items))
        for col, (t_key, label) in zip(cols, items):
            with col:
                st.button(
                    label,
                    key=f"dock_btn_{t_key}",
                    on_click=_cb_nav,
                    args=(t_key,),
                    use_container_width=True,
                )


def render_txn_row(gd: dict[str, Any], viewer_tk: Optional[str] = None) -> str:
    is_valid = gd["trang_thai"] == "HIEU_LUC"
    is_incoming = (viewer_tk is not None and gd["loai"] == "CHUYEN" and gd.get("den") == viewer_tk)

    if gd["loai"] == "RUT":
        ico_bg, ico_fg, sym = "#f0ebff", "#5438e0", "↓"
        amt_str, amt_color = f"-{format_vnd(gd['tien'])}", "#5438e0"
        type_label = "Rút tiền mặt"
    elif is_incoming:
        ico_bg, ico_fg, sym = "rgba(16,185,129,0.16)", "#16b38b", "↙"
        amt_str, amt_color = f"+{format_vnd(gd['tien'])}", "#16b38b"
        type_label = f"Nhận từ {gd['tk']}"
    else:
        ico_bg, ico_fg, sym = "rgba(148,163,184,0.14)", "#4a406e", "↗"
        amt_str, amt_color = f"-{format_vnd(gd['tien'])}", "#4a406e"
        type_label = f"Chuyển đến {gd.get('den', '')}"

    if not is_valid:
        badge_html = '<span class="zen-pill pill-hero">Đã hoàn tác</span>'
        amt_style = f"color:#8d84ab;text-decoration:line-through;"
    else:
        badge_html = '<span class="zen-pill pill-jade">Hiệu lực</span>'
        amt_style = f"color:{amt_color};"

    return (
        f'<div class="zen-txn-row">'
        f'<div class="zen-txn-left">'
        f'<div class="zen-txn-ico" style="background:{ico_bg};color:{ico_fg};">{sym}</div>'
        f'<div style="min-width:0;">'
        f'<div class="zen-txn-title">{_esc(gd["noi_dung"])}</div>'
        f'<div class="zen-txn-meta">'
        f'<span class="mono" style="color:#6e56f5;">{_esc(gd["ma"])}</span>'
        f'<span>·</span><span>{_esc(type_label)}</span>'
        f'<span>·</span><span>{gd["tg"].strftime("%d/%m/%Y %H:%M")}</span>'
        f'</div></div></div>'
        f'<div class="zen-txn-right">'
        f'<div class="zen-txn-amt" style="{amt_style}">{amt_str}</div>'
        f'{badge_html}'
        f'</div></div>'
    )


# ---------------------------------------------------------------------------
# Sơ đồ luồng dữ liệu hợp nhất tương tác (Diagram + Real-time Status + Inspector)
# ---------------------------------------------------------------------------
def render_interactive_data_flow(atm: ATM, current_tk: str) -> None:
    acc = atm.accounts[current_tk]
    da_rut = atm.dong_bo_han_muc_ngay(current_tk)
    locked_count = sum(1 for a in atm.accounts.values() if a["khoa"])
    valid_txns = [g for g in atm.history if g["trang_thai"] == "HIEU_LUC"]
    last_stage = atm.last_trace.get("stage", "auth")

    stages = [
        ("auth", "1. Xác thực", "dict · O(1)", f"{len(atm.accounts)} tài khoản" if locked_count == 0 else f"{locked_count} đang khóa"),
        ("validate", "2. Điều kiện", "Hạn mức", f"Còn {format_vnd(max(0, atm.lim_day - da_rut), ' đ')}"),
        ("ledger", "3. Sổ cái", "list · O(1)", f"{len(atm.history)} bản ghi"),
        ("undo", "4. Hoàn tác", "stack · LIFO", f"{len(atm.undo_stack)} có thể đảo"),
        ("mini", "5. Sao kê mini", "deque(5)", f"{len(acc['mini'])}/5 gần nhất"),
        ("heap", "6. Top-k", "heap · O(n log k)", f"{len(valid_txns)} hiệu lực"),
    ]

    _html(f"""
<div class="zen-card zen-card-gold" style="margin-top:8px;">
<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap;margin-bottom:10px;">
<div>
<div class="zen-section-title">Luồng dữ liệu ATM trực tiếp & kiểm tra tài khoản</div>
<div class="zen-section-sub" style="margin-bottom:4px;">Nhấn vào từng giai đoạn bên dưới để xem trạng thái thời gian thực và chi tiết các tài khoản giao dịch liên quan.</div>
</div>
<div class="zen-pill pill-jade">Cập nhật: {atm.last_trace["time"].strftime("%H:%M:%S")} · {_esc(atm.last_trace["status"])}</div>
</div>
<div style="font-size:12.5px;color:#4a406e;padding:10px 14px;border-radius:12px;background:rgba(212,175,55,0.08);border:1px solid rgba(212,175,55,0.22);margin-bottom:16px;">
<strong style="color:#5438e0;">Sự kiện gần nhất:</strong> {_esc(atm.last_trace["message"])}
</div>
<div class="zen-flow-connector"></div>
</div>
""")

    cols = st.columns(len(stages))
    for col, (key, title, badge, meta) in zip(cols, stages):
        with col:
            is_sel = (st.session_state.flow_selected == key)
            btn_type = "primary" if is_sel else "secondary"
            st.button(
                title,
                key=f"flow_btn_{key}",
                type=btn_type,
                on_click=_cb_select_flow,
                args=(key,),
                use_container_width=True,
            )
            tag_color = "#16b38b" if key == last_stage else "#726992"
            _html(
                f'<div class="zen-flow-node-meta mono" style="color:#6e56f5;">{_esc(badge)}</div>'
                f'<div class="zen-flow-node-meta" style="color:{tag_color};">{_esc(meta)}</div>'
            )

    # Khung kiểm tra chi tiết theo đúng giai đoạn người dùng nhấn
    sel = st.session_state.flow_selected
    _html('<div style="height:10px;"></div>')

    if sel == "auth":
        rows = []
        for k, a in atm.accounts.items():
            st_pill = (
                '<span class="zen-pill pill-rose">Bị khóa</span>'
                if a["khoa"]
                else (
                    '<span class="zen-pill pill-hero">Cảnh báo</span>'
                    if a["sai_pin"] > 0
                    else '<span class="zen-pill pill-jade">Hoạt động</span>'
                )
            )
            hl = ' style="background:rgba(212,175,55,0.07);"' if k == current_tk else ""
            rows.append(
                f'<tr{hl}><td class="mono" style="font-weight:700;color:#5438e0;">{_esc(k)}</td>'
                f'<td>{_esc(a["ten"])}</td>'
                f'<td class="mono">{_fmt_bal(a["so_du"])}</td>'
                f'<td class="mono">{a["sai_pin"]}/{atm.max_tries}</td>'
                f'<td>{st_pill}</td></tr>'
            )
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Chi tiết bảng tài khoản (dict · tra cứu theo khóa trung bình O(1))</div>
<div class="zen-section-sub">Tài khoản đang đăng nhập được tô sáng. Bộ đếm sai mã PIN lưu trực tiếp trên từng hồ sơ tài khoản để chống lách khóa.</div>
<div class="zen-table-wrap"><table class="zen-table">
<thead><tr><th>Mã tài khoản</th><th>Chủ tài khoản</th><th>Số dư</th><th>Lần sai PIN</th><th>Trạng thái</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div></div>
""")

    elif sel == "validate":
        con_lai_ngay = max(0, atm.lim_day - da_rut)
        max_co_the_rut = max(0, min(atm.lim_txn, con_lai_ngay, acc["so_du"] - atm.min_bal))
        max_co_the_rut = (max_co_the_rut // atm.denom) * atm.denom
        checks = [
            ("Trạng thái thẻ", "Đang mở, sẵn sàng giao dịch" if not acc["khoa"] else "Đang bị khóa", not acc["khoa"]),
            ("Bội số mệnh giá", f"Số tiền rút phải chia hết cho {format_vnd(atm.denom)}", True),
            ("Hạn mức mỗi lần", f"Tối đa {format_vnd(atm.lim_txn)} / giao dịch", True),
            ("Hạn mức còn lại trong ngày", f"Đã rút {format_vnd(da_rut)} · Còn {format_vnd(con_lai_ngay)}", con_lai_ngay >= atm.denom),
            ("Số dư tối thiểu duy trì", f"Luôn giữ tối thiểu {format_vnd(atm.min_bal)}", acc["so_du"] >= atm.min_bal),
        ]
        check_parts = []
        for t, d, ok in checks:
            pill = '<span class="zen-pill pill-jade">Đạt</span>' if ok else '<span class="zen-pill pill-rose">Chặn</span>'
            check_parts.append(
                f'<div class="zen-txn-row">'
                f'<div><div class="zen-txn-title">{_esc(t)}</div><div class="zen-txn-meta">{_esc(d)}</div></div>'
                f'<div>{pill}</div></div>'
            )
        check_html = "".join(check_parts)
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Bộ kiểm tra điều kiện giao dịch — tài khoản {_esc(current_tk)}</div>
<div class="zen-section-sub">Số tiền tối đa có thể rút ngay lúc này: <strong class="mono" style="color:#5438e0;">{format_vnd(max_co_the_rut)}</strong></div>
{check_html}
</div>
""")

    elif sel == "ledger":
        rows = []
        for gd in reversed(atm.history[-10:]):
            loai_txt = "Rút tiền mặt" if gd["loai"] == "RUT" else f"Chuyển → {gd['den']}"
            st_pill = (
                '<span class="zen-pill pill-jade">Hiệu lực</span>'
                if gd["trang_thai"] == "HIEU_LUC"
                else '<span class="zen-pill pill-hero">Đã hoàn tác</span>'
            )
            rows.append(
                f'<tr><td class="mono" style="color:#5438e0;">{_esc(gd["ma"])}</td>'
                f'<td class="mono">{_esc(gd["tk"])} · {_esc(atm.accounts[gd["tk"]]["ten"])}</td>'
                f'<td>{_esc(loai_txt)}</td>'
                f'<td class="mono">{format_vnd(gd["tien"])}</td>'
                f'<td>{st_pill}</td></tr>'
            )
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Sổ cái giao dịch gần nhất (list chỉ ghi thêm · {len(atm.history)} bản ghi)</div>
<div class="zen-section-sub">Hiển thị tối đa 10 giao dịch mới nhất kèm đầy đủ tài khoản thực hiện và trạng thái hiệu lực.</div>
<div class="zen-table-wrap"><table class="zen-table">
<thead><tr><th>Mã</th><th>Tài khoản thực hiện</th><th>Nghiệp vụ</th><th>Số tiền</th><th>Trạng thái</th></tr></thead>
<tbody>{"".join(rows) if rows else '<tr><td colspan="5" style="text-align:center;color:#726992;">Chưa có giao dịch nào.</td></tr>'}</tbody></table></div></div>
""")

    elif sel == "undo":
        stack_preview = list(reversed(atm.undo_stack[-6:]))
        items_html = []
        for idx, gd in enumerate(stack_preview):
            top_tag = '<span class="zen-pill pill-hero" style="margin-right:8px;">Đỉnh ngăn xếp</span>' if idx == 0 else ""
            owner_note = "Bạn có thể hoàn tác" if (idx == 0 and gd["tk"] == current_tk) else (
                f"Thuộc tài khoản {gd['tk']}" if idx == 0 else "Chờ ở tầng dưới"
            )
            recv_tag = f' → {_esc(gd["den"])}' if gd.get("den") else ""
            items_html.append(
                f'<div class="zen-txn-row">'
                f'<div><div class="zen-txn-title">{top_tag}<span class="mono" style="color:#5438e0;">{_esc(gd["ma"])}</span> — {_esc(gd["noi_dung"])}</div>'
                f'<div class="zen-txn-meta">Tài khoản: <span class="mono">{_esc(gd["tk"])}</span>'
                f'{recv_tag} · {owner_note}</div></div>'
                f'<div class="zen-txn-amt" style="color:#221a3e;">{format_vnd(gd["tien"])}</div></div>'
            )
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Ngăn xếp hoàn tác (stack · LIFO — vào sau ra trước)</div>
<div class="zen-section-sub">Chỉ hoàn tác được giao dịch ở đỉnh ngăn xếp thuộc về tài khoản đang đăng nhập. Sau khi kiểm tra hợp lệ mới lấy khỏi ngăn xếp và đánh dấu trạng thái.</div>
{"".join(items_html) if items_html else '<div style="text-align:center;color:#726992;padding:18px;">Ngăn xếp hoàn tác đang trống.</div>'}
</div>
""")

    elif sel == "mini":
        mini_list = atm.sao_ke_mini(current_tk)
        cards = "".join(render_txn_row(gd, viewer_tk=current_tk) for gd in mini_list)
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Sao kê rút gọn của tài khoản {_esc(current_tk)} (deque tối đa 5 giao dịch)</div>
<div class="zen-section-sub">Khi phát sinh giao dịch thứ 6, hệ thống tự động loại giao dịch cũ nhất ở đầu cửa sổ trong thời gian O(1).</div>
{cards if cards else '<div style="text-align:center;color:#726992;padding:18px;">Tài khoản chưa có giao dịch nào trong sao kê mini.</div>'}
</div>
""")

    else:  # heap
        top_list = top_k(atm.history, 5, chi_hieu_luc=True)
        rows = []
        for rank, gd in enumerate(top_list, start=1):
            recv = f" → {_esc(gd['den'])} ({_esc(atm.accounts[gd['den']]['ten'])})" if gd.get("den") else ""
            rows.append(
                f'<tr><td class="mono" style="color:#5438e0;font-weight:700;">#{rank}</td>'
                f'<td class="mono">{_esc(gd["ma"])}</td>'
                f'<td><span class="mono">{_esc(gd["tk"])}</span> ({_esc(atm.accounts[gd["tk"]]["ten"])}){recv}</td>'
                f'<td class="mono" style="color:#16b38b;font-weight:700;">{format_vnd(gd["tien"])}</td></tr>'
            )
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Top 5 giao dịch còn hiệu lực lớn nhất (Min-Heap · O(n log k))</div>
<div class="zen-section-sub">Lọc trực tiếp từ sổ cái chung mà không làm thay đổi thứ tự thời gian gốc.</div>
<div class="zen-table-wrap"><table class="zen-table">
<thead><tr><th>Hạng</th><th>Mã</th><th>Tài khoản giao dịch</th><th>Giá trị</th></tr></thead>
<tbody>{"".join(rows) if rows else '<tr><td colspan="4" style="text-align:center;color:#726992;">Chưa có giao dịch hiệu lực.</td></tr>'}</tbody></table></div></div>
""")


# ---------------------------------------------------------------------------
# Các màn hình chính
# ---------------------------------------------------------------------------
def page_login(atm: ATM) -> None:
    _html("""
<div class="zen-login-hero">
<h1 class="zen-brand-title" style="font-size:46px;font-weight:800;margin:0 0 8px 0;line-height:1.1;letter-spacing:-0.03em;">ZenATM</h1>
<p style="font-size:15px;font-weight:500;color:#221a3e;margin:0 auto;max-width:460px;line-height:1.55;">
Rút nhanh. Chuyển gọn. An tâm.<br>Ngân hàng mô phỏng của bạn.
</p>
<div class="zen-mascot-wrap">
<svg viewBox="0 0 280 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Minh họa ví ZenATM">
<defs>
<linearGradient id="zenCardG" x1="0%" y1="0%" x2="100%" y2="100%">
<stop offset="0%" stop-color="#ff7aa2"/>
<stop offset="100%" stop-color="#ffa96b"/>
</linearGradient>
<linearGradient id="zenWalletG" x1="0%" y1="0%" x2="100%" y2="100%">
<stop offset="0%" stop-color="#a890ff"/>
<stop offset="100%" stop-color="#8b6ef7"/>
</linearGradient>
<linearGradient id="zenClaspG" x1="0%" y1="0%" x2="100%" y2="100%">
<stop offset="0%" stop-color="#7c5cfa"/>
<stop offset="100%" stop-color="#6847ec"/>
</linearGradient>
</defs>
<ellipse cx="140" cy="182" rx="82" ry="9" fill="#e6dcff" opacity="0.78"/>
<g class="zen-coin-a">
<circle cx="48" cy="74" r="21" fill="#ffd95a"/>
<circle cx="48" cy="74" r="14" fill="none" stroke="#fff7d6" stroke-width="3.2"/>
</g>
<g class="zen-coin-b">
<circle cx="234" cy="60" r="16" fill="#ffd95a"/>
<circle cx="234" cy="60" r="10.5" fill="none" stroke="#fff7d6" stroke-width="2.6"/>
</g>
<g class="zen-spark-a">
<path d="M40 128 L44 139 L55 143 L44 147 L40 158 L36 147 L25 143 L36 139 Z" fill="#ff8ab5"/>
</g>
<g class="zen-spark-b">
<path d="M222 152 L226 164 L238 168 L226 172 L222 184 L218 172 L206 168 L218 164 Z" fill="#a88cff"/>
</g>
<g transform="rotate(-10 138 66)">
<rect x="78" y="34" width="122" height="72" rx="14" fill="url(#zenCardG)"/>
<rect x="93" y="49" width="22" height="16" rx="4" fill="#ffe799"/>
</g>
<rect x="64" y="76" width="148" height="100" rx="28" fill="url(#zenWalletG)"/>
<circle cx="106" cy="122" r="5.5" fill="#2c224f"/>
<circle cx="144" cy="122" r="5.5" fill="#2c224f"/>
<ellipse cx="94" cy="134" rx="9" ry="4.5" fill="#ff9cc0" opacity="0.88"/>
<ellipse cx="156" cy="134" rx="9" ry="4.5" fill="#ff9cc0" opacity="0.88"/>
<path d="M113 135 Q125 147 137 135" fill="none" stroke="#2c224f" stroke-width="3.6" stroke-linecap="round"/>
<rect x="172" y="108" width="54" height="36" rx="18" fill="url(#zenClaspG)"/>
<circle cx="191" cy="126" r="6" fill="#ffe799"/>
</svg>
</div>
</div>
""")

    col_left, col_right = st.columns([1.05, 1], gap="large")
    preview_tk = chuan_hoa_so_the(st.session_state.login_card)
    preview_acc = atm.accounts.get(preview_tk)

    with col_left:
        _html(render_card_visual(
            so_the=preview_tk or "TK001",
            ten=preview_acc["ten"] if preview_acc else "KHÁCH HÀNG ZENATM",
            hang_the=preview_acc["hang_the"] if preview_acc else "Signature Noir",
            so_du=None,
            locked=bool(preview_acc and preview_acc["khoa"]),
        ))
        _html("""
<div class="zen-card" style="margin-top:18px;padding:18px 22px;">
<div style="font-size:12.5px;font-weight:700;color:#5438e0;margin-bottom:10px;letter-spacing:0.04em;text-transform:uppercase;">Lớp bảo vệ đang kích hoạt</div>
<div style="font-size:13px;color:#4a406e;line-height:1.8;">
• Mã PIN băm có muối PBKDF2-SHA256 (100,000 vòng lặp)<br>
• Tự động khóa thẻ sau 3 lần nhập sai liên tiếp<br>
• Thông báo lỗi đăng nhập chung, không tiết lộ dữ liệu thẻ
</div>
</div>
""")

    with col_right:
        _html('<div class="zen-card zen-card-gold"><div class="zen-section-title">Đăng nhập tài khoản</div><div class="zen-section-sub">Nhập số thẻ mô phỏng và mã PIN gồm 4 chữ số.</div>')
        card_val = st.text_input("Số thẻ / Mã tài khoản", key="login_card", placeholder="Ví dụ: TK001")
        pin_val = st.text_input("Mã PIN (4 chữ số)", key="login_pin", type="password", max_chars=PIN_LEN, placeholder="••••")

        if st.session_state.login_feedback:
            lvl, msg = st.session_state.login_feedback
            if lvl == "error":
                st.error(msg)
            elif lvl == "warn":
                st.warning(msg)

        if st.button("Xác thực & vào giao dịch", type="primary", use_container_width=True):
            tk_clean = chuan_hoa_so_the(card_val)
            pin_clean = str(pin_val or "").strip()
            if not tk_clean:
                st.session_state.login_feedback = ("warn", "Vui lòng nhập số thẻ trước khi tiếp tục.")
                st.rerun()
            elif not kiem_tra_dinh_dang_pin(pin_clean, atm.pin_len):
                st.session_state.login_feedback = ("warn", f"Mã PIN hợp lệ phải gồm đúng {atm.pin_len} chữ số.")
                st.rerun()
            else:
                kq = atm.dang_nhap(tk_clean, pin_clean)
                if kq == "OK":
                    st.session_state.current_tk = tk_clean
                    st.session_state.session_start = datetime.now()
                    st.session_state.login_feedback = None
                    st.session_state.active_tab = "home"
                    st.rerun()
                elif kq == "KHOA":
                    st.session_state.login_feedback = ("error", f"Tài khoản {tk_clean} đã bị khóa do nhập sai mã PIN quá {atm.max_tries} lần. Vui lòng liên hệ quản trị viên để mở khóa.")
                    st.rerun()
                elif kq.startswith("SAI_PIN"):
                    con = atm.max_tries - atm.accounts[tk_clean]["sai_pin"]
                    st.session_state.login_feedback = ("warn", f"Mã PIN chưa chính xác. Bạn còn {con} lần thử trước khi thẻ bị khóa.")
                    st.rerun()
                else:
                    st.session_state.login_feedback = ("error", "Thông tin đăng nhập không hợp lệ. Vui lòng kiểm tra lại.")
                    st.rerun()

        _html('</div>')

        with st.expander("Chọn nhanh tài khoản mẫu để trải nghiệm (10 tài khoản)"):
            chips = st.columns(2)
            for idx, (so_the, ten, pin, so_du, _hang) in enumerate(DEMO_ACCOUNTS):
                locked_mark = " (Khóa)" if atm.accounts[so_the]["khoa"] else ""
                with chips[idx % 2]:
                    st.button(
                        f"{so_the} · PIN {pin}{locked_mark}",
                        key=f"demo_chip_{so_the}",
                        help=f"{ten} · Số dư khởi tạo: {format_vnd(so_du, ' đ')}",
                        on_click=_cb_select_demo_card,
                        args=(so_the, pin),
                        use_container_width=True,
                    )
            st.caption("Mẹo: Vào mục Quản trị (mã mặc định mô phỏng `999999`) để mở khóa thẻ bị khóa hoặc xem đo hiệu năng thực tế.")



def _smart_greeting() -> str:
    hour = datetime.now().hour
    if 5 <= hour < 12:
        return "Chào buổi sáng"
    if 12 <= hour < 18:
        return "Chào buổi chiều"
    return "Chào buổi tối"


def _render_smart_insight(atm: ATM, tk: str) -> None:
    """Hiển thị thanh gợi ý thông minh: lời chào theo giờ, tỷ lệ hạn mức ngày và nút ẩn/hiện số dư."""
    if "hide_balance" not in st.session_state:
        st.session_state.hide_balance = False

    acc = atm.accounts.get(tk, {})
    used_today = atm.dong_bo_han_muc_ngay(tk) if tk in atm.accounts else 0
    pct = min(100, int(round((used_today / LIM_DAY) * 100))) if LIM_DAY > 0 else 0
    bal = int(acc.get("so_du", 0)) if hasattr(acc, "get") else 0
    avail_day = max(0, LIM_DAY - used_today)
    max_safe = max(0, min(bal - MIN_BAL, avail_day, LIM_TXN))
    suggested = (max_safe // 500_000) * 500_000
    if suggested == 0 and max_safe >= 50_000:
        suggested = (max_safe // 50_000) * 50_000

    c1, c2 = st.columns([4.2, 1.1])
    with c1:
        tip = (
            f"Gợi ý rút tối ưu: <strong>{format_vnd(suggested)}</strong> (bội số hợp lệ)."
            if suggested > 0
            else "Bạn đã đạt hạn mức an toàn hoặc cần giữ số dư tối thiểu."
        )
        _html(f"""
        <div class="zen-smart-banner">
            <div style="flex:1;">
                <span class="zen-smart-badge">SMART INSIGHT</span>
                <span style="margin-left:8px;"><strong>{_smart_greeting()}!</strong> Đã dùng {pct}% hạn mức rút ngày · {tip}</span>
                <div class="zen-limit-track"><div class="zen-limit-fill" style="width:{pct}%;"></div></div>
            </div>
        </div>
        """)
    with c2:
        lbl = "Hiện số dư" if st.session_state.hide_balance else "Ẩn số dư"
        if st.button(lbl, key="zen_toggle_privacy_bal", use_container_width=True):
            st.session_state.hide_balance = not st.session_state.hide_balance
            st.rerun()


def page_home(atm: ATM, tk: str) -> None:
    _render_smart_insight(atm, tk)
    acc = atm.accounts[tk]
    da_rut = atm.dong_bo_han_muc_ngay(tk)
    con_lai = max(0, atm.lim_day - da_rut)
    pct_day = min(100, int((da_rut / atm.lim_day) * 100)) if atm.lim_day else 0

    col_card, col_side = st.columns([1.08, 1], gap="large")
    with col_card:
        _html(render_card_visual(tk, acc["ten"], acc["hang_the"], acc["so_du"], acc["khoa"], hide_balance=st.session_state.get("hide_balance", False)))
    with col_side:
        _html(f"""
<div class="zen-card zen-card-gold" style="min-height:214px;display:flex;flex-direction:column;justify-content:space-between;margin-bottom:0;">
<div>
<div style="font-size:12px;color:#6e56f5;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">Hạn mức rút tiền trong ngày</div>
<div style="display:flex;justify-content:space-between;align-items:baseline;margin-top:10px;">
<span class="mono" style="font-size:22px;font-weight:700;color:#221a3e;">{format_vnd(con_lai)}</span>
<span style="font-size:12px;color:#726992;">còn lại hôm nay</span>
</div>
<div class="zen-bar-wrap"><div class="zen-bar-fill-gold" style="width:{pct_day}%;"></div></div>
<div style="display:flex;justify-content:space-between;font-size:12px;color:#726992;">
<span>Đã rút: <strong class="mono" style="color:#221a3e;">{format_vnd(da_rut)}</strong></span>
<span>Tối đa: <strong class="mono" style="color:#221a3e;">{format_vnd(atm.lim_day)}</strong></span>
</div>
</div>
<div style="font-size:12px;color:#726992;padding-top:12px;border-top:1px solid rgba(255,255,255,0.06);">
Hạn mức mỗi lần: <strong class="mono" style="color:#4a406e;">{format_vnd(atm.lim_txn)}</strong> · Số dư tối thiểu: <strong class="mono" style="color:#4a406e;">{format_vnd(atm.min_bal)}</strong>
</div>
</div>
""")

    _html('<div style="height:18px;"></div>')

    # Thao tác nhanh + hoàn tác
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.button("Rút tiền ngay", type="primary", on_click=_cb_nav, args=("withdraw",), use_container_width=True)
    with c2:
        st.button("Chuyển khoản", on_click=_cb_nav, args=("transfer",), use_container_width=True)
    with c3:
        st.button("Xem lịch sử", on_click=_cb_nav, args=("history",), use_container_width=True)
    with c4:
        if st.button("Hoàn tác gần nhất", use_container_width=True):
            kq = atm.hoan_tac(tk)
            if kq == "OK":
                st.success("Đã hoàn tác giao dịch gần nhất và khôi phục số dư tài khoản.")
                st.rerun()
            elif kq == "TK_NHAN_DA_TIEU":
                st.error("Tài khoản nhận không còn đủ số dư để hoàn tác giao dịch chuyển khoản này.")
            else:
                st.warning("Hiện chưa có giao dịch gần nhất thuộc tài khoản này để hoàn tác.")

    # KPI tổng quan nhanh
    tk_txns = atm.lich_su_cua_tk(tk)
    valid_tk = [g for g in tk_txns if g["trang_thai"] == "HIEU_LUC"]
    tong_in = sum(g["tien"] for g in valid_tk if g["loai"] == "CHUYEN" and g.get("den") == tk)
    tong_out = sum(g["tien"] for g in valid_tk if g["tk"] == tk)
    _html(f"""
<div class="zen-kpi-grid" style="margin-top:16px;">
<div class="zen-kpi"><div class="zen-kpi-label">Số dư khả dụng</div><div class="zen-kpi-val" style="color:#5438e0;">{_fmt_bal(acc["so_du"])}</div><div class="zen-kpi-sub">Tài khoản {_esc(tk)}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Tổng tiền vào (hiệu lực)</div><div class="zen-kpi-val" style="color:#16b38b;">+{format_vnd(tong_in)}</div><div class="zen-kpi-sub">Chuyển khoản nhận được</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Tổng tiền ra (hiệu lực)</div><div class="zen-kpi-val">-{format_vnd(tong_out)}</div><div class="zen-kpi-sub">{len(valid_tk)} giao dịch hợp lệ</div></div>
</div>
""")

    # Sơ đồ luồng dữ liệu tương tác hợp nhất
    render_interactive_data_flow(atm, tk)


def page_withdraw(atm: ATM, tk: str) -> None:
    acc = atm.accounts[tk]
    da_rut = atm.dong_bo_han_muc_ngay(tk)
    con_lai = max(0, atm.lim_day - da_rut)

    _html("""
<div class="zen-card zen-card-gold">
<div class="zen-section-title">Rút tiền mặt</div>
<div class="zen-section-sub">Chọn nhanh mệnh giá hoặc tự nhập số tiền bội số 50,000 đ. Hệ thống tự động định dạng dấu phẩy khi nhập.</div>
""")
    _html(f"""
<div class="zen-kpi-grid">
<div class="zen-kpi"><div class="zen-kpi-label">Số dư hiện tại</div><div class="zen-kpi-val" style="color:#5438e0;">{_fmt_bal(acc["so_du"])}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Hạn mức mỗi lần</div><div class="zen-kpi-val">{format_vnd(atm.lim_txn)}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Hạn mức còn hôm nay</div><div class="zen-kpi-val" style="color:#16b38b;">{format_vnd(con_lai)}</div></div>
</div>
""")

    q_cols = st.columns(4)
    for col, amt in zip(q_cols, [500_000, 1_000_000, 2_000_000, 5_000_000]):
        with col:
            st.button(
                format_vnd(amt),
                key=f"wd_q_{amt}",
                on_click=_cb_set_amount,
                args=("wd_amt_text", amt),
                use_container_width=True,
            )

    raw_amt = st.text_input(
        "Số tiền cần rút (VNĐ)",
        key="wd_amt_text",
        on_change=_cb_format_amount,
        args=("wd_amt_text",),
        placeholder="Ví dụ: 1,500,000",
    )
    parsed, err = parse_vnd_amount(raw_amt)
    if parsed is not None:
        st.caption(f"Số tiền xác nhận: **{format_vnd(parsed)}** · Số dư dự kiến sau khi rút: **{_fmt_bal(acc['so_du'] - parsed)}**")
    elif raw_amt:
        st.caption(f"Lưu ý: {err}")

    wd_note = st.text_input("Ghi chú giao dịch (không bắt buộc)", key="wd_note", placeholder="Ví dụ: Rút tiền mặt chi tiêu")

    if st.button("Xác nhận rút tiền", type="primary", use_container_width=True):
        if err or parsed is None:
            st.error(err or "Số tiền rút không hợp lệ.")
        else:
            kq = atm.rut_tien(tk, parsed, noi_dung=wd_note.strip())
            if kq == "OK":
                gd = atm.history[-1]
                st.session_state.last_receipt = {
                    **gd,
                    "ten_gui": acc["ten"],
                    "ten_nhan": None,
                }
                st.session_state.show_burst = True
                st.rerun()
            else:
                msg_map = {
                    "SAI_MENH_GIA": f"Số tiền rút phải là số nguyên dương chia hết cho {format_vnd(atm.denom)}.",
                    "VUOT_HAN_MUC_LAN": f"Vượt hạn mức rút tối đa mỗi lần ({format_vnd(atm.lim_txn)}).",
                    "VUOT_HAN_MUC_NGAY": f"Vượt hạn mức rút tối đa trong ngày ({format_vnd(atm.lim_day)}).",
                    "KHONG_DU_SO_DU": f"Số dư không đủ để duy trì mức tối thiểu {format_vnd(atm.min_bal)}.",
                }
                st.error(msg_map.get(kq, "Không thể thực hiện giao dịch rút tiền."))
    _html('</div>')

    if st.session_state.last_receipt and st.session_state.last_receipt["loai"] == "RUT":
        render_success_and_receipt(st.session_state.last_receipt, with_burst=st.session_state.show_burst)


def page_transfer(atm: ATM, tk: str) -> None:
    acc = atm.accounts[tk]
    other_tks = [k for k in atm.accounts.keys() if k != tk]

    _html("""
<div class="zen-card zen-card-gold">
<div class="zen-section-title">Chuyển khoản nội bộ</div>
<div class="zen-section-sub">Chuyển tiền tức thời giữa các tài khoản trong hệ thống ZenATM. Số dư nguồn và đích được cập nhật đồng bộ.</div>
""")
    target_options = [f"{k} — {atm.accounts[k]['ten']}" for k in other_tks]
    selected_idx = 0
    if st.session_state.tf_to in other_tks:
        selected_idx = other_tks.index(st.session_state.tf_to)

    chosen = st.selectbox("Tài khoản thụ hưởng", options=target_options, index=selected_idx)
    dst_tk = chosen.split(" — ")[0].strip()
    st.session_state.tf_to = dst_tk
    dst_acc = atm.accounts[dst_tk]

    _html(f"""
<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 16px;border-radius:12px;background:rgba(16,185,129,0.08);border:1px solid rgba(16,185,129,0.26);margin:6px 0 16px 0;font-size:13px;">
<div><span style="color:#726992;">Người nhận:</span> <strong style="color:#221a3e;">{_esc(dst_acc["ten"])}</strong> (<span class="mono" style="color:#16b38b;">{_esc(dst_tk)}</span>)</div>
<div class="zen-pill pill-jade">Tài khoản hợp lệ</div>
</div>
""")

    q_cols = st.columns(4)
    for col, amt in zip(q_cols, [200_000, 500_000, 1_000_000, 3_000_000]):
        with col:
            st.button(
                format_vnd(amt),
                key=f"tf_q_{amt}",
                on_click=_cb_set_amount,
                args=("tf_amt_text", amt),
                use_container_width=True,
            )

    raw_amt = st.text_input(
        "Số tiền chuyển khoản (VNĐ)",
        key="tf_amt_text",
        on_change=_cb_format_amount,
        args=("tf_amt_text",),
        placeholder="Ví dụ: 1,000,000",
    )
    parsed, err = parse_vnd_amount(raw_amt)
    if parsed is not None:
        st.caption(f"Số tiền xác nhận: **{format_vnd(parsed)}** · Số dư còn lại: **{_fmt_bal(acc['so_du'] - parsed)}**")
    elif raw_amt:
        st.caption(f"Lưu ý: {err}")

    tf_note = st.text_input("Nội dung chuyển khoản", key="tf_note", placeholder=f"{acc['ten']} chuyển tiền")

    if st.button("Xác nhận chuyển khoản", type="primary", use_container_width=True):
        if err or parsed is None:
            st.error(err or "Số tiền chuyển khoản không hợp lệ.")
        else:
            kq = atm.chuyen_khoan(tk, dst_tk, parsed, noi_dung=tf_note.strip())
            if kq == "OK":
                gd = atm.history[-1]
                st.session_state.last_receipt = {
                    **gd,
                    "ten_gui": acc["ten"],
                    "ten_nhan": dst_acc["ten"],
                }
                st.session_state.show_burst = True
                st.rerun()
            else:
                msg_map = {
                    "TK_NHAN_KHONG_HOP_LE": "Tài khoản nhận không tồn tại hoặc trùng với tài khoản gửi.",
                    "SO_TIEN_KHONG_HOP_LE": "Số tiền chuyển khoản phải là số nguyên lớn hơn 0 đ.",
                    "KHONG_DU_SO_DU": f"Số dư không đủ để duy trì mức tối thiểu {format_vnd(atm.min_bal)}.",
                }
                st.error(msg_map.get(kq, "Không thể thực hiện giao dịch chuyển khoản."))
    _html('</div>')

    if st.session_state.last_receipt and st.session_state.last_receipt["loai"] == "CHUYEN":
        render_success_and_receipt(st.session_state.last_receipt, with_burst=st.session_state.show_burst)


def page_history(atm: ATM, tk: str) -> None:
    txns = atm.lich_su_cua_tk(tk)
    sum_wd = sum(g["tien"] for g in txns if g["trang_thai"] == "HIEU_LUC" and g["loai"] == "RUT" and g["tk"] == tk)
    sum_sent = sum(g["tien"] for g in txns if g["trang_thai"] == "HIEU_LUC" and g["loai"] == "CHUYEN" and g["tk"] == tk)
    sum_recv = sum(g["tien"] for g in txns if g["trang_thai"] == "HIEU_LUC" and g["loai"] == "CHUYEN" and g.get("den") == tk)
    sum_undo = sum(g["tien"] for g in txns if g["trang_thai"] == "DA_HOAN_TAC")

    segments = [
        ("Rút tiền mặt", sum_wd, "#6e56f5"),
        ("Chuyển đi", sum_sent, "#60A5FA"),
        ("Nhận vào", sum_recv, "#16b38b"),
        ("Đã hoàn tác", sum_undo, "#c47606"),
    ]
    total_flow = sum(v for _, v, _ in segments)

    _html(f"""
<div class="zen-card zen-card-gold">
<div class="zen-section-title">Tổng quan dòng tiền — tài khoản {_esc(tk)}</div>
<div class="zen-section-sub">Phân bổ giá trị giao dịch theo loại nghiệp vụ và trạng thái hiệu lực.</div>
{render_donut_svg(segments, "Tổng lưu lượng", format_vnd(total_flow, " đ"))}
</div>
""")

    c_f, c_s, c_u, c_e = st.columns([1.4, 1.3, 1.2, 1.1])
    with c_f:
        f_choice = st.selectbox("Lọc giao dịch", ["Tất cả", "Rút tiền", "Chuyển đi", "Nhận vào", "Đã hoàn tác"], key="hist_filter")
    with c_s:
        s_choice = st.selectbox("Sắp xếp theo", ["Mới nhất", "Số tiền giảm dần", "Số tiền tăng dần"], key="hist_sort")
    with c_u:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        if st.button("Hoàn tác mới nhất", use_container_width=True):
            kq = atm.hoan_tac(tk)
            if kq == "OK":
                st.success("Đã hoàn tác giao dịch gần nhất.")
                st.rerun()
            elif kq == "TK_NHAN_DA_TIEU":
                st.error("Tài khoản nhận không đủ số dư để hoàn trả.")
            else:
                st.warning("Không có giao dịch gần nhất thuộc tài khoản này để hoàn tác.")
    with c_e:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Mã giao dịch", "Tài khoản nguồn", "Tài khoản nhận", "Loại", "Số tiền (VND)", "Nội dung", "Thời gian", "Trạng thái"])
        for g in txns:
            writer.writerow([
                g["ma"],
                g["tk"],
                g.get("den") or "",
                "Rút tiền" if g["loai"] == "RUT" else "Chuyển khoản",
                g["tien"],
                g["noi_dung"],
                g["tg"].strftime("%d/%m/%Y %H:%M:%S"),
                "Hiệu lực" if g["trang_thai"] == "HIEU_LUC" else "Đã hoàn tác",
            ])
        st.download_button(
            "Xuất CSV",
            data=("\ufeff" + buf.getvalue()).encode("utf-8"),
            file_name=f"LichSu_{tk}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    # Áp dụng lọc & sắp xếp
    filtered = list(txns)
    if f_choice == "Rút tiền":
        filtered = [g for g in filtered if g["loai"] == "RUT"]
    elif f_choice == "Chuyển đi":
        filtered = [g for g in filtered if g["loai"] == "CHUYEN" and g["tk"] == tk]
    elif f_choice == "Nhận vào":
        filtered = [g for g in filtered if g["loai"] == "CHUYEN" and g.get("den") == tk]
    elif f_choice == "Đã hoàn tác":
        filtered = [g for g in filtered if g["trang_thai"] == "DA_HOAN_TAC"]

    if s_choice == "Mới nhất":
        filtered = list(reversed(filtered))
    elif s_choice == "Số tiền giảm dần":
        filtered = sap_xep(filtered, "tien", reverse=True)
    else:
        filtered = sap_xep(filtered, "tien", reverse=False)

    # Sao kê mini 5 giao dịch gần nhất
    mini = atm.sao_ke_mini(tk)
    mini_rows = "".join(render_txn_row(g, viewer_tk=tk) for g in mini)
    _html(f"""
<div class="zen-card">
<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap;">
<div>
<div class="zen-section-title" style="margin-bottom:2px;">Sao kê gần nhất</div>
<div class="zen-section-sub" style="margin-bottom:0;">Tối đa 5 giao dịch mới nhất của tài khoản {_esc(tk)}.</div>
</div>
<span class="zen-pill pill-hero">{len(mini)}/5 giao dịch</span>
</div>
{mini_rows if mini_rows else '<div style="text-align:center;color:#726992;padding:16px;">Chưa có giao dịch phát sinh.</div>'}
</div>
""")

    list_rows = "".join(render_txn_row(g, viewer_tk=tk) for g in filtered)
    _html(f"""
<div class="zen-card">
<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap;">
<div>
<div class="zen-section-title" style="margin-bottom:2px;">Toàn bộ lịch sử giao dịch</div>
<div class="zen-section-sub" style="margin-bottom:0;">Hiển thị {len(filtered)} giao dịch theo bộ lọc hiện tại.</div>
</div>
<span class="zen-pill pill-slate">{_esc(f_choice)}</span>
</div>
{list_rows if list_rows else '<div style="text-align:center;color:#726992;padding:16px;">Không có giao dịch phù hợp bộ lọc.</div>'}
</div>
""")


def page_security(atm: ATM, tk: str) -> None:
    acc = atm.accounts[tk]
    da_rut = atm.dong_bo_han_muc_ngay(tk)
    elapsed_sec = 0
    if st.session_state.session_start:
        elapsed_sec = int((datetime.now() - st.session_state.session_start).total_seconds())
    session_max = 15 * 60
    remain_sec = max(0, session_max - elapsed_sec)
    session_pct = max(4, min(100, int((remain_sec / session_max) * 100)))
    mm, ss = divmod(remain_sec, 60)

    # Tính điểm Shield Score thực tế từ trạng thái tài khoản
    score = 100
    if acc["khoa"]:
        score -= 40
    score -= acc["sai_pin"] * 12
    if da_rut > atm.lim_day * 0.8:
        score -= 8
    score = max(10, min(100, score))

    col_g, col_p = st.columns([0.95, 1.35], gap="large")
    with col_g:
        _html(f"""
<div class="zen-card zen-card-gold" style="text-align:center;">
<div class="zen-section-title">Chỉ số bảo vệ tài khoản</div>
<div class="zen-section-sub" style="margin-bottom:14px;">Đánh giá theo trạng thái khóa thẻ, lịch sử thử mã PIN và hạn mức ngày.</div>
{render_shield_gauge_svg(score)}
</div>
""")
    with col_p:
        _html(f"""
<div class="zen-card" style="min-height:292px;display:flex;flex-direction:column;justify-content:space-between;">
<div>
<div class="zen-section-title">Phiên giao dịch bảo mật</div>
<div class="zen-section-sub">Phiên đăng nhập cho tài khoản <strong class="mono" style="color:#5438e0;">{_esc(tk)}</strong> đang được giám sát liên tục.</div>
<div style="display:flex;justify-content:space-between;align-items:center;font-size:13px;margin-top:8px;">
<span style="color:#4a406e;">Thời lượng phiên còn lại</span>
<span class="mono" style="color:#16b38b;font-weight:700;">{mm:02d}:{ss:02d} / 15:00</span>
</div>
<div class="zen-bar-wrap"><div class="zen-bar-fill-jade" style="width:{session_pct}%;"></div></div>
<div style="font-size:12px;color:#726992;margin-top:6px;">
Số lần nhập sai mã PIN hiện tại: <strong class="mono" style="color:#221a3e;">{acc["sai_pin"]}/{atm.max_tries}</strong> ·
Trạng thái thẻ: <strong style="color:{'#dc3c4b' if acc['khoa'] else '#16b38b'};">{'Đang khóa' if acc['khoa'] else 'An toàn'}</strong>
</div>
</div>
<div style="padding-top:14px;border-top:1px solid rgba(255,255,255,0.06);display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
<span style="font-size:12.5px;color:#726992;">Khuyến nghị: Luôn đăng xuất sau khi hoàn tất giao dịch trên thiết bị dùng chung.</span>
<span class="zen-pill pill-jade">Bảo mật cấp cao</span>
</div>
</div>
""")

    layers = [
        ("lock", "Khóa thẻ tự động", "Đang bật", "pill-jade", f"Gắn bộ đếm sai mã PIN trực tiếp vào hồ sơ tài khoản, tự động khóa sau {atm.max_tries} lần nhập sai liên tiếp."),
        ("cpu", "Băm PIN PBKDF2-SHA256", "100,000 vòng", "pill-hero", "Mỗi tài khoản sở hữu một muối ngẫu nhiên 16 byte riêng biệt, tuyệt đối không lưu mã PIN dạng văn bản thuần."),
        ("shield_key", "Đối chiếu hằng thời gian", "Chống timing", "pill-jade", "Sử dụng hàm so sánh an toàn để hạn chế nguy cơ dò tìm theo độ trễ thời gian phản hồi."),
        ("file_check", "Nhật ký giao dịch bất biến", "Chỉ ghi thêm", "pill-hero", "Mọi giao dịch được cấp mã định danh duy nhất và lưu dấu vết đầy đủ khi thực hiện hoàn tác."),
    ]
    cards_html = []
    for ico, title, pill_txt, pill_cls, desc in layers:
        cards_html.append(
            f'<div class="zen-sec-card">'
            f'<div class="zen-sec-top">'
            f'<div style="display:flex;align-items:center;gap:11px;min-width:0;">'
            f'<div class="zen-sec-ico-box">{SVG_ICONS[ico].format(c="#5438e0")}</div>'
            f'<div style="font-size:14px;font-weight:700;color:#221a3e;">{_esc(title)}</div>'
            f'</div>'
            f'<span class="zen-pill {pill_cls}">{_esc(pill_txt)}</span>'
            f'</div>'
            f'<div style="font-size:12.8px;color:#726992;">{_esc(desc)}</div>'
            f'</div>'
        )
    _html(f'<div class="zen-sec-grid">{"".join(cards_html)}</div>')

    # Nhật ký sự kiện bảo mật gần nhất
    ev_rows = "".join(
        f'<div class="zen-txn-row">'
        f'<div><div class="zen-txn-title">{_esc(ev["chi_tiet"])}</div>'
        f'<div class="zen-txn-meta">{ev["tg"].strftime("%d/%m/%Y %H:%M:%S")}</div></div>'
        f'<span class="zen-pill {"pill-rose" if ev["loai"] in ("KHOA","CANH_BAO") else ("pill-hero" if ev["loai"] in ("SAI_PIN","HOAN_TAC") else "pill-jade")}">{_esc(ev["loai"].replace("_"," "))}</span>'
        f'</div>'
        for ev in list(atm.security_events)[:6]
    )
    _html(f"""
<div class="zen-card" style="margin-top:18px;">
<div class="zen-section-title" style="font-size:15.5px;">Nhật ký an ninh gần đây</div>
<div class="zen-section-sub">Theo dõi các hoạt động xác thực, cảnh báo mã PIN và điều chỉnh hạn mức.</div>
{ev_rows if ev_rows else '<div style="text-align:center;color:#726992;padding:14px;">Chưa có sự kiện an ninh nào.</div>'}
</div>
""")


def page_admin(atm: ATM) -> None:
    admin_secret = _get_admin_pin()
    if not st.session_state.admin_unlocked:
        _html("""
<div class="zen-card zen-card-gold" style="max-width:520px;margin:18px auto;">
<div class="zen-section-title">Bảng điều khiển quản trị viên</div>
<div class="zen-section-sub">Nhập mã PIN quản trị (đọc từ biến bảo mật <code>ADMIN_PIN</code> hoặc mặc định mô phỏng <code>999999</code>).</div>
""")
        pin_in = st.text_input("Mã PIN quản trị", type="password", placeholder="••••••", key="admin_pin_input")
        if st.button("Mở khóa quản trị", type="primary", use_container_width=True):
            if str(pin_in).strip() == admin_secret:
                st.session_state.admin_unlocked = True
                st.rerun()
            else:
                st.error("Mã PIN quản trị không đúng.")
        _html('</div>')
        return

    locked_tks = [k for k, a in atm.accounts.items() if a["khoa"]]
    valid_txns = [g for g in atm.history if g["trang_thai"] == "HIEU_LUC"]
    total_vol = sum(g["tien"] for g in valid_txns)

    c_head, c_lock = st.columns([4, 1.3])
    with c_head:
        _html('<div class="zen-section-title">Bảng điều khiển quản trị hệ thống</div><div class="zen-section-sub" style="margin-bottom:8px;">Mở khóa tài khoản, tra cứu giao dịch nâng cao và đo hiệu năng thuật toán thực tế.</div>')
    with c_lock:
        if st.button("Khóa lại quản trị", use_container_width=True):
            st.session_state.admin_unlocked = False
            st.rerun()

    _html(f"""
<div class="zen-kpi-grid-4">
<div class="zen-kpi"><div class="zen-kpi-label">Tổng tài khoản</div><div class="zen-kpi-val">{len(atm.accounts)}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Thẻ đang khóa</div><div class="zen-kpi-val" style="color:{'#dc3c4b' if locked_tks else '#16b38b'};">{len(locked_tks)}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Giao dịch hiệu lực</div><div class="zen-kpi-val" style="color:#5438e0;">{len(valid_txns)}</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Tổng lưu lượng</div><div class="zen-kpi-val">{format_vnd(total_vol, ' đ')}</div></div>
</div>
""")

    t1, t2, t3 = st.tabs(["Quản lý tài khoản & ngày", "Tìm kiếm & Top-k", "Đo hiệu năng thực tế"])

    with t1:
        c_u1, c_u2 = st.columns([2, 1.2])
        with c_u1:
            unlock_pick = st.selectbox(
                "Chọn tài khoản cần mở khóa",
                options=list(atm.accounts.keys()),
                format_func=lambda k: f"{k} — {atm.accounts[k]['ten']} ({'Đang khóa' if atm.accounts[k]['khoa'] else 'Hoạt động'})",
            )
        with c_u2:
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            if st.button("Mở khóa tài khoản", type="primary", use_container_width=True):
                atm.mo_khoa(unlock_pick)
                st.success(f"Đã mở khóa và đặt lại bộ đếm sai mã PIN cho tài khoản {unlock_pick}.")
                st.rerun()

        if st.button("Mô phỏng chuyển sang ngày mới (+1 ngày)", use_container_width=False):
            new_d = atm.tien_ngay_tiep_theo(1)
            st.info(f"Ngày mô phỏng hiện tại: {new_d.strftime('%d/%m/%Y')}. Hạn mức rút tiền trong ngày sẽ tự động làm mới khi giao dịch.")
            st.rerun()

        rows = []
        for k, a in atm.accounts.items():
            st_pill = '<span class="zen-pill pill-rose">Đang khóa</span>' if a["khoa"] else '<span class="zen-pill pill-jade">Hoạt động</span>'
            rows.append(
                f'<tr><td class="mono" style="color:#5438e0;font-weight:700;">{_esc(k)}</td>'
                f'<td>{_esc(a["ten"])}</td>'
                f'<td class="mono">{format_vnd(a["so_du"])}</td>'
                f'<td class="mono">{format_vnd(a["da_rut"])}</td>'
                f'<td class="mono">{a["sai_pin"]}/{atm.max_tries}</td>'
                f'<td>{st_pill}</td></tr>'
            )
        _html(f"""
<div class="zen-table-wrap" style="margin-top:14px;"><table class="zen-table">
<thead><tr><th>Tài khoản</th><th>Chủ tài khoản</th><th>Số dư</th><th>Đã rút ngày</th><th>Sai PIN</th><th>Trạng thái</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
""")

    with t2:
        c_s1, c_s2 = st.columns([2, 1])
        with c_s1:
            search_raw = st.text_input("Tìm giao dịch theo số tiền (VNĐ)", value="1,000,000", key="adm_search_amt")
        with c_s2:
            k_val = st.number_input("Số lượng Top-k (Min-Heap)", min_value=1, max_value=20, value=5, step=1)

        s_amt, s_err = parse_vnd_amount(search_raw)
        if not s_err and s_amt is not None:
            idx_lin, step_lin = tim_tuan_tu_co_buoc(atm.history, s_amt)
            sorted_hist = sap_xep(atm.history, "tien", reverse=False)
            idx_bin, step_bin = tim_nhi_phan_co_buoc(sorted_hist, s_amt)
            _html(f"""
<div class="zen-kpi-grid" style="grid-template-columns:repeat(2,minmax(0,1fr));">
<div class="zen-kpi"><div class="zen-kpi-label">Tìm tuần tự (O(n))</div><div class="zen-kpi-val">{'Tìm thấy' if idx_lin is not None else 'Không thấy'}</div><div class="zen-kpi-sub">Số bước duyệt: {step_lin} bước</div></div>
<div class="zen-kpi"><div class="zen-kpi-label">Tìm nhị phân (O(log n))</div><div class="zen-kpi-val" style="color:#16b38b;">{'Tìm thấy' if idx_bin is not None else 'Không thấy'}</div><div class="zen-kpi-sub">Số bước chia đôi: {step_bin} bước (trên bản sao đã sắp)</div></div>
</div>
""")
        tk_rows = top_k(atm.history, int(k_val), chi_hieu_luc=True)
        html_tk = "".join(render_txn_row(g) for g in tk_rows)
        _html(f"""
<div class="zen-card">
<div class="zen-section-title" style="font-size:15.5px;">Top {int(k_val)} giao dịch còn hiệu lực lớn nhất</div>
{html_tk if html_tk else '<div style="text-align:center;color:#726992;padding:14px;">Chưa có giao dịch hiệu lực.</div>'}
</div>
""")

    with t3:
        st.caption("Đo trực tiếp bằng `timeit.default_timer()` với hạt giống ngẫu nhiên cố định `seed=42`, mỗi kích thước lặp 10 lần lấy giá trị trung bình.")
        if st.button("Chạy đo hiệu năng thực tế (100 / 1,000 / 10,000)", type="primary"):
            with st.spinner("Đang thực nghiệm trên dữ liệu mô phỏng..."):
                st.session_state.benchmark_data = chay_benchmark(sizes=(100, 1_000, 10_000), repeats=10, seed=42, k=5)

        bdata = st.session_state.benchmark_data
        if bdata:
            ns = [int(r["n"]) for r in bdata]
            rows_b = "".join(
                f'<tr><td class="mono" style="color:#5438e0;font-weight:700;">{int(r["n"]):,}</td>'
                f'<td class="mono">{r["linear_ms"]:.4f} ms</td>'
                f'<td class="mono" style="color:#16b38b;">{r["binary_ms"]:.4f} ms</td>'
                f'<td class="mono">{r["sort_ms"]:.4f} ms</td>'
                f'<td class="mono">{r["list_pop_ms"]:.4f} ms</td>'
                f'<td class="mono" style="color:#16b38b;">{r["deque_pop_ms"]:.4f} ms</td>'
                f'<td class="mono">{r["sorted_topk_ms"]:.4f} ms</td>'
                f'<td class="mono" style="color:#16b38b;">{r["heap_topk_ms"]:.4f} ms</td>'
                f'<td class="mono">{r["list_lookup_ms"]:.4f} ms</td>'
                f'<td class="mono" style="color:#16b38b;">{r["dict_lookup_ms"]:.4f} ms</td></tr>'
                for r in bdata
            )
            _html(f"""
<div class="zen-table-wrap" style="margin-bottom:16px;"><table class="zen-table">
<thead><tr><th>Kích thước (n)</th><th>Tuần tự</th><th>Nhị phân</th><th>Chi phí sắp</th><th>list.pop(0)</th><th>deque.popleft</th><th>sorted()[:5]</th><th>heap Top-5</th><th>Duyệt list</th><th>Tra dict</th></tr></thead>
<tbody>{rows_b}</tbody></table></div>
""")
            c_ch1, c_ch2 = st.columns(2)
            with c_ch1:
                _html(render_benchmark_chart_svg(
                    "Tìm tuần tự vs Tìm nhị phân",
                    ns,
                    ("Tuần tự", [r["linear_ms"] for r in bdata], "#5438e0"),
                    ("Nhị phân", [r["binary_ms"] for r in bdata], "#16b38b"),
                ))
                _html(render_benchmark_chart_svg(
                    "sorted()[:5] vs heapq.nlargest(5)",
                    ns,
                    ("sorted()[:5]", [r["sorted_topk_ms"] for r in bdata], "#5438e0"),
                    ("Min-Heap", [r["heap_topk_ms"] for r in bdata], "#16b38b"),
                ))
            with c_ch2:
                _html(render_benchmark_chart_svg(
                    "list.pop(0) vs deque.popleft()",
                    ns,
                    ("list.pop(0)", [r["list_pop_ms"] for r in bdata], "#dc3c4b"),
                    ("deque.popleft()", [r["deque_pop_ms"] for r in bdata], "#16b38b"),
                ))
                _html(render_benchmark_chart_svg(
                    "Duyệt list tài khoản vs Tra cứu dict",
                    ns,
                    ("Duyệt list", [r["list_lookup_ms"] for r in bdata], "#5438e0"),
                    ("Tra cứu dict", [r["dict_lookup_ms"] for r in bdata], "#16b38b"),
                ))


# ---------------------------------------------------------------------------
# Điểm vào ứng dụng
# ---------------------------------------------------------------------------
def main() -> None:
    init_state()
    inject_luxury_css(st.session_state.active_tab)
    atm: ATM = st.session_state.atm

    if not st.session_state.current_tk:
        page_login(atm)
        return

    tk: str = st.session_state.current_tk
    render_topbar(atm, tk)

    tab = st.session_state.active_tab
    if tab == "home":
        page_home(atm, tk)
    elif tab == "withdraw":
        page_withdraw(atm, tk)
    elif tab == "transfer":
        page_transfer(atm, tk)
    elif tab == "history":
        page_history(atm, tk)
    elif tab == "security":
        page_security(atm, tk)
    elif tab == "admin":
        page_admin(atm)
    else:
        page_home(atm, tk)

    render_bottom_dock()


if __name__ == "__main__":
    main()
