"""
AI QUANTUM — Scanner Tab View Component
"""
import streamlit as st
import pandas as pd
from core.engine import QuantumEngine
from core.config import CFG

def render_scanner(engine):
    if not st.session_state.api_connected or not engine.is_ready:
        if st.session_state.get("api_error_msg"):
            st.error(f"API 연결 실패: {st.session_state.api_error_msg}")
        st.info("사이드바에서 Binance API를 연결하세요.")
        return

    # 상태 배지 및 마지막 스캔 시각 표시 영역
    last = engine.scanner.last_scan_time if engine.scanner else None
    last_scan_str = f"마지막 스캔: {last.strftime('%H:%M:%S')}" if last else "마지막 스캔: 대기 중"
    
    c_status, c_time = st.columns([2, 1])
    with c_status:
        if engine.scanner and engine.scanner.is_running:
            preset = st.session_state.active_preset
            badge_class = "badge-green-blink"
            if "1차" in preset:
                badge_class = "badge-pink-blink"
            elif "2차" in preset:
                badge_class = "badge-red-blink"
                
            st.markdown(
                f'<div class="{badge_class}">📡 {preset} 스캐너 백그라운드 가동 중</div>',
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                '<p style="color:#ef4444;font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;margin-top:5px;font-weight:700;">⏹ 스캔 엔진 중지.... (자동매매 ON 시 시작)</p>',
                unsafe_allow_html=True
            )
    with c_time:
        st.markdown(
            f'<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.85rem;color:#888;text-align:right;margin-top:5px;">{last_scan_str}</p>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='margin-bottom:15px;'></div>", unsafe_allow_html=True)
    
    results = engine.get_scan_results()

    if results:
        df_scan = pd.DataFrame(results)

        # 신호 필터
        def notify_signal_filter():
            st.toast(f"🔍 신호 필터가 변경되었습니다: {st.session_state.scanner_signal_filter}")
        signal_filter = st.selectbox(
            "🔍 신호 필터 선택",
            ["전체", "LONG 신호", "SHORT 신호", "신호 없음"],
            key="scanner_signal_filter",
            on_change=notify_signal_filter
        )
        if signal_filter == "LONG 신호":
            df_scan = df_scan[df_scan["signal"] == "long"]
        elif signal_filter == "SHORT 신호":
            df_scan = df_scan[df_scan["signal"] == "short"]
        elif signal_filter == "신호 없음":
            df_scan = df_scan[df_scan["signal"] == "none"]

        # 표시용 포맷
        if CFG.USE_RSI_FILTER:
            cols = ["symbol","price","change_pct","volume_m","signal","strength","regime","strategy_type","ema_ok","macd_ok","bb_ok","ema200_ok","ema200","rsi_ok","rsi"]
            col_names = ["종목","현재가","등락(%)","거래대금(M)","신호","강도(%)","시장국면","매매전략","추세 방향 일치","스퀴즈 돌파","모멘텀 방향","EMA 200 가드","EMA 200 가격","RSI 필터","RSI 수치"]
        else:
            cols = ["symbol","price","change_pct","volume_m","signal","strength","regime","strategy_type","ema_ok","macd_ok","bb_ok","ema200_ok","ema200"]
            col_names = ["종목","현재가","등락(%)","거래대금(M)","신호","강도(%)","시장국면","매매전략","추세 방향 일치","스퀴즈 돌파","모멘텀 방향","EMA 200 가드","EMA 200 가격"]

        display = df_scan[cols].copy()
        display.columns = col_names
        display["신호"] = display["신호"].map({"long":"🟢 LONG","short":"🔴 SHORT","none":"— "})
        display["시장국면"] = display["시장국면"].map({"Uptrend":"📈 상승장","Downtrend":"📉 하락장","Sideways":"↔️ 횡보장"}).fillna(display["시장국면"])
        display["매매전략"] = display["매매전략"].map({"Breakout":"⚡ 돌파","Mean Reversion":"🔄 단타"}).fillna(display["매매전략"])
        display["추세 방향 일치"] = display["추세 방향 일치"].map({True:"✅",False:"❌"})
        display["스퀴즈 돌파"] = display["스퀴즈 돌파"].map({True:"✅",False:"❌"})
        display["모멘텀 방향"] = display["모멘텀 방향"].map({True:"✅",False:"❌"})
        display["EMA 200 가드"] = display["EMA 200 가드"].map({True:"✅",False:"❌"})
        if "RSI 필터" in display.columns:
            display["RSI 필터"] = display["RSI 필터"].map({True:"✅",False:"❌"})

        def style_pnl(val):
            color = '#ef4444' if val >= 0 else '#3b82f6'
            return f'color: {color}; font-weight: bold;'

        st.dataframe(
            display.style.map(style_pnl, subset=["등락(%)"]),
            use_container_width=True,
            height=500,
            hide_index=True,
        )
    else:
        st.markdown(
            '<p style="color:#555;font-family:\'IBM Plex Mono\',monospace;">스캔 결과 없음 — 자동매매가 시작되면 결과가 이곳에 표시됩니다.</p>',
            unsafe_allow_html=True,
        )
