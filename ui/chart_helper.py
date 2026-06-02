"""
AI QUANTUM — Plotly Performance Chart Helper
"""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta
import core.stats as stats_store
from core.history_helper import load_local_trade_history, aggregate_and_pair_trades

def draw_performance_chart(engine, now_kst, perf_start_dt, daily_avg_roi):
    st.markdown("---")
    st.markdown('<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;color:#cccccc;letter-spacing:0.1em;">📈 PERFORMANCE CHART (구간별 순수 수익률)</p>', unsafe_allow_html=True)
    
    _st = stats_store.load_stats()
    chart_seed_money = _st.get("seed_money", 50.0)

    # ── 시간 단위 및 조회 기간 선택 드롭다운 ──────────────────
    tf_options_map = {
        "1분": "1min",
        "5분": "5min",
        "15분": "15min",
        "1시간": "1h",
        "4시간": "4h",
        "1일": "1d"
    }
    
    lookback_options_map = {
        "전체": None,
        "1시간": timedelta(hours=1),
        "12시간": timedelta(hours=12),
        "24시간": timedelta(hours=24),
        "3일": timedelta(days=3),
        "일주일": timedelta(days=7),
        "한달": timedelta(days=30),
        "3개월": timedelta(days=90),
        "6개월": timedelta(days=180),
        "1년": timedelta(days=365),
        "3년": timedelta(days=3 * 365),
        "5년": timedelta(days=5 * 365)
    }
    
    col_sel1, col_sel2, _ = st.columns([2, 2, 8])
    with col_sel1:
        selected_tf_label = st.selectbox("시간 단위 선택", list(tf_options_map.keys()), index=3)
    with col_sel2:
        selected_lookback_label = st.selectbox("조회 기간 선택", list(lookback_options_map.keys()), index=0)
        
    selected_tf = tf_options_map[selected_tf_label]
    lookback_delta = lookback_options_map[selected_lookback_label]
    
    now_kst_naive = now_kst.replace(tzinfo=None)
    if lookback_delta:
        lookback_start_dt = now_kst_naive - lookback_delta
        if lookback_start_dt < perf_start_dt:
            lookback_start_dt = perf_start_dt
    else:
        lookback_start_dt = perf_start_dt

    # 매매 이력 불러와서 청산 거래만 필터링
    raw_trades = load_local_trade_history()
    paired_trades = aggregate_and_pair_trades(raw_trades)
    
    chart_data = []
    for p in paired_trades:
        if str(p.get("status", "")).startswith("청산 완료"):
            exit_t = p.get("exit_time")
            if exit_t:
                # tz-naive 변환 후 필터링
                exit_t_naive = pd.to_datetime(exit_t).replace(tzinfo=None)
                if exit_t_naive >= lookback_start_dt:
                    chart_data.append({
                        "time": exit_t_naive,
                        "pnl_usdt": float(p.get("pnl_usdt", 0.0))
                    })
    
    if len(chart_data) == 0:
        st.info("선택한 조회 기간 내 청산 매매 내역이 없습니다.")
    else:
        df_chart = pd.DataFrame(chart_data)
        df_chart.sort_values("time", inplace=True)
        df_chart.set_index("time", inplace=True)
        
        # 선택된 기간으로 리샘플링
        df_resampled = df_chart.resample(selected_tf).sum()
        
        # 각 구간별 독립 수익률(bin_roi_pct) 계산
        df_resampled["bin_roi_pct"] = (df_resampled["pnl_usdt"] / chart_seed_money) * 100
        
        # 누적합(cumsum) 계산
        df_resampled["cumulative_pnl"] = df_resampled["pnl_usdt"].cumsum()
        df_resampled["roi_pct"] = (df_resampled["cumulative_pnl"] / chart_seed_money) * 100
        
        # 시작점(0%) 행을 앞에 추가
        df_plot = df_resampled.reset_index()
        start_row = pd.DataFrame({
            "time": [lookback_start_dt],
            "pnl_usdt": [0.0],
            "bin_roi_pct": [0.0],
            "cumulative_pnl": [0.0],
            "roi_pct": [0.0]
        })
        df_plot = pd.concat([start_row, df_plot], ignore_index=True)
        
        # ★ 상단 '일 평균 수익률' 메트릭 수치와 100% 일치시키기 위해 현재 시점 데이터를 마지막에 연장 추가 ★
        final_filtered_roi = df_resampled["roi_pct"].iloc[-1] if not df_resampled.empty else 0.0
        final_filtered_pnl = df_resampled["cumulative_pnl"].iloc[-1] if not df_resampled.empty else 0.0
        current_row = pd.DataFrame({
            "time": [now_kst],
            "pnl_usdt": [0.0],
            "bin_roi_pct": [0.0],
            "cumulative_pnl": [final_filtered_pnl],
            "roi_pct": [final_filtered_roi]
        })
        df_plot = pd.concat([df_plot, current_row], ignore_index=True)
        
        # ── 일 평균 수익률(Daily Avg ROI) 변환 ──
        def calc_daily_avg(row):
            elapsed_sec = (row["time"] - lookback_start_dt).total_seconds()
            days = max(elapsed_sec / 86400.0, 1.0)
            return row["roi_pct"] / days
        
        df_plot["daily_avg_roi"] = df_plot.apply(calc_daily_avg, axis=1)
        
        # ── 색상 결정 로직 (각 막대별 수익/손실 기준) ──
        final_roi = df_plot["daily_avg_roi"].iloc[-1]
        bar_colors = ["#ef4444" if val >= 0 else "#3b82f6" for val in df_plot["bin_roi_pct"]]
        
        # 막대그래프 그리기 (각 구간별 순수 수익률 표기)
        fig = go.Figure(data=[go.Bar(
            x=df_plot["time"],
            y=df_plot["bin_roi_pct"],
            marker_color=bar_colors,
            name="구간 수익률",
            hovertemplate="시간: %{x}<br>구간 수익률: %{y:.2f}%<extra></extra>"
        )])
        
        # 일 평균 수익률 추이 꺾은선 추가
        fig.add_trace(go.Scatter(
            x=df_plot["time"],
            y=df_plot["daily_avg_roi"],
            mode="lines+markers",
            name="일 평균 추이",
            line=dict(color="#ffffff", width=2, shape="spline"),
            marker=dict(color="#ffffff", size=4),
            hovertemplate="시간: %{x}<br>당시 일 평균: %{y:.2f}%<extra></extra>"
        ))
        
        fig.update_layout(
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=0, r=0, t=20, b=0),
            height=350,
            xaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.05)", title=""),
            yaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.05)", tickformat=".2f", ticksuffix="%"),
            font=dict(family="JetBrains Mono", size=11, color="#cccccc"),
            hoverlabel=dict(font_size=15, font_family="JetBrains Mono"),
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1
            )
        )
        
        # 0% 기준선 추가
        fig.add_hline(y=0, line_dash="dash", line_color="rgba(255,255,255,0.2)")
        
        # 현재 일 평균 수익률 기준선 추가 (노란색 점선)
        fig.add_hline(
            y=daily_avg_roi, 
            line_dash="dot", 
            line_color="#eab308",
            annotation_text=f"일 평균 수익률: {daily_avg_roi:.2f}%", 
            annotation_position="top right",
            annotation_font=dict(color="#eab308", size=11, family="JetBrains Mono")
        )
        
        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
