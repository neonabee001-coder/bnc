"""
AI QUANTUM — Settings Tab View Component
"""
import streamlit as st
import time
from core.config import CFG
import core.stats as stats_store
from core.logger import reset_trade_history

def sync_p(src_key: str, dst_key: str, cfg_attr: str, is_pct: bool = False):
    """위젯 간 값 동기화 및 CFG 반영 (콤마 구분 다중 목적지 지원)"""
    val = st.session_state[src_key]
    if isinstance(dst_key, str) and "," in dst_key:
        dst_keys = [k.strip() for k in dst_key.split(",") if k.strip()]
    elif isinstance(dst_key, (list, tuple)):
        dst_keys = dst_key
    else:
        dst_keys = [dst_key]

    for k in dst_keys:
        st.session_state[k] = val

    real_val = val / 100.0 if is_pct else val
    setattr(CFG, cfg_attr, real_val)

    # [v2.1.3] 백그라운드 엔진 및 서브모듈(trader, scanner, strategy)의 실시간 설정 동기화
    _engine = st.session_state.get("engine")
    if _engine:
        setattr(_engine.cfg, cfg_attr, real_val)
        if _engine.trader:
            setattr(_engine.trader.cfg, cfg_attr, real_val)
        if _engine.scanner:
            setattr(_engine.scanner.cfg, cfg_attr, real_val)
            if _engine.scanner.strategy:
                setattr(_engine.scanner.strategy.cfg, cfg_attr, real_val)

    # 파일로 영구 저장
    CFG.save_settings()

    # [v3.5.1] 설정 값 변경 알림 팝업 추가
    st.toast(f"⚙️ 설정 값이 변경되었습니다: {cfg_attr} ➔ {val}{'%' if is_pct else ''}")


