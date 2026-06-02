"""
AI QUANTUM — Binance Auto-Trading Dashboard
Streamlit 기반 전문가용 실시간 대시보드 (Slim Entrypoint)
"""
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import os
import logging
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

from core.exchange import BinanceClient
from core.scanner import Scanner
from core.trader import AutoTrader
from core.engine import QuantumEngine, EngineState
from core.config import CFG
import core.stats as stats_store

# Import Tab views and helpers
from ui.settings_tab import sync_p, render_settings
from ui.dashboard_tab import render_dashboard
from ui.scanner_tab import render_scanner
from ui.history_tab import render_history
from ui.entry_tab import render_entry_guide

load_dotenv(override=True)

# ── 앱 버전 (git tag와 동기화) ─────────────────────────
@st.cache_data(ttl=5)
def get_app_version():
    try:
        import subprocess
        tag = subprocess.check_output(["git", "describe", "--tags", "--abbrev=0"]).strip().decode("utf-8")
        return f"Binance {tag}"
    except Exception:
        return "Binance v1.0.7"

APP_VERSION = get_app_version()

# ── 페이지 설정 ───────────────────────────────────────
st.set_page_config(
    page_title="AI QUANTUM · Binance Trader",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="auto",
)

# ── 보안 로그인 기능 ───────────────────────────────────
def check_password():
    """앱 접근 비밀번호 인증."""
    return True # 임시 비활성화 (Streamlit Cloud Viewer 제한 적용으로 바이패스)


if not check_password():
    st.stop()

