"""
AI QUANTUM — Trade History Tab View Component
"""
import streamlit as st
import pandas as pd
from datetime import datetime
from collections import defaultdict
from core.engine import QuantumEngine
from core.history_helper import load_local_trade_history, aggregate_and_pair_trades
import core.stats as stats_store

def render_history(engine: QuantumEngine):
    _st = stats_store.load_stats()
    perf_start_str = _st.get("perf_start_time", "2026-05-27 22:06:00")
    try:
        since_recent = datetime.strptime(perf_start_str, "%Y-%m-%d %H:%M:%S")
    except Exception:
        since_recent = datetime(2026, 5, 27, 22, 6, 0)
    
    since_origin = datetime(2026, 5, 27, 22, 6, 0)

    # 실제 보유 중인 포지션 세트 추출
    active_positions_set = None
    live_pos = []
    if st.session_state.api_connected and engine.is_ready:
        try:
            dash = engine.get_dashboard_data()
            live_pos = dash.get("positions", [])
            active_positions_set = {
                (p["symbol"], p["side"].upper())
                for p in live_pos if abs(p.get("size", 0)) > 0
            }
        except Exception:
            pass

    # 로컬 CSV 이력 로드 및 진입/청산 페어링 (API 미연결 시에도 로컬 이력 항시 조회 허용)
    raw_trades = load_local_trade_history()
    paired_history = aggregate_and_pair_trades(raw_trades, active_positions_set=active_positions_set)

    st.markdown("<div style='margin-bottom: 15px;'>", unsafe_allow_html=True)
    view_mode = st.radio(
        "📅 조회 기간 선택",
        ["최근 초기화 이후 데이터 보기", "5/27 이후 전체 매매 이력 보기"],
        horizontal=True
    )
    st.markdown("</div>", unsafe_allow_html=True)

    if view_mode == "최근 초기화 이후 데이터 보기":
        since_cutoff = since_recent
    else:
        since_cutoff = since_origin

    # SINCE 기준 이후 이력만 표시
    paired_history = [
        x for x in paired_history
        if (
            (x.get("entry_time") is not None and x.get("entry_time") >= since_cutoff)
            or (x.get("exit_time") is not None and x.get("exit_time") >= since_cutoff)
        )
    ]

    # 실제 거래소 보유 포지션은 이력에서도 반드시 "보유 중"으로 노출되도록 정합화
    live_hold_keys = set()
    for p in live_pos:
        try:
            sz = float(p.get("size", 0) or 0.0)
        except Exception:
            sz = 0.0
        if abs(sz) <= 0:
            continue
        direction = f"{str(p.get('side', '')).upper()}"
        live_hold_keys.add((p.get("symbol"), direction))

    for row in paired_history:
        if row.get("exit_time") is not None:
            continue
        row_dir = str(row.get("direction", ""))
        norm_dir = "LONG" if "LONG" in row_dir else ("SHORT" if "SHORT" in row_dir else "")
        if (row.get("symbol"), norm_dir) in live_hold_keys:
            row["status"] = "보유 중"

    # CSV 매칭 누락으로 보유행이 없을 때를 대비해, 실보유 포지션을 이력에 보강
    existing_hold_keys = set()
    for row in paired_history:
        if row.get("status") != "보유 중":
            continue
        row_dir = str(row.get("direction", ""))
        norm_dir = "LONG" if "LONG" in row_dir else ("SHORT" if "SHORT" in row_dir else "")
        existing_hold_keys.add((row.get("symbol"), norm_dir))

    now_ts = datetime.now()
    for p in live_pos:
        try:
            sz = float(p.get("size", 0) or 0.0)
        except Exception:
            sz = 0.0
        if abs(sz) <= 0:
            continue
        norm_dir = str(p.get("side", "")).upper()
        hold_key = (p.get("symbol"), norm_dir)
        if hold_key in existing_hold_keys:
            continue
        paired_history.append({
            "entry_time": now_ts,
            "exit_time": None,
            "symbol": p.get("symbol"),
            "direction": "🟢 LONG" if norm_dir == "LONG" else "🔴 SHORT",
            "entry_price": float(p.get("entry_price", 0) or 0) if p.get("entry_price") is not None else None,
            "exit_price": None,
            "amount": abs(sz),
            "pnl_usdt": None,
            "pnl_pct": None,
            "exit_type": "",
            "status": "보유 중",
        })

    # 동적 종목 및 상태 필터 리스트 구성
    history_symbols = sorted(list(set([x["symbol"] for x in paired_history])))
    history_statuses = sorted(list(set([x.get("status", "") for x in paired_history])))
    # '전체 보기' 버튼이 되돌릴 전체 상태 목록
    all_statuses = history_statuses.copy()
    # 디폴트로 노출할 상태는 '보유 중', '청산 완료' 두 가지뿐.
    # 나머지(진입유실, 미기록 등)는 사용자가 직접 선택할 때만 표시한다.
    preferred_statuses = [s for s in ["보유 중", "청산 완료", "청산 완료 (진입유실)"] if s in history_statuses]
    default_statuses = preferred_statuses or all_statuses

    # 필터 상태 안정화 (렌더마다 위젯 상태 강제 초기화 금지)
    symbol_options = ["전체"] + history_symbols
    if "hist_sym_state" not in st.session_state:
        st.session_state.hist_sym_state = "전체"
    if "hist_status_state" not in st.session_state:
        st.session_state.hist_status_state = default_statuses

    if st.session_state.hist_sym_state not in symbol_options:
        st.session_state.hist_sym_state = "전체"
    st.session_state.hist_status_state = [
        s for s in st.session_state.hist_status_state if s in history_statuses
    ] or default_statuses

    current_hist_sym = st.session_state.hist_sym_state
    current_hist_statuses = st.session_state.hist_status_state

    h1, h1_2, h2, h3 = st.columns([1.35, 1.35, 1.0, 0.9])
    with h1:
        def notify_hist_sym():
            st.toast(f"📁 종목 필터가 변경되었습니다: {hist_symbol}")
        hist_symbol = st.selectbox(
            "📁 종목 필터 선택",
            symbol_options,
            index=max(0, symbol_options.index(current_hist_sym)),
            key="hist_sym_widget",
            on_change=notify_hist_sym,
        )
        st.session_state.hist_sym_state = hist_symbol
    with h1_2:
        def notify_hist_status():
            st.toast(f"🏷️ 상태 필터가 변경되었습니다")
        hist_statuses = st.multiselect(
            "🏷️ 상태 필터 선택",
            options=history_statuses,
            default=current_hist_statuses,
            key="hist_status_widget",
            on_change=notify_hist_status,
        )
        st.session_state.hist_status_state = hist_statuses
    with h2:
        sync_disabled = not st.session_state.api_connected or not engine.is_ready
        help_msg = "실시간 거래소 이력을 반영하려면 사이드바에서 API를 연결하세요." if sync_disabled else "거래소에서 최근 1000개 체결 이력을 받아와 로컬 CSV로 동기화합니다."
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("🔄  이력 새로고침", use_container_width=True, disabled=sync_disabled, help=help_msg):
            try:
                engine.sync_trades_to_csv()
            except Exception:
                pass
            st.rerun()
    with h3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("🧹 전체 보기", use_container_width=True, help="종목/상태 필터를 전체로 초기화합니다."):
            st.session_state.hist_sym_state = "전체"
            st.session_state.hist_status_state = all_statuses
            st.session_state.pop("hist_sym_widget", None)
            st.session_state.pop("hist_status_widget", None)
            st.rerun()

    st.caption(f"조회 기준: SINCE {since_cutoff.strftime('%Y-%m-%d %H:%M:%S')} 이후 전체 이력")

    # 필터링 적용
    if hist_symbol != "전체":
        paired_history = [x for x in paired_history if x["symbol"] == hist_symbol]

    # 대시보드의 주문 건수(0수익 제외)와 동일하게 맞추기 위해 수익/손실이 0인 청산 건 제외
    temp_history = []
    for x in paired_history:
        if x.get("status", "").startswith("청산"):
            if abs(float(x.get("pnl_usdt", 0.0) or 0.0)) > 0.000001:
                temp_history.append(x)
        else:
            temp_history.append(x)
    paired_history = temp_history
    
    paired_history = [x for x in paired_history if x.get("status", "") in hist_statuses]

    # 동일 진입건의 분할 청산은 1행으로 통합 표시
    closed_groups = defaultdict(list)
    kept_rows = []
    for row in paired_history:
        if row.get("status") == "청산 완료" and row.get("entry_time") is not None:
            closed_key = (
                row.get("symbol"),
                row.get("direction"),
                row.get("entry_time"),
                float(row.get("entry_price") or 0.0),
            )
            closed_groups[closed_key].append(row)
        else:
            kept_rows.append(row)

    merged_closed = []
    for (sym, direction, entry_time, entry_price), rows in closed_groups.items():
        total_amount = sum(float(r.get("amount") or 0.0) for r in rows)
        total_pnl = sum(float(r.get("pnl_usdt") or 0.0) for r in rows)
        weighted_exit = sum(float(r.get("exit_price") or 0.0) * float(r.get("amount") or 0.0) for r in rows)
        weighted_pct = sum(float(r.get("pnl_pct") or 0.0) * float(r.get("amount") or 0.0) for r in rows)
        merged_closed.append({
            "entry_time": entry_time,
            "exit_time": max((r.get("exit_time") for r in rows if r.get("exit_time") is not None), default=None),
            "symbol": sym,
            "direction": direction,
            "entry_price": entry_price if entry_price > 0 else None,
            "exit_price": (weighted_exit / total_amount) if total_amount > 0 else None,
            "amount": total_amount,
            "pnl_usdt": total_pnl,
            "pnl_pct": (weighted_pct / total_amount) if total_amount > 0 else None,
            "exit_type": (
                "T/S" if any(str(r.get("exit_type", "")).strip() == "T/S" for r in rows)
                else ("ATR" if any(str(r.get("exit_type", "")).strip() == "ATR" for r in rows) else "SL/TP")
            ),
            "status": "청산 완료",
        })

    paired_history = kept_rows + merged_closed

    # 동일 심볼/포지션의 '보유 중' 잔량은 1행으로 통합 표시
    hold_groups = defaultdict(list)
    non_holds = []
    for row in paired_history:
        if row.get("status") == "보유 중":
            hold_groups[(row.get("symbol"), row.get("direction"))].append(row)
        else:
            non_holds.append(row)

    merged_holds = []
    for (sym, direction), rows in hold_groups.items():
        total_amount = sum(float(r.get("amount") or 0.0) for r in rows)
        weighted_cost = sum(float(r.get("entry_price") or 0.0) * float(r.get("amount") or 0.0) for r in rows)
        merged_holds.append({
            "entry_time": min((r.get("entry_time") for r in rows if r.get("entry_time") is not None), default=None),
            "exit_time": None,
            "symbol": sym,
            "direction": direction,
            "entry_price": (weighted_cost / total_amount) if total_amount > 0 else None,
            "exit_price": None,
            "amount": total_amount,
            "pnl_usdt": None,
            "pnl_pct": None,
            "exit_type": "",
            "status": "보유 중",
        })

    paired_history = non_holds + merged_holds

    if paired_history:
        df_hist = pd.DataFrame(paired_history)
        
        # 시간 형식 변환 및 예외 처리
        df_hist["entry_time"] = df_hist["entry_time"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) else "-")
        df_hist["exit_time"] = df_hist["exit_time"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) else "-")
        
        # 컬럼 재구성 및 한글화
        df_hist = df_hist[[
            "entry_time", "exit_time", "symbol", "direction", 
            "entry_price", "exit_price", "amount", "pnl_usdt", "pnl_pct", "exit_type", "status"
        ]]
        df_hist.columns = [
            "진입시각", "청산시각", "종목", "포지션", 
            "진입가", "청산가", "수량", "손익 (USDT)", "수익률 (%)", "청산유형", "상태"
        ]

        def style_history(row):
            styles = [''] * len(row)
            status = row["상태"]
            pnl_val = row["손익 (USDT)"]
            
            if status == "보유 중":
                for i in range(len(styles)):
                    styles[i] = 'color: #ffcc00; font-weight: bold;'
            else:
                if pd.notnull(pnl_val):
                    color = '#ef4444' if pnl_val >= 0 else '#3b82f6'
                    styles[7] = f'color: {color}; font-weight: bold;'
                    styles[8] = f'color: {color}; font-weight: bold;'
            return styles

        st.dataframe(
            df_hist.style.apply(style_history, axis=1).format({
                "진입가": lambda x: f"{x:,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
                "청산가": lambda x: f"{x:,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
                "수량": "{:,.4f}",
                "손익 (USDT)": lambda x: f"{x:+,.4f}" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
                "수익률 (%)": lambda x: f"{x:+,.2f}%" if pd.notnull(x) and isinstance(x, (int, float)) else "-",
                "청산유형": lambda x: str(x) if pd.notnull(x) else ""
            }),
            use_container_width=True,
            hide_index=True,
            height=550
        )
    else:
        if engine.trader:
            logs = engine.get_trader_logs()
            if logs:
                df_engine = pd.DataFrame(logs)
                df_engine["timestamp"] = df_engine["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
                st.dataframe(df_engine, use_container_width=True, hide_index=True)
            else:
                st.markdown(
                    '<p style="color:#555;font-family:\'IBM Plex Mono\',monospace;">거래 이력 없음</p>',
                    unsafe_allow_html=True,
                )