def render_settings(engine):
    st.markdown(
        '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;color:#cccccc;letter-spacing:0.1em;">STRATEGY PARAMETERS</p>',
        unsafe_allow_html=True,
    )

    s1, s2 = st.columns(2)
    with s1:
        st.number_input("🚀 레버리지 (x)", 1, 20, CFG.LEVERAGE, step=1, key="main_leverage",
                        on_change=sync_p, args=("main_leverage", "sb_leverage", "LEVERAGE"))
        st.checkbox(
            "⚡ 복리 모드 사용",
            value=getattr(CFG, "USE_AUTO_COMPOUND", False),
            key="main_use_auto_compound",
            on_change=sync_p,
            args=("main_use_auto_compound", "sb_use_auto_compound", "USE_AUTO_COMPOUND"),
            help="ON: 총잔고의 설정 비율(%)을 1회 진입 증거금으로 사용합니다.",
        )
        st.number_input(
            "📊 총잔고 사용 비율 (%)",
            1.0,
            100.0,
            float(getattr(CFG, "AUTO_COMPOUND_PCT", 18.0)),
            step=1.0,
            key="main_auto_compound_pct",
            on_change=sync_p,
            args=("main_auto_compound_pct", "sb_auto_compound_pct", "AUTO_COMPOUND_PCT"),
            disabled=not bool(st.session_state.get("main_use_auto_compound", getattr(CFG, "USE_AUTO_COMPOUND", False))),
            help="예: 18 입력 시 총잔고의 18%를 1회 진입 증거금으로 사용합니다.",
        )
        st.number_input(
            "💵 1회 진입 증거금 (USDT)",
            1.0,
            10000.0,
            float(CFG.MARGIN_USDT),
            step=1.0,
            key="main_margin",
            on_change=sync_p,
            args=("main_margin", "sb_margin", "MARGIN_USDT"),
            disabled=bool(st.session_state.get("main_use_auto_compound", getattr(CFG, "USE_AUTO_COMPOUND", False))),
            help="복리 모드 OFF일 때 사용됩니다.",
        )
        st.number_input("👥 최대 동시 포지션 수", 1, 10, CFG.MAX_POSITIONS, step=1, key="main_max_pos",
                        on_change=sync_p, args=("main_max_pos", "sb_max_pos", "MAX_POSITIONS"))
        st.number_input("⏱️ 스캔 주기 (초)", 10, 300, CFG.SCAN_INTERVAL_SEC, step=10, key="main_scan_interval",
                        on_change=sync_p, args=("main_scan_interval", "main_scan_interval", "SCAN_INTERVAL_SEC"))
        st.number_input("💵 최소 거래대금 (USDT)", 100000.0, 50000000.0, float(CFG.MIN_VOLUME_USDT), step=1000000.0, key="main_min_vol",
                        on_change=sync_p, args=("main_min_vol", "main_min_vol", "MIN_VOLUME_USDT"))

    with s2:
        st.checkbox("✨ ATR 다이내믹 청산 사용", value=getattr(CFG, "USE_DYNAMIC_SLTP", True), key="main_use_dynamic_sltp", on_change=sync_p, args=("main_use_dynamic_sltp", "sb_use_dynamic_sltp", "USE_DYNAMIC_SLTP"))
        m_col1, m_col2 = st.columns(2)
        with m_col1:
            st.number_input("🎯 익절 ATR 배수", 0.5, 10.0, float(getattr(CFG, "ATR_TP_MULT", 2.0)), step=0.1, key="main_atr_tp_mult", on_change=sync_p, args=("main_atr_tp_mult", "sb_atr_tp_mult", "ATR_TP_MULT"))
        with m_col2:
            st.number_input("🛡️ 손절 ATR 배수", 0.5, 10.0, float(getattr(CFG, "ATR_SL_MULT", 1.5)), step=0.1, key="main_atr_sl_mult", on_change=sync_p, args=("main_atr_sl_mult", "sb_atr_sl_mult", "ATR_SL_MULT"))
        st.markdown("---")
        st.checkbox("✨ 하이브리드 트레일링 스톱 사용", value=getattr(CFG, "USE_TRAILING_STOP", False) or False, key="main_use_trailing_stop", on_change=sync_p, args=("main_use_trailing_stop", "sb_use_trailing_stop", "USE_TRAILING_STOP"))
        m_ts1, m_ts2 = st.columns(2)
        with m_ts1:
            st.number_input("🚀 트레일링 발동 (%)", 0.1, 10.0, round(float(getattr(CFG, "TRAILING_ACTIVATE_PCT", 0.015) or 0.015)*100, 2), step=0.01, format="%.2f", key="main_trailing_activate_pct", on_change=sync_p, args=("main_trailing_activate_pct", "sb_trailing_activate_pct", "TRAILING_ACTIVATE_PCT", True))
        with m_ts2:
            st.number_input("📉 수익 반납 청산 (%)", 0.1, 5.0, round(float(getattr(CFG, "TRAILING_CALLBACK_PCT", 0.003) or 0.003)*100, 2), step=0.01, format="%.2f", key="main_trailing_callback_pct", on_change=sync_p, args=("main_trailing_callback_pct", "sb_trailing_callback_pct", "TRAILING_CALLBACK_PCT", True))
        st.markdown("---")
        st.number_input("🎯 고정 익절 (%)", 0.1, 20.0, float(CFG.TAKE_PROFIT_PCT * 100), step=0.1, key="main_tp",
                        on_change=sync_p, args=("main_tp", "sb_tp", "TAKE_PROFIT_PCT", True))
        st.number_input("🛡️ 고정 손절 (%)", 0.1, 10.0, float(CFG.STOP_LOSS_PCT * 100), step=0.1, key="main_sl",
                        on_change=sync_p, args=("main_sl", "sb_sl", "STOP_LOSS_PCT", True))
        st.number_input("🛡️ 일일 손실 한도 (USDT)", 1.0, 100.0, float(CFG.DAILY_LOSS_LIMIT_USDT), step=1.0, key="main_daily_loss_limit",
                        on_change=sync_p, args=("main_daily_loss_limit", "main_daily_loss_limit", "DAILY_LOSS_LIMIT_USDT"))

    st.markdown("---")
    st.markdown('<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.75rem;color:#ff9900;letter-spacing:0.1em;margin-top:10px;">TTM SQUEEZE INDICATORS</p>', unsafe_allow_html=True)
    t1, t2, t3 = st.columns(3)
    with t1:
        st.number_input("📈 BB 기간", 5, 100, CFG.BB_PERIOD, step=1, key="main_bb_period",
                        on_change=sync_p, args=("main_bb_period", "sb_bb_period", "BB_PERIOD"))
        tf_options = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"]
        st.selectbox("⏱️ 타임프레임", tf_options, index=tf_options.index(CFG.TIMEFRAME), key="main_timeframe",
                     on_change=sync_p, args=("main_timeframe", "sb_timeframe", "TIMEFRAME"))
    with t2:
        st.number_input("📏 BB 편차 배수", 1.0, 5.0, float(CFG.BB_STD), step=0.1, key="main_bb_std",
                        on_change=sync_p, args=("main_bb_std", "sb_bb_std", "BB_STD"))
        st.number_input("📏 KC ATR 배수", 0.5, 5.0, float(CFG.TTM_KC_MULT), step=0.1, key="main_kc_mult",
                        on_change=sync_p, args=("main_kc_mult", "sb_kc_mult", "TTM_KC_MULT"))
    with t3:
        st.number_input("⏱️ TTM 모멘텀 기간", 5, 100, CFG.TTM_MOM_PERIOD, step=1, key="main_ttm_mom_period",
                        on_change=sync_p, args=("main_ttm_mom_period", "sb_ttm_mom_period", "TTM_MOM_PERIOD"))
        st.number_input("⏳ 최대 보유 시간 (h)", 1.0, 72.0, float(getattr(CFG, "MAX_HOLDING_HOURS", 18.0)), step=0.5, key="main_max_holding_hours",
                        on_change=sync_p, args=("main_max_holding_hours", "sb_max_holding_hours", "MAX_HOLDING_HOURS"),
                        help="포지션 최대 보유 시간(h)\n이 시간을 초과하면 손익절 도달 여부와 무관하게 시장가 강제청산\n권장: 1h봉 기준 18.0h (18봉)")
                        
    st.markdown("---")
    st.markdown('<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.75rem;color:#00ff99;letter-spacing:0.1em;margin-top:10px;">VOLUME SURGE FILTER</p>', unsafe_allow_html=True)
    v1, v2 = st.columns(2)
    with v1:
        st.checkbox("📊 거래량 급증 필터 활성화", value=getattr(CFG, "USE_VOL_FILTER", False) or False, key="main_use_vol_filter", on_change=sync_p, args=("main_use_vol_filter", "sb_use_vol_filter", "USE_VOL_FILTER"),
            help="⚠️ 진입 차단 주의: ON이면 현재 거래량 > 평균×배수 조건 미충족 시 신호강도=80이어도 방향=— 로 전종목 진입 차단.\n하락장·횡보장에서 거래량이 평균 이상으로 급증하지 않으면 아무리 스퀴즈 신호가 좋아도 진입 불가.\n▶ 진입이 안 될 때 첫 번째로 확인할 항목. OFF로 끄거나 배수를 1.0~1.2로 낮출 것.")
        st.number_input("⏱️ 기준 MA 기간", 5, 100, int(getattr(CFG, "VOL_MA_PERIOD", 20) or 20), step=1, key="main_vol_ma_period", on_change=sync_p, args=("main_vol_ma_period", "sb_vol_ma_period", "VOL_MA_PERIOD"),
            help="거래량 이동평균 계산 기간. 기본값 20봉. 이 평균의 '돌파 배수'배 이상일 때만 진입.")
    with v2:
        st.number_input("📈 롱 돌파 요구 배수 (x)", 0.1, 5.0, float(getattr(CFG, "VOL_SURGE_MULT", 1.5) or 1.5), step=0.1, key="main_vol_surge_mult", on_change=sync_p, args=("main_vol_surge_mult", "sb_vol_surge_mult", "VOL_SURGE_MULT"),
            help="⚠️ 롱 진입 시 현재 거래량 > 평균 × 배수 일 때 진입. 기본 1.5배.")
        st.number_input("📉 숏 돌파 요구 배수 (x)", 0.1, 5.0, float(getattr(CFG, "SHORT_VOL_SURGE_MULT", 0.8) or 0.8), step=0.1, key="main_short_vol_surge_mult", on_change=sync_p, args=("main_short_vol_surge_mult", "sb_short_vol_surge_mult", "SHORT_VOL_SURGE_MULT"),
            help="⚠️ 숏 진입 시 현재 거래량 > 평균 × 배수 일 때 진입. 하락장은 거래량이 텅 비어있는 경우가 많아 0.8배를 권장합니다.")

    st.markdown("---")
    st.markdown(
        '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.75rem;color:#ff9900;letter-spacing:0.1em;margin-top:10px;">RSI FILTER PARAMETERS</p>',
        unsafe_allow_html=True,
    )
    r1, r2, r3 = st.columns(3)
    with r1:
        st.number_input("RSI 기간", 2, 100, CFG.RSI_PERIOD, step=1, key="settings_rsi_period",
                        on_change=sync_p, args=("settings_rsi_period", "sb_rsi_period,main_rsi_period", "RSI_PERIOD"))
    with r2:
        st.number_input("RSI 롱 상한선", 10.0, 90.0, float(CFG.RSI_OVERBOUGHT), step=1.0, key="settings_rsi_overbought",
                        on_change=sync_p, args=("settings_rsi_overbought", "sb_rsi_overbought,main_rsi_overbought", "RSI_OVERBOUGHT"))
    with r3:
        st.number_input("RSI 숏 하한선", 10.0, 90.0, float(CFG.RSI_OVERSOLD), step=1.0, key="settings_rsi_oversold",
                        on_change=sync_p, args=("settings_rsi_oversold", "sb_rsi_oversold,main_rsi_oversold", "RSI_OVERSOLD"))

    st.markdown("---")
    st.markdown('<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.75rem;color:#00e0ff;letter-spacing:0.1em;margin-top:10px;">TELEGRAM NOTIFICATION SETTINGS</p>', unsafe_allow_html=True)
    tel_col1, tel_col2 = st.columns(2)
    with tel_col1:
        st.text_input(
            "🔑 Telegram Bot Token",
            value=getattr(CFG, "TELEGRAM_BOT_TOKEN", ""),
            type="password",
            key="settings_telegram_token",
            on_change=sync_p,
            args=("settings_telegram_token", "settings_telegram_token", "TELEGRAM_BOT_TOKEN"),
            help="텔레그램 BotFather를 통해 생성한 봇 토큰을 입력하세요."
        )
    with tel_col2:
        st.text_input(
            "🆔 Telegram Chat ID",
            value=getattr(CFG, "TELEGRAM_CHAT_ID", ""),
            key="settings_telegram_chat_id",
            on_change=sync_p,
            args=("settings_telegram_chat_id", "settings_telegram_chat_id", "TELEGRAM_CHAT_ID"),
            help="메시지를 수신할 텔레그램 채팅방 ID 혹은 개인 사용자 ID를 입력하세요."
        )
    
    if st.button("🔔 텔레그램 알림 테스트 전송", use_container_width=True):
        token = getattr(CFG, "TELEGRAM_BOT_TOKEN", "")
        chat_id = getattr(CFG, "TELEGRAM_CHAT_ID", "")
        if not token or not chat_id:
            st.error("❌ 텔레그램 토큰과 채팅 ID를 모두 입력해주세요.")
        else:
            from core.alert import send_telegram_alert
            send_telegram_alert("🔔 *[AI QUANTUM]* 텔레그램 알림 테스트 메시지 전송 성공!")
            st.success("✅ 테스트 메시지를 백그라운드로 전송하였습니다. 텔레그램 메신저를 확인하세요.")

    st.markdown("---")
    st.markdown(
        f"""<div style="font-family:'IBM Plex Mono',monospace;font-size:0.92rem;color:#cccccc;line-height:2;">
        손익비: 1 : {CFG.TAKE_PROFIT_PCT / CFG.STOP_LOSS_PCT:.1f} &nbsp;|&nbsp;
        증거금/종목: ${CFG.MARGIN_USDT:.2f} USDT &nbsp;|&nbsp;
        일일 손실 한도: ${CFG.DAILY_LOSS_LIMIT_USDT:.2f} USDT <br>
        RSI 설정: 기간 {CFG.RSI_PERIOD} &nbsp;|&nbsp;
        롱 진입 상한: {CFG.RSI_OVERBOUGHT:.1f} &nbsp;|&nbsp;
        숏 진입 하한: {CFG.RSI_OVERSOLD:.1f}
        </div>""",
        unsafe_allow_html=True,
    )

    st.markdown("---")
    st.markdown(
        '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.7rem;color:#555;letter-spacing:0.1em;">SYSTEM UTILITIES</p>',
        unsafe_allow_html=True,
    )
    
    if st.button("📊  수익률,승률 초기화", use_container_width=True, key="settings_stats_reset",
                 help="이 버튼을 누르면 지금까지 쌓인 누적 수익률, 승률(몇 번 이기고 졌는지), 주문 횟수 같은 모든 성적표가 싹 다 0으로 리셋돼요! 현재 잔고를 새로운 '원금'으로 잡고 처음부터 다시 기록을 시작해요. 한 번 누르면 되돌릴 수 없으니 신중하게!"):
        d_data = engine.get_dashboard_data()
        current_bal = d_data.get("total_balance", 50.0)
        if current_bal <= 0:
            current_bal = 50.0
        positions = d_data.get("positions", [])
        baseline_unrealized = sum(float(p.get("pnl_usdt", 0.0) or 0.0) for p in positions)
        baseline_used_margin = len([p for p in positions if p.get("amount_usdt", 0) > 0.1]) * CFG.MARGIN_USDT
        stats_store.reset_stats(
            current_bal,
            baseline_unrealized_pnl=baseline_unrealized,
            baseline_used_margin=baseline_used_margin,
        )
        if engine and engine.trader:
            engine.trader.daily_pnl_usdt = 0.0
            engine.trader.orders_today = 0
        reset_trade_history()
        st.toast("✅ 누적 수익률, 승률, 주문수 등 모든 통계 데이터가 현재 시간 기준으로 초기화되었습니다.")
        time.sleep(0.5)
        st.rerun()