# ── Wall Street Professional Terminal CSS ─────────────────────────────
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Inter:wght@400;500;700&display=swap');
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');

    html {
        font-size: 105% !important;
    }

    :root {
        --terminal-bg: #030408;
        --terminal-surface: rgba(13, 17, 33, 0.45);
        --terminal-border: rgba(255, 255, 255, 0.08);
        --terminal-text: #e2e8f0;
        --terminal-dim: #718096;
        --terminal-accent: #00e0ff; /* 영롱한 아쿠아 블루 */
        --terminal-accent-glow: rgba(0, 224, 255, 0.15);
        --terminal-green: #10b981;
        --terminal-red: #ef4444;
        --glass-border: rgba(255, 255, 255, 0.06);
    }

    html, body, [data-testid="stAppViewContainer"] {
        background-color: var(--terminal-bg) !important;
        background-image: 
            radial-gradient(circle at 50% 50%, rgba(35, 60, 105, 0.8) 0%, rgba(10, 15, 30, 0.95) 55%, rgba(3, 4, 8, 1) 100%),
            linear-gradient(to right, rgba(255, 255, 255, 0.05) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(255, 255, 255, 0.05) 1px, transparent 1px);
        background-size: 100% 100%, 38px 38px, 38px 38px;
        background-attachment: fixed;
        color: var(--terminal-text) !important;
        font-family: 'Pretendard', 'Inter', sans-serif !important;
    }

    [data-testid="stHeader"] { background: transparent !important; }

    [data-testid="stSidebar"] {
        background-color: rgba(6, 8, 18, 0.85) !important;
        backdrop-filter: blur(20px) !important;
        -webkit-backdrop-filter: blur(20px) !important;
        border-right: 1px solid var(--glass-border) !important;
    }

    /* 메트릭 카드: 글래스모피즘 스타일 적용 */
    [data-testid="metric-container"] {
        background: var(--terminal-surface) !important;
        backdrop-filter: blur(12px) !important;
        -webkit-backdrop-filter: blur(12px) !important;
        border: 1px solid var(--glass-border) !important;
        border-radius: 8px !important;
        padding: 12px 18px !important;
        box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.3) !important;
        transition: all 0.3s ease;
    }
    [data-testid="metric-container"]:hover {
        border-color: rgba(0, 224, 255, 0.25) !important;
        box-shadow: 0 8px 32px 0 rgba(0, 224, 255, 0.08) !important;
        transform: translateY(-1px);
    }
    [data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 1.5rem !important;
        font-weight: 700 !important;
        color: #ffffff !important;
    }
    [data-testid="stMetricLabel"] {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.85rem !important;
        letter-spacing: 0.08em !important;
        color: #94a3b8 !important;
        text-transform: uppercase !important;
    }

    /* 버튼: 영롱한 네온 느낌 */
    .stButton > button {
        background: rgba(0, 224, 255, 0.03) !important;
        color: var(--terminal-accent) !important;
        border: 1px solid rgba(0, 224, 255, 0.3) !important;
        border-radius: 6px !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-weight: 600 !important;
        font-size: 0.9rem !important;
        transition: all 0.25s ease !important;
        box-shadow: 0 2px 8px rgba(0, 224, 255, 0.05) !important;
        height: 38px !important;
        margin-top: 0px !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    .stButton > button:hover {
        background: var(--terminal-accent) !important;
        color: #030408 !important;
        border-color: var(--terminal-accent) !important;
        box-shadow: 0 0 15px rgba(0, 224, 255, 0.3) !important;
    }

    /* 특수 버튼 (새로고침 등) */
    .refresh-btn button {
        border-color: #a78bfa !important;
        color: #a78bfa !important;
        background: rgba(167, 139, 250, 0.03) !important;
    }
    .refresh-btn button:hover {
        background: #a78bfa !important;
        color: #030408 !important;
        box-shadow: 0 0 15px rgba(167, 139, 250, 0.3) !important;
    }

    /* 탭 */
    .stTabs [data-baseweb="tab-list"] {
        background: rgba(10, 14, 28, 0.4) !important;
        border: 1px solid var(--glass-border) !important;
        border-radius: 8px !important;
        padding: 4px !important;
    }
    .stTabs [data-baseweb="tab"] {
        color: #94a3b8 !important;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.9rem !important;
        padding: 8px 16px;
        border-radius: 6px !important;
        transition: all 0.2s;
    }
    .stTabs [aria-selected="true"] {
        background: rgba(0, 224, 255, 0.15) !important;
        color: var(--terminal-accent) !important;
        border: 1px solid rgba(0, 224, 255, 0.35) !important;
        font-weight: 700 !important;
    }

    /* 멀티셀렉트 태그 (버튼) */
    span[data-baseweb="tag"] {
        background-color: #333333 !important;
        color: #e2e8f0 !important;
    }

    /* 인풋 필드 */
    .stTextInput input, .stSelectbox select, .stNumberInput input {
        background: rgba(5, 7, 15, 0.8) !important;
        border: 1px solid var(--glass-border) !important;
        color: var(--terminal-text) !important;
        font-family: 'JetBrains Mono', monospace !important;
        border-radius: 6px !important;
        font-size: 0.9rem !important;
    }
    .stTextInput input:focus, .stSelectbox select:focus, .stNumberInput input:focus {
        border-color: var(--terminal-accent) !important;
        box-shadow: 0 0 8px rgba(0, 224, 255, 0.2) !important;
    }

    /* 멀티셀렉트 태그(칩) 색상 (빨강 -> 다크그레이) */
    span[data-baseweb="tag"] {
        background-color: #374151 !important;
        color: #f8fafc !important;
    }

    /* 토글/체크박스 라벨 글자 색상 흰색 강제 적용 */
    div[data-testid="stCheckbox"] label,
    div[data-testid="stCheckbox"] span,
    div[data-testid="stCheckbox"] p {
        color: #ffffff !important;
    }

    /* 툴팁 (물음표) 아이콘 가시성 개선 (흰색) */
    div[data-testid="stTooltipIcon"] svg,
    div[data-testid="stTooltipIcon"] button,
    div[data-testid="stTooltipIcon"] {
        color: #ffffff !important;
        fill: #ffffff !important;
        opacity: 1 !important;
    }

    /* 사이드바 포함 툴팁 문구 폰트 크기 통일 (12px) */
    [role="tooltip"],
    div[data-baseweb="popover"] [data-baseweb="tooltip"],
    div[data-baseweb="tooltip"],
    .cooldown-hover-tip {
        font-size: 12px !important;
    }

    /* 데이터프레임 */
    [data-testid="stDataFrame"] {
        border: 1px solid var(--glass-border) !important;
        border-radius: 8px !important;
        background: rgba(10, 14, 28, 0.3) !important;
    }

    /* 로고: 우상향 심볼(↗) 및 영롱한 오로라 그라데이션 */
    .quantum-logo {
        font-family: 'Pretendard', 'Inter', sans-serif;
        font-size: calc(1.1rem * 1.55);
        font-weight: 800;
        color: var(--terminal-text);
        border-bottom: 1px solid var(--glass-border);
        padding-bottom: 12px;
        margin-bottom: 20px;
        position: relative;
    }

    @keyframes aurora-flow {
        0% { background-position: 0% 50%; }
        50% { background-position: 100% 50%; }
        100% { background-position: 0% 50%; }
    }
    .rainbow-text {
        font-family: 'Pretendard', 'Inter', sans-serif !important;
        background: linear-gradient(135deg, #00f0ff, #8b5cf6, #ec4899, #00f0ff);
        background-size: 300% 300%;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        background-clip: text !important;
        color: transparent !important;
        font-weight: 900 !important;
        animation: aurora-flow 6s ease infinite;
        text-shadow: 0 0 20px rgba(0, 224, 255, 0.1);
    }

    /* 공통 버튼 스타일의 헤더 배지 */
    .header-btn-like {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        width: 100% !important;
        height: 38px !important;
        background: rgba(13, 17, 33, 0.4) !important;
        border: 1px solid var(--glass-border) !important;
        color: #94a3b8 !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.9rem !important;
        font-weight: 600 !important;
        text-align: center !important;
        box-sizing: border-box !important;
        border-radius: 6px !important;
        white-space: nowrap !important;
    }

    @keyframes live-blink-sideways {
        0%   { opacity: 1;   box-shadow: inset 0 0 15px rgba(16,185,129,0.4), 0 0 15px rgba(16,185,129,0.6); border-color: rgba(16,185,129,0.8); }
        50%  { opacity: 0.6; box-shadow: inset 0 0 5px rgba(16,185,129,0.1),  0 0 5px rgba(16,185,129,0.2);  border-color: rgba(16,185,129,0.3); }
        100% { opacity: 1;   box-shadow: inset 0 0 15px rgba(16,185,129,0.4), 0 0 15px rgba(16,185,129,0.6); border-color: rgba(16,185,129,0.8); }
    }
    @keyframes live-blink-bull {
        0%   { opacity: 1;   box-shadow: inset 0 0 15px rgba(239,68,68,0.4),  0 0 15px rgba(239,68,68,0.7);  border-color: rgba(239,68,68,0.9); }
        50%  { opacity: 0.5; box-shadow: inset 0 0 5px rgba(239,68,68,0.1),   0 0 5px rgba(239,68,68,0.2);   border-color: rgba(239,68,68,0.3); }
        100% { opacity: 1;   box-shadow: inset 0 0 15px rgba(239,68,68,0.4),  0 0 15px rgba(239,68,68,0.7);  border-color: rgba(239,68,68,0.9); }
    }
    @keyframes live-blink-bear {
        0%   { opacity: 1;   box-shadow: inset 0 0 15px rgba(59,130,246,0.4), 0 0 15px rgba(59,130,246,0.7); border-color: rgba(59,130,246,0.9); }
        50%  { opacity: 0.5; box-shadow: inset 0 0 5px rgba(59,130,246,0.1),  0 0 5px rgba(59,130,246,0.2);  border-color: rgba(59,130,246,0.3); }
        100% { opacity: 1;   box-shadow: inset 0 0 15px rgba(59,130,246,0.4), 0 0 15px rgba(59,130,246,0.7); border-color: rgba(59,130,246,0.9); }
    }

    .header-badge-live {
        border-color: rgba(16,185,129,0.8) !important;
        color: #10b981 !important;
        font-weight: 800 !important;
        background: rgba(16,185,129,0.15) !important;
        animation: live-blink-sideways 1.2s infinite ease-in-out !important;
        position: relative !important;
    }
    .header-badge-live .dot {
        width: 8px; height: 8px;
        background: #10b981 !important;
        border-radius: 50% !important;
        margin-right: 8px !important;
        display: inline-block !important;
        box-shadow: 0 0 6px #10b981;
    }
    .header-badge-live-bull {
        border-color: rgba(239,68,68,0.9) !important;
        color: #ef4444 !important;
        font-weight: 800 !important;
        background: rgba(239,68,68,0.12) !important;
        animation: live-blink-bull 1.0s infinite ease-in-out !important;
        position: relative !important;
    }
    .header-badge-live-bull .dot {
        width: 8px; height: 8px;
        background: #ef4444 !important;
        border-radius: 50% !important;
        margin-right: 8px !important;
        display: inline-block !important;
        box-shadow: 0 0 8px #ef4444;
    }
    .header-badge-live-bear {
        border-color: rgba(59,130,246,0.9) !important;
        color: #3b82f6 !important;
        font-weight: 800 !important;
        background: rgba(59,130,246,0.12) !important;
        animation: live-blink-bear 1.0s infinite ease-in-out !important;
        position: relative !important;
    }
    .header-badge-live-bear .dot {
        width: 8px; height: 8px;
        background: #3b82f6 !important;
        border-radius: 50% !important;
        margin-right: 8px !important;
        display: inline-block !important;
        box-shadow: 0 0 8px #3b82f6;
    }
    .live-badge-wrap {
        position: relative;
        display: inline-block;
        width: 100%;
    }
    .live-badge-wrap .live-tooltip {
        visibility: hidden;
        opacity: 0;
        background: rgba(10,15,28,0.97);
        border: 1px solid rgba(100,116,139,0.5);
        border-radius: 8px;
        color: #e2e8f0;
        font-family: 'JetBrains Mono', monospace;
        font-size: 13px;
        line-height: 1.6;
        padding: 10px 14px;
        position: absolute;
        top: calc(100% + 8px);
        right: 0;
        min-width: 260px;
        z-index: 9999;
        box-shadow: 0 8px 32px rgba(0,0,0,0.6);
        transition: opacity 0.2s ease, visibility 0.2s ease;
        pointer-events: none;
        white-space: pre-line;
    }
    .live-badge-wrap:hover .live-tooltip {
        visibility: visible;
        opacity: 1;
    }
    .header-badge-stopped {
        border-color: rgba(239,68,68,0.4) !important;
        color: var(--terminal-red) !important;
        background: rgba(239,68,68,0.08) !important;
    }
    .header-badge-stopped .dot {
        width: 8px; height: 8px;
        background: var(--terminal-red) !important;
        border-radius: 50% !important;
        margin-right: 8px !important;
        display: inline-block !important;
        box-shadow: 0 0 6px var(--terminal-red);
    }

    /* 시스템 로그 박스 */
    .log-box {
        background: rgba(5, 7, 15, 0.85);
        border: 1px solid var(--glass-border);
        border-radius: 8px;
        padding: 12px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.9rem;
        color: #cbd5e1;
        height: 250px;
        overflow-y: auto;
        line-height: 1.5;
        white-space: pre-wrap;
    }
    @keyframes log-yellow-blink {
        0% { opacity: 1; }
        50% { opacity: 0.6; }
        100% { opacity: 1; }
    }
    .log-latest {
        color: #f59e0b !important;
        font-weight: bold;
        background: rgba(245, 158, 11, 0.06) !important;
        border-left: 3px solid #f59e0b;
        padding: 2px 8px;
        animation: log-yellow-blink 1.5s infinite ease-in-out;
    }

    /* 구분선 */
    hr { border-color: var(--glass-border) !important; margin: 15px 0 !important; }

    /* Wall Street Metric Bar */
    .metric-bar-container {
        display: flex;
        justify-content: space-between;
        background: rgba(13, 17, 33, 0.35);
        border: 1px solid var(--glass-border);
        border-radius: 8px;
        padding: 12px 0;
        margin-bottom: 20px;
        backdrop-filter: blur(10px);
        -webkit-backdrop-filter: blur(10px);
    }
    .terminal-metric-item {
        flex: 1;
        border-right: 1px solid var(--glass-border);
        padding: 0 20px;
        transition: all 0.3s ease;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
    }
    .terminal-metric-item:last-child { border-right: none; }
    .terminal-metric-item:hover {
        background: rgba(255, 255, 255, 0.02);
    }
    .terminal-metric-label {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.85rem;
        color: #94a3b8;
        text-transform: uppercase;
        margin-bottom: 4px;
        display: flex;
        align-items: center;
        justify-content: center;
    }

    /* 커스텀 금융 터미널 툴팁 */
    .terminal-tooltip {
        position: relative;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        cursor: help;
        color: var(--terminal-accent);
        font-weight: bold;
        margin-left: 6px;
        font-size: 0.8rem;
        background: rgba(0, 224, 255, 0.1);
        border: 1px solid rgba(0, 224, 255, 0.3);
        width: 16px;
        height: 16px;
        border-radius: 4px;
    }
    .terminal-tooltip .tooltip-text {
        visibility: hidden;
        width: 330px;
        background-color: #0b0f19 !important;
        color: #ffffff !important;
        text-align: left !important;
        line-height: 1.5 !important;
        border: 1px solid rgba(0, 224, 255, 0.4) !important;
        border-radius: 6px !important;
        padding: 12px 16px !important;
        position: absolute;
        z-index: 9999 !important;
        bottom: 125%;
        left: 50%;
        transform: translateX(-50%);
        opacity: 0;
        transition: opacity 0.2s;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.8rem !important;
        font-weight: normal !important;
        text-transform: none !important;
        box-shadow: 0px 8px 24px rgba(0, 0, 0, 0.5) !important;
    }
    .terminal-tooltip:hover .tooltip-text {
        visibility: visible;
        opacity: 1;
    }
    .terminal-metric-value {
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.3rem;
        font-weight: 700;
        color: #ffffff;
        line-height: 1.1;
        text-align: center;
    }
    .terminal-metric-sub {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.85rem;
        margin-top: 4px;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 4px;
    }

    /* 청산 버튼 특화 (최소 14px 준수, 글래스모피즘 스타일 조화) */
    .small-btn-marker + div.stButton button,
    .small-btn-marker + div[data-testid="stButton"] button,
    div.small-btn-marker ~ div.stButton button {
        font-size: 14px !important;
        height: 28px !important;
        min-height: 28px !important;
        line-height: 1 !important;
        padding: 0 10px !important;
        border-color: var(--terminal-red) !important;
        color: var(--terminal-red) !important;
        border-radius: 6px !important;
        background: rgba(239, 68, 68, 0.05) !important;
        margin-top: -12px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        transition: all 0.2s ease !important;
    }
    .small-btn-marker + div.stButton button:hover,
    .small-btn-marker + div[data-testid="stButton"] button:hover {
        background: var(--terminal-red) !important;
        color: white !important;
        box-shadow: 0 0 10px rgba(239, 68, 68, 0.4) !important;
    }

    /* 깜빡임 애니메이션 (터미널 스타일) */
    @keyframes terminal-blink {
        0% { opacity: 1; }
        50% { opacity: 0.5; }
        100% { opacity: 1; }
    }
    .badge-pink-blink, .badge-green-blink, .badge-red-blink {
        border-radius: 4px !important;
        animation: terminal-blink 1.2s infinite ease-in-out;
    }
    /* Streamlit Metric Delta Color Override (Profit: Red, Loss: Blue) */
    [data-testid="stMetricDelta"] > div {
        color: #ef4444 !important;
    }
    [data-testid="stMetricDelta"] > div:has(svg[data-testid="stMetricDeltaIconDown"]) {
        color: #3b82f6 !important;
    }
    [data-testid="stMetricDelta"] > div[style*="color: rgb(9, 171,  green)"],
    [data-testid="stMetricDelta"] > div[style*="color: #09ab3b"] {
        color: #ef4444 !important;
    }
    [data-testid="stMetricDelta"] > div[style*="color: rgb(255, 43, 43)"],
    [data-testid="stMetricDelta"] > div[style*="color: #ff2b2b"] {
        color: #3b82f6 !important;
    }

    /* 탭바와 헤더 배지 수평 정렬 */
    @media (min-width: 1024px) {
        .floating-header-wrapper + div[data-testid="stHorizontalBlock"] {
            margin-bottom: -46px !important;
            position: relative !important;
            z-index: 9999 !important;
            top: 4px !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            max-width: 55% !important;
        }
    }

    .stTabs [data-baseweb="tab-list"] {
        overflow: visible !important;
    }
    .stTabs button[data-baseweb="tab"] {
        position: relative;
        overflow: visible !important;
    }
    .stTabs button[data-baseweb="tab"]::after {
        position: absolute;
        bottom: 125%;
        left: 50%;
        transform: translateX(-50%);
        background-color: #0b0f19 !important;
        color: #ffffff !important;
        border: 1px solid rgba(0, 224, 255, 0.4) !important;
        border-radius: 6px !important;
        padding: 6px 12px !important;
        font-family: 'Pretendard', sans-serif !important;
        font-size: 0.8rem !important;
        font-weight: normal !important;
        white-space: nowrap;
        z-index: 999999 !important;
        box-shadow: 0px 8px 24px rgba(0, 0, 0, 0.5) !important;
        opacity: 0;
        visibility: hidden;
        transition: opacity 0.2s, visibility 0.2s;
        pointer-events: none;
    }
    .stTabs button[data-baseweb="tab"]:hover::after {
        opacity: 1;
        visibility: visible;
    }

    /* 탭별 개별 툴팁 텍스트 바인딩 */
    .stTabs button[data-baseweb="tab"]:nth-child(1)::after {
        content: "실시간 잔고, 미실현 손익 및 활성 포지션 모니터링";
    }
    .stTabs button[data-baseweb="tab"]:nth-child(2)::after {
        content: "전략 부합 종목 실시간 발굴 및 탐지 상태 모니터링";
    }
    .stTabs button[data-baseweb="tab"]:nth-child(3)::after {
        content: "거래소 체결 이력 조회 및 로컬 CSV 기반 성적 분석";
    }
    .stTabs button[data-baseweb="tab"]:nth-child(4)::after {
        content: "롱/숏 포지션 진입 상세 조건 및 전략 로직 가이드";
    }
    .stTabs button[data-baseweb="tab"]:nth-child(5)::after {
        content: "레버리지, 증거금, 손익절 및 기술 지표 파라미터 설정";
    }
    
    [data-testid="stHorizontalBlock"] div[data-testid="stButton"] {
        margin-top: 0px !important;
        display: flex;
        align-items: center;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 사이드바 너비를 브라우저 localStorage에 저장/복원
components.html(
    """
    <script>
    (function () {
        const KEY = "aq_sidebar_width_px";
        const MIN_W = 240;
        const MAX_W = 760;

        function clamp(v) {
            return Math.max(MIN_W, Math.min(MAX_W, v));
        }

        function applySavedWidth(sidebar) {
            const raw = window.localStorage.getItem(KEY);
            if (!raw) return;
            const parsed = parseInt(raw, 10);
            if (!Number.isFinite(parsed)) return;
            const w = clamp(parsed);
            sidebar.style.width = w + "px";
            sidebar.style.minWidth = w + "px";
            sidebar.style.maxWidth = w + "px";
        }

        function start() {
            const doc = window.parent.document || document;
            const sidebar = doc.querySelector("[data-testid='stSidebar']");
            if (!sidebar) return;

            applySavedWidth(sidebar);

            if (sidebar.__aqSidebarObserverAttached) return;
            sidebar.__aqSidebarObserverAttached = true;

            const obs = new ResizeObserver(function (entries) {
                for (const e of entries) {
                    const w = Math.round(e.contentRect.width || 0);
                    if (!w) continue;
                    if (w < MIN_W || w > MAX_W) continue;
                    window.localStorage.setItem(KEY, String(w));
                }
            });
            obs.observe(sidebar);
        }

        setTimeout(start, 80);
        setTimeout(start, 600);
    })();
    </script>
    """,
    height=0,
)

def init_session():
    engine = QuantumEngine.get_instance()
    is_trading = getattr(CFG, "AUTO_TRADING", True)

    defaults = {
        "engine": engine,
        "api_connected": engine.is_ready,
        "auto_trading": is_trading,
        "rsi_auto_switch": CFG.USE_RSI_FILTER,
        "active_preset": "기본 (Stable)",
        "closing_symbols": {},
        "sb_use_auto_compound": getattr(CFG, "USE_AUTO_COMPOUND", False),
        "main_use_auto_compound": getattr(CFG, "USE_AUTO_COMPOUND", False),
        "sb_auto_compound_pct": float(getattr(CFG, "AUTO_COMPOUND_PCT", 18.0)),
        "main_auto_compound_pct": float(getattr(CFG, "AUTO_COMPOUND_PCT", 18.0)),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
    if not hasattr(engine, "closing_symbols"):
        engine.closing_symbols = {}
    st.session_state.closing_symbols = engine.closing_symbols

    for state_key, env_keys in [("api_key_input", ["BINANCE_API_KEY"]), 
                                ("secret_input", ["BINANCE_SECRET_KEY"]), 
                                ("pass_input", ["BINANCE_PASSPHRASE"]),
                                ("settings_telegram_token", ["TELEGRAM_BOT_TOKEN"]),
                                ("settings_telegram_chat_id", ["TELEGRAM_CHAT_ID"])]:
        env_val = ""
        for k in env_keys:
            env_val = os.getenv(k, "")
            if env_val:
                break
        if env_val and (state_key not in st.session_state or not st.session_state[state_key]):
            st.session_state[state_key] = env_val

def connect_api(api_key, secret_key, passphrase=""):
    if not api_key or not secret_key:
        msg = "❌ API 키를 모두 입력해주세요."
        st.session_state.api_error_msg = msg
        return False, msg
    
    engine = QuantumEngine.get_instance()
    success, msg = engine.initialize(api_key, secret_key, passphrase)
    
    st.session_state.api_connected = success
    if success:
        st.session_state.api_error_msg = ""
        try:
            engine.sync_trades_to_csv()
        except Exception:
            pass
            
        try:
            import os
            env_path = ".env"
            env_vars = {}
            if os.path.exists(env_path):
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            env_vars[k.strip()] = v.strip()
            
            env_vars["BINANCE_API_KEY"] = api_key
            env_vars["BINANCE_SECRET_KEY"] = secret_key
            if passphrase:
                env_vars["BINANCE_PASSPHRASE"] = passphrase
                
            with open(env_path, "w", encoding="utf-8") as f:
                for k, v in env_vars.items():
                    if "MEXC_" in k:
                        continue
                    f.write(f"{k}={v}\n")
        except Exception:
            pass

        return True, msg
    else:
        st.session_state.api_error_msg = msg
        return False, msg

init_session()

if not st.session_state.api_connected:
    ak = os.getenv("BINANCE_API_KEY", "")
    sk = os.getenv("BINANCE_SECRET_KEY", "")
    pw = os.getenv("BINANCE_PASSPHRASE", "")
    if ak and sk:
        success, msg = connect_api(ak, sk, pw)
        if not success:
            st.session_state.api_error_msg = msg

dash = None
if st.session_state.api_connected:
    try:
        engine: QuantumEngine = st.session_state.engine
        dash = engine.get_dashboard_data()
    except Exception:
        pass

# ══════════════════════════════════════════════════════
# 사이드바 — API 설정
# ══════════════════════════════════════════════════════
with st.sidebar:
    st.markdown(
        '<div class="quantum-logo" style="letter-spacing:-0.5px;" '
        'title="[TTM Squeeze + 200 EMA 전략]&#10;'
        '1. 200 EMA 필터: 장기 추세 방향성 확인 (Long: 가격 > 200 EMA, Short: 가격 < 200 EMA)&#10;'
        '2. TTM Squeeze 돌파: 볼린저 밴드와 켈트너 채널의 변동성 돌파 감지 (Squeeze OFF 시 진입)&#10;'
        '3. 모멘텀 및 캔들 색상 필터: 선행 추세 확증 (Momentum 히스토그램 및 캔들 색상 일치)&#10;'
        '4. RSI 필터: 과열권 진입 제한 및 추격 매매 노이즈 필터링">'
        f'<span class="rainbow-text" style="font-size: 97.28%;">Squeeze Regime Trader</span><br><span style="font-size:calc(0.75rem * 1.33 * 1.22);">{APP_VERSION}</span><br><span style="font-size:15px; color:#888; font-family:\'JetBrains Mono\', monospace;">SINCE 2026.05.27 22:06</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown("---")

    api_key = st.text_input(
        "🔑 API Key", value=os.getenv("BINANCE_API_KEY", ""), type="password", key="api_key_input"
    )
    secret_key = st.text_input(
        "🔑 Secret Key", value=os.getenv("BINANCE_SECRET_KEY", ""), type="password", key="secret_input"
    )
    passphrase = st.text_input(
        "🔑 Passphrase", value=os.getenv("BINANCE_PASSPHRASE", ""), type="password", key="pass_input"
    )

    if st.button("🔗  Binance 연결", use_container_width=True):
        with st.spinner("연결 중..."):
            ak = api_key if api_key else os.getenv("BINANCE_API_KEY", "")
            sk = secret_key if secret_key else os.getenv("BINANCE_SECRET_KEY", "")
            pw = passphrase if passphrase else os.getenv("BINANCE_PASSPHRASE", "")
            success, msg = connect_api(ak, sk, pw)
            if success:
                st.success(msg)
                try:
                    from dotenv import set_key
                    env_path = ".env"
                    if not os.path.exists(env_path):
                        open(env_path, "w").close()
                    if api_key: set_key(env_path, "BINANCE_API_KEY", api_key)
                    if secret_key: set_key(env_path, "BINANCE_SECRET_KEY", secret_key)
                    if passphrase: set_key(env_path, "BINANCE_PASSPHRASE", passphrase)
                except Exception as e:
                    st.warning(f"키 저장 실패: {e}")
            else:
                st.error(msg)

    st.markdown("---")

    auto = st.toggle(
        "🤖 자동매매 가동 (ON/OFF)",
        value=st.session_state.auto_trading,
        help="ON: 실시간 마켓 스캐너 및 자동 매매 엔진을 기동하여 TTM Squeeze + 200 EMA 전략 조건 충족 시 포지션을 자동으로 진입/청산합니다. / OFF: 실시간 스캔을 즉시 중단하고 신규 자동 진입을 차단합니다. (기존 보유 포지션은 유지됩니다)"
    )

    engine: QuantumEngine = st.session_state.engine
    
    if auto != st.session_state.auto_trading:
        st.session_state.auto_trading = auto
        CFG.AUTO_TRADING = auto
        CFG.save_settings()
        if auto:
            st.toast("🤖 자동매매가 가동(ON) 되었습니다.")
        else:
            st.toast("⏹️ 자동매매가 중지(OFF) 되었습니다.")
        if engine.is_ready:
            if auto:
                engine.enable_trading()
                engine.start_scanner()
            else:
                engine.disable_trading()
                engine.stop_scanner()

    if engine.is_ready:
        if st.session_state.auto_trading:
            if engine.trader and not engine.trader.enabled:
                engine.enable_trading()
            if engine.scanner and not engine.scanner.is_running:
                engine.start_scanner()
        else:
            if engine.trader and engine.trader.enabled:
                engine.disable_trading()
            if engine.scanner and engine.scanner.is_running:
                engine.stop_scanner()

    st.session_state.rsi_auto_switch = CFG.USE_RSI_FILTER

    # ── [다중기간 연동 변수값 자동설정] Deep Learning 최적 파라미터 프리셋 ──
    MULTI_PERIOD_PRESETS = {
        "30일 (30d)": {
            "LEVERAGE": 20, "MARGIN_USDT": 18.3, "MAX_POSITIONS": 5,
            "STOP_LOSS_PCT": 0.0396, "TAKE_PROFIT_PCT": 0.0341,
            "TRAILING_ACTIVATE_PCT": 0.0375, "TRAILING_CALLBACK_PCT": 0.0051,
            "MAX_DRAWDOWN_PCT": 0.215, "ALLOW_LONG": True, "ALLOW_SHORT": True,
            "TIMEFRAME": "4h", "SCAN_INTERVAL_SEC": 60, "MIN_VOLUME_USDT": 2_000_000.0,
            "EMA_PERIOD": 102, "BB_PERIOD": 37, "BB_STD": 2.07,
            "RSI_PERIOD": 8, "RSI_OVERSOLD": 25.2, "RSI_OVERBOUGHT": 69.0,
        },
        "15일 (15d)": {
            "LEVERAGE": 20, "MARGIN_USDT": 19.5, "MAX_POSITIONS": 3,
            "STOP_LOSS_PCT": 0.0391, "TAKE_PROFIT_PCT": 0.0458,
            "TRAILING_ACTIVATE_PCT": 0.0427, "TRAILING_CALLBACK_PCT": 0.0019,
            "MAX_DRAWDOWN_PCT": 0.218, "ALLOW_LONG": True, "ALLOW_SHORT": True,
            "TIMEFRAME": "4h", "SCAN_INTERVAL_SEC": 30, "MIN_VOLUME_USDT": 5_000_000.0,
            "EMA_PERIOD": 220, "BB_PERIOD": 26, "BB_STD": 1.74,
            "RSI_PERIOD": 18, "RSI_OVERSOLD": 27.8, "RSI_OVERBOUGHT": 70.5,
        },
        "7일 (7d)": {
            "LEVERAGE": 20, "MARGIN_USDT": 19.8, "MAX_POSITIONS": 5,
            "STOP_LOSS_PCT": 0.0365, "TAKE_PROFIT_PCT": 0.0641,
            "TRAILING_ACTIVATE_PCT": 0.0244, "TRAILING_CALLBACK_PCT": 0.0068,
            "MAX_DRAWDOWN_PCT": 0.277, "ALLOW_LONG": True, "ALLOW_SHORT": False,
            "TIMEFRAME": "4h", "SCAN_INTERVAL_SEC": 20, "MIN_VOLUME_USDT": 5_000_000.0,
            "EMA_PERIOD": 241, "BB_PERIOD": 27, "BB_STD": 1.40,
            "RSI_PERIOD": 16, "RSI_OVERSOLD": 41.6, "RSI_OVERBOUGHT": 74.4,
        },
        "48시간 (48h)": {
            "LEVERAGE": 20, "MARGIN_USDT": 18.8, "MAX_POSITIONS": 6,
            "STOP_LOSS_PCT": 0.0359, "TAKE_PROFIT_PCT": 0.0585,
            "TRAILING_ACTIVATE_PCT": 0.0554, "TRAILING_CALLBACK_PCT": 0.0054,
            "MAX_DRAWDOWN_PCT": 0.205, "ALLOW_LONG": True, "ALLOW_SHORT": False,
            "TIMEFRAME": "15m", "SCAN_INTERVAL_SEC": 10, "MIN_VOLUME_USDT": 5_000_000.0,
            "EMA_PERIOD": 139, "BB_PERIOD": 31, "BB_STD": 1.57,
            "RSI_PERIOD": 13, "RSI_OVERSOLD": 37.4, "RSI_OVERBOUGHT": 67.9,
        },
        "24시간 (24h)": {
            "LEVERAGE": 20, "MARGIN_USDT": 15.1, "MAX_POSITIONS": 5,
            "STOP_LOSS_PCT": 0.0341, "TAKE_PROFIT_PCT": 0.0624,
            "TRAILING_ACTIVATE_PCT": 0.0143, "TRAILING_CALLBACK_PCT": 0.0017,
            "MAX_DRAWDOWN_PCT": 0.119, "ALLOW_LONG": True, "ALLOW_SHORT": False,
            "TIMEFRAME": "15m", "SCAN_INTERVAL_SEC": 10, "MIN_VOLUME_USDT": 2_000_000.0,
            "EMA_PERIOD": 144, "BB_PERIOD": 17, "BB_STD": 2.49,
            "RSI_PERIOD": 20, "RSI_OVERSOLD": 33.7, "RSI_OVERBOUGHT": 58.0,
        },
        "12시간 (12h)": {
            "LEVERAGE": 20, "MARGIN_USDT": 19.2, "MAX_POSITIONS": 4,
            "STOP_LOSS_PCT": 0.0371, "TAKE_PROFIT_PCT": 0.0509,
            "TRAILING_ACTIVATE_PCT": 0.0454, "TRAILING_CALLBACK_PCT": 0.0014,
            "MAX_DRAWDOWN_PCT": 0.199, "ALLOW_LONG": True, "ALLOW_SHORT": False,
            "TIMEFRAME": "1h", "SCAN_INTERVAL_SEC": 60, "MIN_VOLUME_USDT": 10_000_000.0,
            "EMA_PERIOD": 122, "BB_PERIOD": 34, "BB_STD": 2.09,
            "RSI_PERIOD": 9, "RSI_OVERSOLD": 30.0, "RSI_OVERBOUGHT": 72.0,
        },
    }

    PKL_PATH = "scratch/multi_period_results.pkl"
    if os.path.exists(PKL_PATH):
        try:
            import pickle
            with open(PKL_PATH, "rb") as f:
                saved_results = pickle.load(f)
                REQUIRED_19_KEYS = [
                    "LEVERAGE", "MARGIN_USDT", "MAX_POSITIONS",
                    "STOP_LOSS_PCT", "TAKE_PROFIT_PCT",
                    "TRAILING_ACTIVATE_PCT", "TRAILING_CALLBACK_PCT",
                    "MAX_DRAWDOWN_PCT", "ALLOW_LONG", "ALLOW_SHORT",
                    "TIMEFRAME", "SCAN_INTERVAL_SEC", "MIN_VOLUME_USDT",
                    "EMA_PERIOD", "BB_PERIOD", "BB_STD",
                    "RSI_PERIOD", "RSI_OVERSOLD", "RSI_OVERBOUGHT",
                ]
                TYPE_MAP = {
                    "LEVERAGE": int, "MARGIN_USDT": float, "MAX_POSITIONS": int,
                    "STOP_LOSS_PCT": float, "TAKE_PROFIT_PCT": float,
                    "TRAILING_ACTIVATE_PCT": float, "TRAILING_CALLBACK_PCT": float,
                    "MAX_DRAWDOWN_PCT": float, "ALLOW_LONG": bool, "ALLOW_SHORT": bool,
                    "TIMEFRAME": str, "SCAN_INTERVAL_SEC": int, "MIN_VOLUME_USDT": float,
                    "EMA_PERIOD": int, "BB_PERIOD": int, "BB_STD": float,
                    "RSI_PERIOD": int, "RSI_OVERSOLD": float, "RSI_OVERBOUGHT": float,
                }
                for p_name, data in saved_results.items():
                    if p_name in MULTI_PERIOD_PRESETS and "params" in data:
                        p_val = data["params"]
                        if all(k in p_val for k in REQUIRED_19_KEYS):
                            casted_preset = {}
                            for k, t in TYPE_MAP.items():
                                casted_preset[k] = t(p_val[k])
                            MULTI_PERIOD_PRESETS[p_name] = casted_preset
        except Exception:
            pass

    def apply_multi_period_preset():
        selected = st.session_state.get("multi_period_select", "-- 기간을 선택하세요 --")
        if selected == "-- 기간을 선택하세요 --":
            return
        preset = MULTI_PERIOD_PRESETS.get(selected)
        if not preset:
            return

        CFG.LEVERAGE = preset["LEVERAGE"]
        CFG.MARGIN_USDT = preset["MARGIN_USDT"]
        CFG.MAX_POSITIONS = preset["MAX_POSITIONS"]
        CFG.STOP_LOSS_PCT = preset["STOP_LOSS_PCT"]
        CFG.TAKE_PROFIT_PCT = preset["TAKE_PROFIT_PCT"]
        CFG.TRAILING_ACTIVATE_PCT = preset["TRAILING_ACTIVATE_PCT"]
        CFG.TRAILING_CALLBACK_PCT = preset["TRAILING_CALLBACK_PCT"]
        CFG.MAX_DRAWDOWN_PCT = preset["MAX_DRAWDOWN_PCT"]
        CFG.ALLOW_LONG = preset["ALLOW_LONG"]
        CFG.ALLOW_SHORT = preset["ALLOW_SHORT"]
        CFG.TIMEFRAME = preset["TIMEFRAME"]
        CFG.SCAN_INTERVAL_SEC = preset["SCAN_INTERVAL_SEC"]
        CFG.MIN_VOLUME_USDT = preset["MIN_VOLUME_USDT"]
        CFG.EMA_PERIOD = preset["EMA_PERIOD"]
        CFG.BB_PERIOD = preset["BB_PERIOD"]
        CFG.BB_STD = preset["BB_STD"]
        CFG.RSI_PERIOD = preset["RSI_PERIOD"]
        CFG.RSI_OVERSOLD = preset["RSI_OVERSOLD"]
        CFG.RSI_OVERBOUGHT = preset["RSI_OVERBOUGHT"]

        st.session_state.sb_leverage = preset["LEVERAGE"]
        st.session_state.sb_margin = preset["MARGIN_USDT"]
        st.session_state.sb_use_auto_compound = False
        st.session_state.sb_max_pos = preset["MAX_POSITIONS"]
        st.session_state.sb_sl = round(preset["STOP_LOSS_PCT"] * 100, 2)
        st.session_state.sb_tp = round(preset["TAKE_PROFIT_PCT"] * 100, 2)
        st.session_state.sb_timeframe = preset["TIMEFRAME"]
        st.session_state.sb_bb_period = preset["BB_PERIOD"]
        st.session_state.sb_bb_std = preset["BB_STD"]
        st.session_state.sb_rsi_period = preset["RSI_PERIOD"]
        st.session_state.sb_rsi_overbought = float(preset["RSI_OVERBOUGHT"])
        st.session_state.sb_rsi_oversold = float(preset["RSI_OVERSOLD"])
        st.session_state.sb_ssl_period = CFG.SSL_PERIOD
        
        st.session_state.main_leverage = preset["LEVERAGE"]
        st.session_state.main_margin = preset["MARGIN_USDT"]
        st.session_state.main_use_auto_compound = False
        st.session_state.main_max_pos = preset["MAX_POSITIONS"]
        st.session_state.sb_use_dynamic_sltp = getattr(CFG, "USE_DYNAMIC_SLTP", True)
        st.session_state.sb_atr_tp_mult = getattr(CFG, "ATR_TP_MULT", 2.0)
        st.session_state.sb_atr_sl_mult = getattr(CFG, "ATR_SL_MULT", 1.5)
        st.session_state.main_use_dynamic_sltp = getattr(CFG, "USE_DYNAMIC_SLTP", True)
        st.session_state.main_atr_tp_mult = getattr(CFG, "ATR_TP_MULT", 2.0)
        st.session_state.main_atr_sl_mult = getattr(CFG, "ATR_SL_MULT", 1.5)
        st.session_state.main_sl = round(preset["STOP_LOSS_PCT"] * 100, 2)
        st.session_state.main_tp = round(preset["TAKE_PROFIT_PCT"] * 100, 2)
        st.session_state.main_timeframe = preset["TIMEFRAME"]
        st.session_state.main_bb_period = preset["BB_PERIOD"]
        st.session_state.main_bb_std = preset["BB_STD"]
        st.session_state.main_ttm_mom_period = preset["TTM_MOM_PERIOD"]
        
        st.session_state.active_preset = selected

        _engine = st.session_state.get("engine")
        if _engine:
            for attr in ["LEVERAGE", "MARGIN_USDT", "MAX_POSITIONS", "STOP_LOSS_PCT",
                         "TAKE_PROFIT_PCT", "TRAILING_ACTIVATE_PCT", "TRAILING_CALLBACK_PCT",
                         "MAX_DRAWDOWN_PCT", "ALLOW_LONG", "ALLOW_SHORT", "TIMEFRAME",
                         "SCAN_INTERVAL_SEC", "MIN_VOLUME_USDT", "EMA_PERIOD", "BB_PERIOD",
                         "BB_STD", "RSI_PERIOD", "RSI_OVERSOLD", "RSI_OVERBOUGHT"]:
                setattr(_engine.cfg, attr, preset[attr])
            if _engine.trader:
                for attr in ["LEVERAGE", "MARGIN_USDT", "MAX_POSITIONS", "STOP_LOSS_PCT", "TAKE_PROFIT_PCT"]:
                    setattr(_engine.trader.cfg, attr, preset[attr])
            if _engine.scanner:
                for attr in ["TIMEFRAME", "SCAN_INTERVAL_SEC", "MIN_VOLUME_USDT", "EMA_PERIOD", "BB_PERIOD", "BB_STD"]:
                    setattr(_engine.scanner.cfg, attr, preset[attr])
                if _engine.scanner.strategy:
                    for attr in ["EMA_PERIOD", "BB_PERIOD", "BB_STD", "RSI_PERIOD", "RSI_OVERSOLD", "RSI_OVERBOUGHT"]:
                        setattr(_engine.scanner.strategy.cfg, attr, preset[attr])

        CFG.save_settings()
        st.toast(f"⚙️ {selected} 프리셋의 19개 파라미터가 실시간 적용 및 저장되었습니다.")

    st.selectbox(
        "🧠 최적 파라미터 프리셋 적용",
        ["-- 기간을 선택하세요 --"] + list(MULTI_PERIOD_PRESETS.keys()),
        key="multi_period_select",
        on_change=apply_multi_period_preset,
        help="미리 저장해둔 '추천 설정 세트'를 한 번에 불러옵니다. 하나 고르면 값들이 자동으로 바뀌고 바로 저장돼요."
    )

    st.markdown("---")
    st.markdown(
        """
        <style>
        @keyframes cooldownBlink {
            0% { opacity: 1; }
            50% { opacity: 0.35; }
            100% { opacity: 1; }
        }
        .cooldown-ready-blink {
            animation: cooldownBlink 1.1s infinite;
            font-weight: 700;
        }
        .cooldown-hover-wrap {
            position: relative;
            display: inline-block;
            cursor: help;
        }
        .cooldown-hover-tip {
            visibility: hidden;
            opacity: 0;
            width: 270px;
            background: #111827;
            color: #e5e7eb;
            border: 1px solid #374151;
            border-radius: 8px;
            padding: 8px 10px;
            position: absolute;
            z-index: 99999;
            top: 26px;
            left: 0;
            font-size: 13.32px !important;
            line-height: 1.45;
            transition: opacity 0.18s ease;
            box-shadow: 0 8px 20px rgba(0,0,0,0.35);
        }
        .cooldown-hover-wrap:hover .cooldown-hover-tip {
            visibility: visible;
            opacity: 1;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    if engine.trader:
        global_cd = engine.trader.get_global_cooldown_left()
        if global_cd > 0:
            st.markdown(f"<span style='color:#ef4444;font-size:0.85rem;'>🔒 글로벌 쿨다운: {global_cd:.1f}초 대기</span>", unsafe_allow_html=True)
        else:
            st.markdown(
                "<span class='cooldown-hover-wrap'>"
                "<span class='cooldown-ready-blink' style='color:#10b981;font-size:1.04rem;font-weight:700;'>🔓 글로벌 쿨다운: 진입 가능</span>"
                "<span class='cooldown-hover-tip'>"
                "이 기능은 '너무 빠른 연속 진입'을 막는 안전장치입니다.<br>"
                "이 쿨다운은 사용자가 직접 켜고 끄는 설정이 아니라, 봇이 자동으로 관리합니다.<br>"
                "지금은 쿨다운이 끝나서 새 진입이 가능한 상태예요.<br><br>"
                "왜 필요하나?<br>"
                "• 과매매(연속 진입) 방지<br>"
                "• 손절 직후 즉시 재진입 방지<br>"
                "• API 지연/체결 꼬임 시 중복 주문 방지"
                "</span></span>",
                unsafe_allow_html=True
            )
            
        cds = engine.trader.cooldowns
        active_cds = {sym: left for sym, left in [(s, engine.trader.get_symbol_cooldown_left(s)) for s in cds] if left > 0}
        if active_cds:
            for s, left in active_cds.items():
                st.markdown(f"<span style='color:#f59e0b;font-size:0.8rem;'>• {s}: {left:.1f}초 대기</span>", unsafe_allow_html=True)

    st.markdown("---")
    st.checkbox("⚡ RSI 필터 강제 스위칭", value=CFG.USE_RSI_FILTER, key="sb_use_rsi_filter", on_change=sync_p, args=("sb_use_rsi_filter", "sb_use_rsi_filter", "USE_RSI_FILTER"),
                help="체크 시 롱/숏 진입 전 RSI 과열 여부를 최종 판별합니다.")
    st.checkbox("⚡ 복리 모드 사용 (총잔고 %)", value=getattr(CFG, "USE_AUTO_COMPOUND", False), key="sb_use_auto_compound", on_change=sync_p, args=("sb_use_auto_compound", "main_use_auto_compound", "USE_AUTO_COMPOUND"),
                help="ON: 1회 진입금액 대신 총잔고의 설정 비율(%)을 증거금으로 사용합니다.")
    st.number_input("📊 총잔고 사용 비율 (%)", 1.0, 100.0, float(getattr(CFG, "AUTO_COMPOUND_PCT", 18.0)), step=1.0, key="sb_auto_compound_pct",
                    on_change=sync_p, args=("sb_auto_compound_pct", "main_auto_compound_pct", "AUTO_COMPOUND_PCT"),
                    disabled=not bool(st.session_state.get("sb_use_auto_compound", getattr(CFG, "USE_AUTO_COMPOUND", False))))
    
    st.markdown("---")
    st.checkbox(
        "✨ ATR 다이내믹 청산",
        value=getattr(CFG, "USE_DYNAMIC_SLTP", True),
        key="sb_use_dynamic_sltp",
        on_change=sync_p,
        args=("sb_use_dynamic_sltp", "main_use_dynamic_sltp", "USE_DYNAMIC_SLTP"),
        help="시장 변동성(ATR)에 맞춰 익절/손절 폭을 자동으로 조절하는 기능입니다. 변동성이 작을 땐 너무 큰 손절을 줄이고, 변동성이 클 땐 너무 빨리 청산되는 문제를 줄여서 상황에 맞게 대응하려고 씁니다."
    )
    col_atr1, col_atr2 = st.columns(2)
    with col_atr1:
        st.number_input("🎯 익절 ATR", 0.5, 10.0, float(getattr(CFG, "ATR_TP_MULT", 2.0)), step=0.1, key="sb_atr_tp_mult", on_change=sync_p, args=("sb_atr_tp_mult", "main_atr_tp_mult", "ATR_TP_MULT"))
    with col_atr2:
        st.number_input("🛡️ 손절 ATR", 0.5, 10.0, float(getattr(CFG, "ATR_SL_MULT", 1.5)), step=0.1, key="sb_atr_sl_mult", on_change=sync_p, args=("sb_atr_sl_mult", "main_atr_sl_mult", "ATR_SL_MULT"))
    
    st.markdown("---")
    st.checkbox(
        "✨ 트레일링 스톱 청산",
        value=getattr(CFG, "USE_TRAILING_STOP", False) or False,
        key="sb_use_trailing_stop",
        on_change=sync_p,
        args=("sb_use_trailing_stop", "main_use_trailing_stop", "USE_TRAILING_STOP"),
        help="수익이 난 뒤 가격이 꺾이면 자동으로 청산해 이익을 지키는 기능입니다. 수익 구간에서 끝까지 버티다 다시 마이너스로 돌아가는 상황을 줄이려고 사용합니다."
    )
    col_ts1, col_ts2 = st.columns(2)
    with col_ts1:
        st.number_input("🚀 트레일링 발동 (%)", 0.1, 10.0, round(float(getattr(CFG, "TRAILING_ACTIVATE_PCT", 0.015) or 0.015)*100, 2), step=0.01, format="%.2f", key="sb_trailing_activate_pct", on_change=sync_p, args=("sb_trailing_activate_pct", "main_trailing_activate_pct", "TRAILING_ACTIVATE_PCT", True))
    with col_ts2:
        st.number_input("📉 수익 반납 청산 (%)", 0.1, 5.0, round(float(getattr(CFG, "TRAILING_CALLBACK_PCT", 0.003) or 0.003)*100, 2), step=0.01, format="%.2f", key="sb_trailing_callback_pct", on_change=sync_p, args=("sb_trailing_callback_pct", "main_trailing_callback_pct", "TRAILING_CALLBACK_PCT", True))
    st.markdown("---")
    st.number_input("🎯 고정 익절 (%)", 0.1, 20.0, float(CFG.TAKE_PROFIT_PCT * 100), step=0.1, key="sb_tp",
                    on_change=sync_p, args=("sb_tp", "main_tp", "TAKE_PROFIT_PCT", True))
    st.number_input("🛡️ 고정 손절 (%)", 0.1, 10.0, float(CFG.STOP_LOSS_PCT * 100), step=0.1, key="sb_sl",
                    on_change=sync_p, args=("sb_sl", "main_sl", "STOP_LOSS_PCT", True))

# ══════════════════════════════════════════════════════
# 메인 헤더 (한 줄 배치)
# ══════════════════════════════════════════════════════
st.markdown('<div class="floating-header-wrapper"></div>', unsafe_allow_html=True)
col_empty, col_time, col_status = st.columns([6.7, 1.8, 1.5])

with col_time:
    now_kst = datetime.utcnow() + timedelta(hours=9)
    st.markdown(
        f'<div class="header-btn-like">'
        f'{now_kst.strftime("%Y-%m-%d %H:%M:%S")} KST</div>',
        unsafe_allow_html=True,
    )

with col_status:
    _engine = st.session_state.get("engine")
    is_live = False
    if _engine and _engine.is_ready:
        if st.session_state.get("auto_trading", False):
            is_live = True

    if is_live:
        # ── 시장 국면 집계 (스캐너 결과 다수결) ─────────────────────
        _scan_results = []
        try:
            if _engine and _engine.scanner:
                _scan_results = _engine.get_scan_results() or []
        except Exception:
            _scan_results = []

        _adx_thresh  = float(getattr(CFG, 'REGIME_ADX_THRESHOLD', 25.0))
        _adx_period  = int(getattr(CFG, 'ADX_PERIOD', 14))
        _ema_period  = int(getattr(CFG, 'EMA_PERIOD', 139))

        _regime_counts = {"상승 추세장": 0, "하락 추세장": 0, "횡보/조정장": 0}
        _regime_scores = {"상승 추세장": 0.0, "하락 추세장": 0.0, "횡보/조정장": 0.0}
        _anchor_weights = {
            "BTC": 10.0, "ETH": 5.0,
            "BNB": 3.0, "SOL": 3.0, "XRP": 2.5,
            "DOGE": 2.0, "ADA": 2.0, "AVAX": 2.0, "LINK": 2.0,
        }

        def _market_regime_weight(_row):
            _symbol = str(_row.get("symbol", ""))
            _base = _symbol.split("/")[0].upper()
            _anchor = _anchor_weights.get(_base, 1.0)
            _volume_m = max(float(_row.get("volume_m", 0.0) or 0.0), 0.0)
            _strength = max(min(float(_row.get("strength", 0.0) or 0.0), 100.0), 0.0)
            _volume_weight = 1.0
            if _volume_m >= 1000:
                _volume_weight = 2.5
            elif _volume_m >= 300:
                _volume_weight = 2.0
            elif _volume_m >= 100:
                _volume_weight = 1.5
            elif _volume_m >= 30:
                _volume_weight = 1.2
            _strength_weight = 0.75 + (_strength / 100.0) * 0.5
            return _anchor * _volume_weight * _strength_weight

        for _r in _scan_results:
            _rv = _r.get("regime", "")
            if _rv in _regime_counts:
                _regime_counts[_rv] += 1
                _regime_scores[_rv] += _market_regime_weight(_r)

        _total_signals = sum(_regime_counts.values())
        _total_weight = sum(_regime_scores.values())
        if _total_weight > 0:
            _dominant = max(_regime_scores, key=_regime_scores.get)
        else:
            _dominant = "횡보/조정장"

        _bull_cnt  = _regime_counts["상승 추세장"]
        _bear_cnt  = _regime_counts["하락 추세장"]
        _side_cnt  = _regime_counts["횡보/조정장"]
        _bull_score = _regime_scores["상승 추세장"]
        _bear_score = _regime_scores["하락 추세장"]
        _side_score = _regime_scores["횡보/조정장"]
        _btc_regime = next((str(_r.get("regime", "")) for _r in _scan_results if str(_r.get("symbol", "")).startswith("BTC/")), "미포함")
        _eth_regime = next((str(_r.get("regime", "")) for _r in _scan_results if str(_r.get("symbol", "")).startswith("ETH/")), "미포함")

        if _dominant == "상승 추세장":
            _badge_cls  = "header-btn-like header-badge-live-bull"
            _regime_label = "🔴 상승장 LIVE"
            _tooltip_text = (
                f"📈 상승장입니다\n"
                f"(ADX ≥ {_adx_thresh:.0f} + 가격 > EMA{_ema_period})\n"
                f"─────────────────────\n"
                f"기준: 단순 개수 다수결이 아니라\n"
                f"BTC/ETH/대형코인 + 거래대금 + 신호강도 가중 점수\n"
                f"─────────────────────\n"
                f"📊 개수: 상승 {_bull_cnt} · 하락 {_bear_cnt} · 횡보 {_side_cnt}\n"
                f"⚖ 가중점수: 상승 {_bull_score:.1f} · 하락 {_bear_score:.1f} · 횡보 {_side_score:.1f}\n"
                f"🧭 BTC: {_btc_regime} / ETH: {_eth_regime}"
            )
        elif _dominant == "하락 추세장":
            _badge_cls  = "header-btn-like header-badge-live-bear"
            _regime_label = "🔵 하락장 LIVE"
            _tooltip_text = (
                f"📉 하락장입니다\n"
                f"(ADX ≥ {_adx_thresh:.0f} + 가격 < EMA{_ema_period})\n"
                f"─────────────────────\n"
                f"기준: 단순 개수 다수결이 아니라\n"
                f"BTC/ETH/대형코인 + 거래대금 + 신호강도 가중 점수\n"
                f"─────────────────────\n"
                f"📊 개수: 상승 {_bull_cnt} · 하락 {_bear_cnt} · 횡보 {_side_cnt}\n"
                f"⚖ 가중점수: 상승 {_bull_score:.1f} · 하락 {_bear_score:.1f} · 횡보 {_side_score:.1f}\n"
                f"🧭 BTC: {_btc_regime} / ETH: {_eth_regime}"
            )
        else:
            _badge_cls  = "header-btn-like header-badge-live"
            _regime_label = "🟢 횡보장 LIVE"
            _tooltip_text = (
                f"➡ 횡보장입니다\n"
                f"(ADX < {_adx_thresh:.0f} · 방향성 약함)\n"
                f"─────────────────────\n"
                f"기준: 단순 개수 다수결이 아니라\n"
                f"BTC/ETH/대형코인 + 거래대금 + 신호강도 가중 점수\n"
                f"─────────────────────\n"
                f"📊 개수: 상승 {_bull_cnt} · 하락 {_bear_cnt} · 횡보 {_side_cnt}\n"
                f"⚖ 가중점수: 상승 {_bull_score:.1f} · 하락 {_bear_score:.1f} · 횡보 {_side_score:.1f}\n"
                f"🧭 BTC: {_btc_regime} / ETH: {_eth_regime}"
            )

        st.markdown(
            f'<div class="live-badge-wrap">'
            f'  <div class="{_badge_cls}">'
            f'    <span class="dot"></span>{_regime_label}'
            f'  </div>'
            f'  <div class="live-tooltip">{_tooltip_text}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="header-btn-like header-badge-stopped">'
            '<span class="dot"></span>STOPPED</div>',
            unsafe_allow_html=True,
        )

# ══════════════════════════════════════════════════════
# 탭 구성
# ══════════════════════════════════════════════════════
tabs = st.tabs([
    "📊  대시보드",
    "🔍  스캐너",
    "📋  매매 이력",
    "🎯  포지션 진입",
    "⚙️  설정",
])

# TAB 1: 대시보드
with tabs[0]:
    render_dashboard(engine)

# TAB 2: 스캐너
with tabs[1]:
    render_scanner(engine)

# TAB 3: 매매 이력
with tabs[2]:
    render_history(engine)

# TAB 4: 포지션 진입
with tabs[3]:
    render_entry_guide()

# TAB 5: 설정
with tabs[4]:
    render_settings(engine)

# ── 자동 새로고침 ─────────────────────────────────
if st.session_state.auto_trading:
    time.sleep(15)
    st.rerun()
