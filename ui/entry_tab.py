"""
AI QUANTUM — Position Entry Guide Tab View Component
"""
import streamlit as st

def render_entry_guide():
    st.markdown(
        '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:0.9rem;color:#cccccc;letter-spacing:0.1em;">AI QUANTUM MULTI-STRATEGY GUIDE</p>',
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div style="background:#0c0c0c; border:1px solid #262626; padding:20px; border-radius:8px; margin-bottom:20px;">
            <h4 style="font-family:'JetBrains Mono'; color:#00e0ff; margin-top:0; margin-bottom:15px; font-size:1.1rem; letter-spacing:0.05em;">🧠 시장 국면(Regime) 자동 판별 알고리즘</h4>
            <p style="font-size:0.9rem; color:#cccccc; line-height:1.6; margin:0;">
            AI 봇은 ADX 지표와 EMA 200 이격도를 실시간 분석하여 현재 시장이 추세장인지 횡보장인지 스스로 판별합니다.<br>
            그 후, 시장 성격에 가장 잘 맞는 <b>최적의 무기(전략)</b>를 꺼내들고 수익을 사냥합니다.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("### ⚡ 전략 1-A. 상승장 돌파 추세매매 (Bullish Breakout)")
    st.markdown("**(적용 국면: 📈 상승장)** - 에너지가 압축되었다가 터지는 스퀴즈 상승 돌파를 포착하여 큰 수익을 노립니다.")
    
    st.markdown("**🟢 LONG 포지션 진입 조건**")
    st.markdown("- **스퀴즈 해제:** 볼린저 밴드가 켈트너 채널 밖으로 팽창 (신호등 초록색)")
    st.markdown("- **모멘텀:** TTM 모멘텀 선형회귀 값이 영선(0) 위로 상승")
    st.markdown("- **추세 가드:** 가격이 🛡️ **EMA 200 선 위**에 위치 (상승 추세 필수)")
    st.markdown("- **안전 장치:** RSI가 60 미만일 때 진입 (고점 추격매수 방지)")
    st.markdown("- **📈 거래량 급증:** 상승장 특성에 맞춰 평균 거래량의 **1.5배** 이상 폭발 시에만 진입")

    st.markdown("<br>", unsafe_allow_html=True)

    st.markdown("### ⚡ 전략 1-B. 하락장 돌파 추세매매 (Bearish Breakdown)")
    st.markdown("**(적용 국면: 📉 하락장)** - 에너지가 붕괴하며 발생하는 스퀴즈 하락 돌파를 포착하여 공매도 수익을 노립니다.")
    
    st.markdown("**🔴 SHORT 포지션 진입 조건**")
    st.markdown("- **스퀴즈 해제:** 볼린저 밴드가 켈트너 채널 밖으로 팽창 (신호등 초록색)")
    st.markdown("- **모멘텀:** TTM 모멘텀 선형회귀 값이 영선(0) 아래로 하락")
    st.markdown("- **추세 가드:** 가격이 🛡️ **EMA 200 선 아래**에 위치 (하락 추세 필수)")
    st.markdown("- **안전 장치:** RSI가 40 초과일 때 진입 (저점 추격매도 방지)")
    st.markdown("- **📉 거래량 비대칭:** 하락장 특성(Bleeding)에 맞춰 평균 거래량의 **0.8배**만 되어도 진입 허용")

    st.markdown("---")

    st.markdown("### 🔄 전략 2. 역추세 단타 (Mean Reversion Strategy)")
    st.markdown("**(적용 국면: ↔️ 횡보장)** - 박스권 장세에서 가격이 볼린저밴드 하단이나 상단에 닿았을 때 반등/반락을 노리는 스캘핑 전략입니다.")
    
    c3, c4 = st.columns(2)
    with c3:
        st.markdown("**🟢 LONG 포지션 진입 조건**")
        st.markdown("- **과매도 상태:** 가격이 볼린저밴드 하단을 뚫고 하락 (침체 상태)")
        st.markdown("- **반등 포착:** RSI 수치가 35 미만에서 반등 기미를 보일 때 진입")
        st.markdown("- **청산 방식:** 트레일링 스탑을 무시하고 짧은 고정 익절(1%)로 빠르게 수익 실현")

    with c4:
        st.markdown("**🔴 SHORT 포지션 진입 조건**")
        st.markdown("- **과매수 상태:** 가격이 볼린저밴드 상단을 뚫고 상승 (과열 상태)")
        st.markdown("- **반락 포착:** RSI 수치가 65 초과에서 반락 기미를 보일 때 진입")
        st.markdown("- **청산 방식:** 트레일링 스탑을 무시하고 짧은 고정 익절(1%)로 빠르게 수익 실현")
