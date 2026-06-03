"""
AI QUANTUM — Dashboard Tab View Component
"""
import streamlit as st
import pandas as pd
import numpy as np
import time
import logging
import html
from datetime import datetime, timedelta

from core.engine import QuantumEngine
from core.config import CFG
import core.stats as stats_store
from core.history_helper import load_local_trade_history
from core.logger import reset_trade_history
from ui.chart_helper import draw_performance_chart

logger = logging.getLogger(__name__)

def _render_position_hover_styles():
    st.markdown(
        """
        <style>
        .position-hover-wrap {
            position: relative;
            overflow: visible;
            margin-bottom: 8px;
        }
        .position-hover-card {
            background: rgba(20, 24, 43, 0.85);
            border: 1px solid rgba(0, 224, 255, 0.2);
            border-radius: 8px;
            padding: 12px 14px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.4);
        }
        .position-hover-card:hover {
            border-color: rgba(0, 224, 255, 0.55);
            box-shadow: 0 0 0 1px rgba(0, 224, 255, 0.18), 0 10px 28px rgba(0,0,0,0.55);
        }
        .position-chart-pop {
            position: absolute;
            right: 0;
            top: calc(100% + 8px);
            width: 390px;
            max-width: min(390px, 86vw);
            padding: 12px;
            border-radius: 12px;
            background: linear-gradient(145deg, rgba(5, 8, 18, 0.98), rgba(13, 20, 38, 0.98));
            border: 1px solid rgba(0, 224, 255, 0.38);
            box-shadow: 0 18px 46px rgba(0,0,0,0.68), 0 0 28px rgba(0,224,255,0.12);
            opacity: 0;
            visibility: hidden;
            transform: translateY(-4px) scale(0.985);
            transition: opacity 0.15s ease, transform 0.15s ease, visibility 0.15s ease;
            z-index: 9999;
            pointer-events: none;
        }
        .position-hover-wrap:hover .position-chart-pop {
            opacity: 1;
            visibility: visible;
            transform: translateY(0) scale(1);
        }
        .position-chart-title {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
            color: #ffffff;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.82rem;
            font-weight: 800;
        }
        .position-chart-meta {
            color: #94a3b8;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            margin-top: 6px;
            display: flex;
            justify-content: space-between;
            gap: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

def _get_cached_position_ohlcv(engine: QuantumEngine, symbol: str, timeframe: str = "1m", limit: int = 80):
    cache = st.session_state.setdefault("position_chart_cache", {})
    key = (symbol, timeframe, limit)
    now = time.time()
    cached = cache.get(key)
    if cached and (now - cached["ts"]) < 45:
        return cached["df"]

    df = engine.get_ohlcv(symbol, timeframe=timeframe, limit=limit)
    cache[key] = {"ts": now, "df": df}
    return df

def _build_position_chart_pop(engine: QuantumEngine, p: dict) -> str:
    symbol = str(p.get("symbol", ""))
    timeframe = "1m"
    df = _get_cached_position_ohlcv(engine, symbol, timeframe=timeframe, limit=80)

    if df is None or getattr(df, "empty", True) or "close" not in df:
        return (
            "<div class='position-chart-title'>"
            f"<span>{html.escape(symbol)}</span><span>차트 준비 중</span>"
            "</div>"
            "<div style=\"color:#94a3b8;font-family:'JetBrains Mono';font-size:0.76rem;\">"
            "거래소 캔들 데이터를 아직 불러오지 못했습니다. 잠시 후 다시 올려보세요."
            "</div>"
        )

    closes = pd.to_numeric(df["close"].tail(80), errors="coerce").dropna().tolist()
    if len(closes) < 2:
        return (
            "<div class='position-chart-title'>"
            f"<span>{html.escape(symbol)}</span><span>데이터 부족</span>"
            "</div>"
        )

    width, height, pad = 360, 132, 12
    min_p, max_p = min(closes), max(closes)
    span = max(max_p - min_p, max(abs(max_p), 1.0) * 0.00001)
    points = []
    for i, price in enumerate(closes):
        x = pad + (i / (len(closes) - 1)) * (width - pad * 2)
        y = height - pad - ((price - min_p) / span) * (height - pad * 2)
        points.append(f"{x:.1f},{y:.1f}")

    first, last = closes[0], closes[-1]
    change_pct = ((last - first) / first * 100) if first else 0.0
    line_color = "#ef4444" if change_pct >= 0 else "#3b82f6"
    fill_color = "rgba(239,68,68,0.14)" if change_pct >= 0 else "rgba(59,130,246,0.14)"
    entry_price = float(p.get("entry_price") or 0.0)
    entry_ts = p.get("timestamp")
    
    entry_x = None
    if entry_ts:
        try:
            ts_series = df.index[-len(closes):]
            if len(ts_series) == len(closes):
                ms_timestamps = [ts.timestamp() * 1000 for ts in ts_series]
                if ms_timestamps:
                    start_ts, end_ts = ms_timestamps[0], ms_timestamps[-1]
                    if entry_ts < start_ts:
                        entry_x = pad
                    elif entry_ts > end_ts:
                        entry_x = width - pad
                    else:
                        span_ts = end_ts - start_ts
                        if span_ts > 0:
                            entry_x = pad + ((entry_ts - start_ts) / span_ts) * (width - pad * 2)
                        else:
                            entry_x = pad
        except Exception:
            pass

    entry_line = ""
    if entry_price > 0 and min_p <= entry_price <= max_p:
        entry_y = height - pad - ((entry_price - min_p) / span) * (height - pad * 2)
        entry_line += (
            f"<line x1='{pad}' y1='{entry_y:.1f}' x2='{width - pad}' y2='{entry_y:.1f}' "
            "stroke='rgba(255,204,0,1.0)' stroke-width='1.2' stroke-dasharray='4 4'>"
            "<animate attributeName='opacity' values='1;0.2;1' dur='1.2s' repeatCount='indefinite'/>"
            "</line>"
        )
    if entry_x is not None:
        entry_line += (
            f"<line x1='{entry_x:.1f}' y1='{pad}' x2='{entry_x:.1f}' y2='{height - pad}' "
            "stroke='rgba(239,68,68,0.8)' stroke-width='1.2' stroke-dasharray='4 4'/>"
            f"<polygon points='{entry_x - 5:.1f},{pad} {entry_x + 5:.1f},{pad} {entry_x:.1f},{pad + 6}' fill='rgba(239,68,68,1)'/>"
        )

    area_points = f"{pad},{height - pad} " + " ".join(points) + f" {width - pad},{height - pad}"
    last_y = height - pad - ((last - min_p) / span) * (height - pad * 2)
    safe_symbol = html.escape(symbol)
    side = "LONG" if str(p.get("side", "")).lower() == "long" else "SHORT"
    side_color = "#22c55e" if side == "LONG" else "#ef4444"

    return "".join([
        '<div class="position-chart-title">',
        f"<span>{safe_symbol}</span>",
        f'<span style="color:{line_color};">{change_pct:+.2f}% / {timeframe}</span>',
        "</div>",
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" aria-label="{safe_symbol} price movement">',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="10" fill="rgba(2,6,23,0.78)"/>',
        f'<line x1="{pad}" y1="{height - pad}" x2="{width - pad}" y2="{height - pad}" stroke="rgba(148,163,184,0.18)" stroke-width="1"/>',
        f'<line x1="{pad}" y1="{pad}" x2="{width - pad}" y2="{pad}" stroke="rgba(148,163,184,0.10)" stroke-width="1"/>',
        f'<polygon points="{area_points}" fill="{fill_color}"/>',
        entry_line,
        f'<polyline points="{" ".join(points)}" fill="none" stroke="{line_color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<circle cx="{width - pad}" cy="{last_y:.1f}" r="3.6" fill="{line_color}" stroke="#020617" stroke-width="1.5"/>',
        "</svg>",
        '<div class="position-chart-meta">',
        f'<span style="color:{side_color};font-weight:800;">{side}</span>',
        f"<span>현재 ${last:,.4f}</span>",
        f"<span>고가 ${max_p:,.4f}</span>",
        f"<span>저가 ${min_p:,.4f}</span>",
        "</div>",
    ])

def render_dashboard(engine: QuantumEngine):
    if not st.session_state.api_connected or not engine.is_ready:
        if st.session_state.get("api_error_msg"):
            st.error(f"API 연결 실패: {st.session_state.api_error_msg}")
        st.info("사이드바에서 Binance API를 연결하세요.")
        return

    # ── 데이터 통합 조회 ──────────────────────────
    dash = engine.get_dashboard_data()
    if not dash:
        dash = {
            "total_balance": 0.0,
            "free_margin": 0.0,
            "used_margin": 0.0,
            "realized_pnl": 0.0,
            "positions": [],
            "is_scanning": False,
            "is_trading": False,
            "engine_state": "ERROR",
        }
        st.warning("⚠️ 거래소 API 연결이 끊겼거나 응답하지 않아 실시간 잔고를 불러올 수 없습니다.")
        if hasattr(engine, '_error_msg') and engine._error_msg:
            st.error(f"오류 상세: {engine._error_msg}")
    
    raw_positions = dash.get("positions", [])
    _st = stats_store.load_stats()
    perf_start_str = _st.get("perf_start_time", "2026-05-27 22:06:00")
    try:
        perf_start_dt = datetime.strptime(perf_start_str, "%Y-%m-%d %H:%M:%S")
    except Exception:
        perf_start_dt = datetime(2026, 5, 27, 22, 6, 0)

    # ── KST 당일 기준 데이터 추출 및 계산 ──────────────────────────
    all_trades_today = load_local_trade_history()
    today_kst = (datetime.utcnow() + timedelta(hours=9)).date()
    today_start_dt = datetime(today_kst.year, today_kst.month, today_kst.day, 0, 0, 0)
    reset_daily_start_dt = max(today_start_dt, perf_start_dt)

    # 초기화 이후에는 버튼 클릭 시각을 당일 지표의 새 출발점으로 사용한다.
    today_exits_only = []
    for t in all_trades_today:
        if t.get('category') == '청산':
            t_time = t.get('timestamp')
            if isinstance(t_time, datetime):
                t_time_naive = t_time.replace(tzinfo=None)
                if t_time_naive >= reset_daily_start_dt:
                    today_exits_only.append(t)
            else:
                try:
                    t_dt = pd.to_datetime(t_time).replace(tzinfo=None)
                    if t_dt >= reset_daily_start_dt:
                        today_exits_only.append(t)
                except Exception:
                    pass

    # 당일 주문 번호별 그룹화하여 통합
    today_order_results = {}
    for t in today_exits_only:
        oid = t.get('order_id')
        if oid:
            if oid not in today_order_results:
                today_order_results[oid] = 0.0
            today_order_results[oid] += float(t.get('pnl', 0))

    today_wins = len([pnl for pnl in today_order_results.values() if pnl > 0])
    today_losses = len([pnl for pnl in today_order_results.values() if pnl < 0])
    today_exits_count = today_wins + today_losses
    today_win_rate = (today_wins / today_exits_count * 100) if today_exits_count > 0 else 0.0
    today_pnl = sum(float(t.get('pnl', 0)) for t in today_exits_only)

    # [v1.2.52] 포지션 데이터 취득 및 잔상 방지 필터링
    now_time = time.time()
    expired_symbols = [s for s, ts in st.session_state.closing_symbols.items() if (now_time - ts) > 15.0]
    for s in expired_symbols:
        st.session_state.closing_symbols.pop(s, None)
    
    positions = [
        p for p in raw_positions 
        if p.get('amount_usdt', 0) > 0.1 
        and p.get('symbol') not in st.session_state.closing_symbols
    ]
    
    # 3. 거래소 데이터와 동기화: 거래소에서 실제로 사라진 종목은 은폐 목록에서 제거
    current_exchange_symbols = {p['symbol'] for p in raw_positions}
    not_in_exchange = [s for s in list(st.session_state.closing_symbols.keys()) if s not in current_exchange_symbols]
    for s in not_in_exchange:
        st.session_state.closing_symbols.pop(s, None)

    # ── 상단 지표 (Custom Terminal Metrics) ──────────────────────────────
    m1, m2, m3, m4, m5 = st.columns(5)
    
    def render_terminal_metric(label, value, delta=None, is_pnl=False, tooltip=None):
        if is_pnl:
            try:
                val_num = float(str(value).split('/')[0].replace('$','').replace(',','').replace('+',''))
            except ValueError:
                val_num = 0.0
            color = "#ef4444" if val_num >= 0 else "#3b82f6"
            border_glow = "rgba(239, 68, 68, 0.15)" if val_num >= 0 else "rgba(59, 130, 246, 0.15)"
        else:
            color = "#ffffff"
            border_glow = "rgba(0, 224, 255, 0.12)"
        
        delta_html = ""
        if delta is not None:
            try:
                d_num = float(str(delta).split(' ')[0].replace('$','').replace(',','').replace('+','').replace('%','').strip())
                d_color = "#ef4444" if d_num >= 0 else "#3b82f6"
                delta_html = f'<div style="color:{d_color}; font-size:0.9rem; margin-top:2px; font-family:\'JetBrains Mono\';">{delta}</div>'
            except ValueError:
                d_color = "#ef4444" if "🔴" in str(delta) or "LOCKED" in str(delta) else "#10b981"
                delta_html = f'<div style="color:{d_color}; font-size:0.9rem; margin-top:2px; font-family:\'JetBrains Mono\'; font-weight:700;">{delta}</div>'
        
        tooltip_html = ""
        if tooltip:
            tooltip_html = f'<span class="terminal-tooltip" style="margin-left:6px;">ℹ<span class="tooltip-text">{tooltip}</span></span>'
            
        st.markdown(
            f"""
            <div style="background:#0f0f0f; border:1px solid #262626; padding:12px; border-radius:8px; height:105px;
                        box-shadow: 0 4px 20px {border_glow}; transition: all 0.3s ease; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;">
                <div style="color:#cccccc; font-size:0.85rem; font-family:\'JetBrains Mono\'; text-transform:uppercase; letter-spacing:0.05em; display:flex; align-items:center; justify-content:center;">
                    {label} {tooltip_html}
                </div>
                <div style="color:{color}; font-size:1.5rem; font-family:\'JetBrains Mono\'; font-weight:700; margin-top:4px;">{value}</div>
                {delta_html}
            </div>
            """,
            unsafe_allow_html=True
        )

    with m1:
        render_terminal_metric("💰 총 잔고", f"${dash['total_balance']:,.2f}", 
                               tooltip="거래소 지갑에 있는 실제 총 자산(USDT)입니다.<br><br>미실현 손익(PnL)은 아직 포함되지 않은, 가용 증거금과 사용 중인 증거금의 총합입니다.")
    with m2:
        raw_total_upnl = sum(p["pnl_usdt"] for p in positions)
        total_upnl = raw_total_upnl - float(_st.get("baseline_unrealized_pnl_usdt", 0.0) or 0.0)
        render_terminal_metric("미실현 손익", f"${total_upnl:+.2f}", delta=f"{total_upnl:+.2f}", is_pnl=True,
                               tooltip="초기화 시점의 미실현 손익을 기준값으로 잡고, 이후 변동분만 표시합니다.")
    with m3:
        render_terminal_metric("금일 실현 손익", f"${today_pnl:+.2f}", delta=f"{today_pnl:+.2f}", is_pnl=True,
                               tooltip="오늘 00:00 KST와 마지막 초기화 시각 중 더 늦은 시점부터 발생한 실현 손익입니다.")

    with m4:
        if getattr(CFG, "USE_AUTO_COMPOUND", False):
            compound_pct = float(getattr(CFG, "AUTO_COMPOUND_PCT", 18.0))
            margin_per_pos = dash['total_balance'] * (compound_pct / 100.0)
        else:
            margin_per_pos = CFG.MARGIN_USDT
        raw_bot_used_margin = len(positions) * margin_per_pos
        bot_used_margin = max(0.0, raw_bot_used_margin - float(_st.get("baseline_used_margin_usdt", 0.0) or 0.0))
        render_terminal_metric("사용 중 증거금", f"${bot_used_margin:,.2f}",
                               tooltip="현재 봇이 보유 중인 포지션들에 할당된 증거금 총액입니다.<br><br>(현재 포지션 수 × 1회 진입 증거금(복리/고정))")
    with m5:
        bot_free_margin = max(0.0, dash['total_balance'] - bot_used_margin)
        render_terminal_metric("가용 증거금", f"${bot_free_margin:,.2f}",
                               tooltip="실제 총 잔고에서 현재 봇이 사용 중인 증거금을 뺀 순수 가용 현금입니다.<br><br>(총 잔고 - 사용 중 증거금)")

    st.markdown("---")

    # ── 포지션 / 로그 ──────────────────────────
    col_pos, col_log = st.columns([1.2, 1])

    with col_pos:
        _render_position_hover_styles()
        col_title, col_bulk = st.columns([1, 1])
        with col_title:
            st.markdown(
                '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;color:#cccccc;letter-spacing:0.1em;">ACTIVE POSITIONS</p>',
                unsafe_allow_html=True,
            )
        with col_bulk:
            if positions:
                st.markdown('<div class="small-btn-marker"></div>', unsafe_allow_html=True)
                if st.button("🔴 모든 종목 일괄청산", use_container_width=True, key="bulk_close"):
                    for _p in positions:
                        st.session_state.closing_symbols[_p['symbol']] = time.time()
                    with st.spinner("⏳ 모든 포지션 청산 중..."):
                        try:
                            count = engine.close_all_positions()
                        except Exception as be:
                            st.error(f"❌ 일괄청산 오류: {be}")
                            count = 0
                    if count > 0:
                        if engine.trader:
                            engine.trader.trigger_global_cooldown(60)
                        st.toast(f"✅ {count}개 포지션 일괄 청산 완료")
                        time.sleep(1)
                        st.rerun()
                    elif count == -1:
                        if engine.trader:
                            engine.trader.trigger_global_cooldown(60)
                        for _p in positions:
                            st.session_state.closing_symbols.pop(_p['symbol'], None)
                        st.warning("⚠️ 일부 포지션만 청산됨 (API 지연) — 잔여 포지션은 화면에서 직접 확인 후 수동 청산")
                        time.sleep(2)
                        st.rerun()
                    else:
                        for _p in positions:
                            st.session_state.closing_symbols.pop(_p['symbol'], None)
                        st.error("❌ 일괄청산 실패 또는 청산된 포지션 없음 (시스템 로그 확인)")

        pos_placeholder = st.empty()
        with pos_placeholder.container():
            if not positions:
                st.markdown(
                    '<p style="color:#444;font-family:\'IBM Plex Mono\',monospace;font-size:0.8rem;">포지션 없음</p>',
                    unsafe_allow_html=True,
                )
            else:
                for p in positions:
                    pnl_color = "#ef4444" if p["pnl_usdt"] >= 0 else "#3b82f6"
                    side_badge = (
                        "🟢 LONG" if p["side"] == "long" else "🔴 SHORT"
                    )
                    
                    strat_type = "Breakout"
                    if engine.trader and hasattr(engine.trader, 'position_strategies'):
                        strat_type = engine.trader.position_strategies.get(p["symbol"], "Breakout")
                    strat_badge = "⚡ 돌파(추세)" if strat_type == "Breakout" else "🔄 단타(역추세)"
                    chart_pop_html = _build_position_chart_pop(engine, p)

                    pc1, pc2 = st.columns([3.5, 1])
                    with pc1:
                        st.markdown(
                            "".join([
                                '<div class="position-hover-wrap">',
                                '<div class="position-hover-card">',
                                '<div style="display:flex; justify-content:space-between; margin-bottom:6px; border-bottom:1px solid rgba(255,255,255,0.05); padding-bottom:6px;">',
                                f'<span style="font-family:\'JetBrains Mono\'; font-size:1.0rem; font-weight:700; color:#ffffff;">{p["symbol"]}</span>',
                                f'<span style="font-family:\'JetBrains Mono\'; font-size:1.0rem; font-weight:700; color:{pnl_color}; text-shadow: 0 0 8px {pnl_color}40;">{p["pnl_usdt"]:+.4f} USDT ({p["pnl_pct"]:+.1f}%)</span>',
                                "</div>",
                                '<div style="font-family:\'JetBrains Mono\'; font-size:0.85rem; color:#e2e8f0; display:flex; flex-wrap:wrap; gap:12px;">',
                                f'<span style="background:rgba(255,255,255,0.08); padding:2px 6px; border-radius:4px; font-weight:600;">{side_badge}</span>',
                                f'<span style="background:rgba(255,204,0,0.15); color:#ffcc00; padding:2px 6px; border-radius:4px; font-weight:600;">{strat_badge}</span>',
                                f'<span>진입가: <b>${p["entry_price"]:,.4f}</b></span>',
                                f'<span>현재가: <b>${p["mark_price"]:,.4f}</b></span>',
                                f'<span>레버리지: <b>{p["leverage"]}x</b></span>',
                                f'<span>평가금: <b>${p["amount_usdt"]:,.2f}</b></span>',
                                "</div>",
                                "</div>",
                                f'<div class="position-chart-pop">{chart_pop_html}</div>',
                                "</div>",
                            ]),
                            unsafe_allow_html=True,
                        )
                    with pc2:
                        duration_str = "[00시간 00분]"
                        duration_style = "font-family:'JetBrains Mono'; font-size:0.98rem; color:#cccccc; text-align:center; margin-bottom:0px;"
                        
                        if p.get("timestamp"):
                            import datetime as dt_mod
                            entry_dt = dt_mod.datetime.fromtimestamp(p["timestamp"] / 1000, tz=dt_mod.timezone.utc)
                            diff = dt_mod.datetime.now(dt_mod.timezone.utc) - entry_dt
                            hrs, rem = divmod(int(diff.total_seconds()), 3600)
                            mins = rem // 60
                            duration_str = f"[{hrs:02d}시간 {mins:02d}분]"
                            
                            if hrs >= 3:
                                duration_style = "font-family:'JetBrains Mono'; font-size:0.98rem; color:white; background:#ff3b30; text-align:center; margin-bottom:0px; font-weight:700;"
                            
                        st.markdown(
                            f'<div style="{duration_style}">{duration_str}</div>',
                            unsafe_allow_html=True
                        )
                        st.markdown('<div class="small-btn-marker"></div>', unsafe_allow_html=True)
                        if st.button("즉시청산", key=f"close_{p['symbol']}", use_container_width=True):
                            st.session_state.closing_symbols[p['symbol']] = time.time()
                            with st.spinner(f"⏳ {p['symbol']} 청산 중..."):
                                try:
                                    ok = engine.close_position(p["symbol"], p["side"])
                                except Exception as ce:
                                    logger.error(f"[UI] {p['symbol']} 즉시청산 예외: {ce}")
                                    ok = False
                            if ok:
                                if engine.trader:
                                    engine.trader.trigger_symbol_cooldown(p['symbol'], 60)
                                st.toast(f"✅ {p['symbol']} 청산 완료")
                                time.sleep(0.5)
                                st.rerun()
                            else:
                                st.session_state.closing_symbols.pop(p['symbol'], None)
                                st.error(f"❌ {p['symbol']} 청산 실패 (시스템 로그 확인)")

    with col_log:
        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;color:#cccccc;letter-spacing:0.1em;">SYSTEM LOG</p>',
            unsafe_allow_html=True,
        )
        logs = engine.get_scanner_logs(30) if engine.scanner else ["[SYS] 엔진 미연결"]
        
        if logs:
            latest_line = f'<div class="log-latest" style="margin-bottom:4px;">{logs[-1]}</div>'
            other_lines = "".join([f'<div style="margin-bottom:4px; border-bottom:1px solid #1a1a1a;">{log}</div>' for log in reversed(logs[:-1])])
            log_html = f"{latest_line}{other_lines}"
        else:
            log_html = "로그 없음"

        st.markdown(
            f'<div class="log-box">{log_html}</div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")

    # ── 고밀도 터미널 메트릭 바 (Image 1 Style) ──────────
    daily_pnl = today_pnl
    seed_money = _st.get("seed_money", 50.0)
    cumulative_base_money = seed_money
    now_kst = datetime.utcnow() + timedelta(hours=9)
    
    all_trades = all_trades_today
    
    today_exits = []
    for t in all_trades:
        if t.get('category') == '청산':
            t_time = t.get('timestamp')
            if isinstance(t_time, datetime):
                t_time_naive = t_time.replace(tzinfo=None)
                if t_time_naive >= reset_daily_start_dt:
                    today_exits.append(t)
            else:
                try:
                    t_dt = pd.to_datetime(t_time).replace(tzinfo=None)
                    if t_dt >= reset_daily_start_dt:
                        today_exits.append(t)
                except Exception:
                    pass
    
    order_results = {}
    for t in today_exits:
        oid = t.get('order_id')
        if oid:
            if oid not in order_results:
                order_results[oid] = 0.0
            order_results[oid] += float(t.get('pnl', 0))

    wins = len([pnl for pnl in order_results.values() if pnl > 0])
    losses = len([pnl for pnl in order_results.values() if pnl < 0])
    orders_today = wins + losses
    today_win_rate = (wins / orders_today * 100) if orders_today > 0 else 0.0

    # SINCE(초기화 시점) 이후 누적 주문/승률
    since_exits = []
    for t in all_trades:
        if t.get('category') != '청산':
            continue
        t_time = t.get('timestamp')
        if isinstance(t_time, datetime):
            t_dt = t_time.replace(tzinfo=None)
        else:
            try:
                t_dt = pd.to_datetime(t_time).replace(tzinfo=None)
            except Exception:
                continue
        if t_dt >= perf_start_dt:
            since_exits.append(t)

    since_order_results = {}
    for t in since_exits:
        oid = t.get('order_id')
        if oid:
            if oid not in since_order_results:
                since_order_results[oid] = 0.0
            since_order_results[oid] += float(t.get('pnl', 0))

    since_wins = len([pnl for pnl in since_order_results.values() if pnl > 0])
    since_losses = len([pnl for pnl in since_order_results.values() if pnl < 0])
    since_orders = since_wins + since_losses
    since_win_rate = (since_wins / since_orders * 100) if since_orders > 0 else 0.0
    since_win_arrow = "↗" if since_win_rate >= 50 else "↘"
    since_win_color = "#ef4444" if since_win_rate > 50 else "#3b82f6"
    since_pnl = sum(float(t.get('pnl', 0)) for t in since_exits)
    
    # 누적 수익률은 초기화 기준금 대비 현재 총잔고 증감률 기준, 금일 수익률은 SINCE 이후 실현손익 기준
    total_pnl_pct = ((dash['total_balance'] - cumulative_base_money) / cumulative_base_money) * 100 if cumulative_base_money > 0 else 0.0
    daily_pnl_pct = (since_pnl / seed_money) * 100 if seed_money > 0 else 0.0
    elapsed_seconds = max((now_kst - perf_start_dt).total_seconds(), 1.0)
    elapsed_days = max(elapsed_seconds / 86400.0, 1.0)
    daily_avg_roi = total_pnl_pct / elapsed_days
    
    today_win_arrow = "↗" if today_win_rate >= 50 else "↘"
    today_win_color = "#ef4444" if today_win_rate > 50 else "#3b82f6"
    
    st.markdown(
        f"""
        <div class="metric-bar-container">
            <div class="terminal-metric-item">
                <div class="terminal-metric-label">
                    ⚖ 누적 수익률
                    <span class="terminal-tooltip">ℹ
                        <span class="tooltip-text">
                            기준: {perf_start_dt.strftime('%Y-%m-%d %H:%M')} 초기화 잔고 {cumulative_base_money:.2f} USDT 대비 현재 총잔고 증감률<br><br>
                            현재 총잔고: {dash['total_balance']:.2f} USDT
                        </span>
                    </span>
                </div>
                <div class="terminal-metric-value" style="color:{"#ef4444" if total_pnl_pct >= 0 else "#3b82f6"};">
                    {total_pnl_pct:+.2f}%
                </div>
                <div class="terminal-metric-sub">
                    <span style="color:#888;">기준금 대비 증감</span>
                    <span style="color:{"#ef4444" if (dash['total_balance'] - cumulative_base_money) >= 0 else "#3b82f6"}; font-weight:bold;">
                        {(dash['total_balance'] - cumulative_base_money):+,.2f} USDT
                    </span>
                </div>
            </div>
            <div class="terminal-metric-item">
                <div class="terminal-metric-label">
                    ⚡ 금일 수익률
                    <span class="terminal-tooltip">ℹ
                        <span class="tooltip-text">
                            초기화 시점(SINCE)부터 현재까지의 누적 수익률(%)입니다.<br><br>
                            참고: SINCE 시각은 '수익률,승률 초기화' 버튼을 마지막으로 클릭한 시각입니다.<br><br>
                            초기 시드머니({seed_money:.2f} USDT) 대비 실현손익 비율로 계산됩니다.
                        </span>
                    </span>
                </div>
                <div class="terminal-metric-value" style="color:{"#ef4444" if daily_pnl_pct >= 0 else "#3b82f6"};">
                    {daily_pnl_pct:+.2f}%
                </div>
                <div class="terminal-metric-sub">
                    <span style="color:#888;">SINCE {perf_start_dt.strftime('%Y.%m.%d %H:%M')}</span>
                </div>
            </div>
            <div class="terminal-metric-item">
                <div class="terminal-metric-label">
                    📈 일 평균 수익률
                    <span class="terminal-tooltip">ℹ
                        <span class="tooltip-text">
                            누적 수익률을 누적 일수(현재시각 - 초기화시점)로 나눈 일평균 수익률입니다.<br><br>
                            경과 시간: {elapsed_days:.2f}일
                        </span>
                    </span>
                </div>
                <div class="terminal-metric-value" style="color:{"#ef4444" if daily_avg_roi >= 0 else "#3b82f6"};">
                    {daily_avg_roi:+.2f}%
                </div>
                <div class="terminal-metric-sub" style="color:#ffffff;">
                    일 평균
                </div>
            </div>
            <div class="terminal-metric-item">
                <div class="terminal-metric-label">
                    🧾 누적 주문 및 승률
                    <span class="terminal-tooltip">ℹ
                        <span class="tooltip-text">
                            수익률/승률 초기화 시점(SINCE) 이후 청산 완료된 최종 거래 건수와 승률입니다.<br><br>
                            집계 기준: SINCE {perf_start_dt.strftime('%Y.%m.%d %H:%M')}
                        </span>
                    </span>
                </div>
                <div class="terminal-metric-value">{since_orders}건</div>
                <div class="terminal-metric-sub" style="color:#ffffff;">
                    <span style="font-size:0.7rem; color:{since_win_color};">{since_win_arrow}</span>
                    <span style="color:{since_win_color}; font-weight:bold;">{since_win_rate:.1f}%</span>
                    <span style="color:#888;">({since_wins}W/{since_losses}L)</span>
                </div>
            </div>
            <div class="terminal-metric-item">
                <div class="terminal-metric-label">
                    🎯 당일 주문 및 승률
                    <span class="terminal-tooltip">ℹ
                        <span class="tooltip-text">
                            오늘 KST 00:00:00과 마지막 초기화 시각 중 더 늦은 시점 이후에 청산 완료된 최종 거래 횟수와 승률입니다.<br><br>
                            에러나 진입 유실이 아닌, 정상적으로 진입 후 청산까지 한 사이클이 완전히 종료된 실제 매매 건수만을 엄격하게 카운트하여 표기합니다.
                        </span>
                    </span>
                </div>
                <div class="terminal-metric-value">{orders_today}건</div>
                <div class="terminal-metric-sub" style="color:#ffffff;">
                    <span style="font-size:0.7rem; color:{today_win_color};">{today_win_arrow}</span>
                    <span style="color:{today_win_color}; font-weight:bold;">{today_win_rate:.1f}%</span>
                    <span style="color:#888;">({wins}W/{losses}L)</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # [v1.4.11] 누적 데이터 및 통계 초기화 긴 버튼 추가
    if st.button("📊  수익률,승률 초기화", use_container_width=True, key="dashboard_stats_reset",
                 help="이 버튼을 누르면 지금까지 쌓인 누적 수익률, 승률(W/L), 주문 횟수 등 모든 성적표가 싹 다 0으로 리셋됩니다. 현재 총 잔고를 새로운 '시드 머니'로 잡고 현재 시각부터 기록을 시작합니다."):
        d_data = engine.get_dashboard_data()
        current_bal = d_data.get("total_balance", 50.0)
        if current_bal <= 0:
            current_bal = 50.0
        stats_store.reset_stats(
            current_bal,
            baseline_unrealized_pnl=raw_total_upnl,
            baseline_used_margin=raw_bot_used_margin,
        )
        if engine and engine.trader:
            engine.trader.daily_pnl_usdt = 0.0
            engine.trader.orders_today = 0
        reset_trade_history()
        st.toast("✅ 모든 누적 통계 데이터가 현재 시각 및 총 잔고 기준으로 초기화되었습니다.")
        time.sleep(0.5)
        st.rerun()

    # Draw chart helper
    draw_performance_chart(engine, now_kst, perf_start_dt, daily_avg_roi)
