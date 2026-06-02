# 🛡️ AI QUANTUM — 소스 관리 및 아키텍처 기술 감사 보고서 (v3.0.8)

본 보고서는 OKX 자동매매 시스템의 소스 관리 상태 및 소프트웨어 아키텍처를 두 가지 관점(① 하네스적 디버깅 기법, ② AI 코딩 토큰 효율성 및 오케스트레이션)에서 분석하고 정량적 평가와 구체적인 개선 대책을 도출한 아키텍처 감사 보고서입니다.

---

## 1. 하네스적 디버깅 기법 (Harness-like Debugging) 감사

이 관점에서는 코드를 수정하거나 새로운 기능을 추가할 때, 시스템에 부작용(Side Effect)을 발생시키지 않고 개발자가 안전하고 부드럽게 시뮬레이션 및 디버깅을 수행할 수 있는 장치들이 얼마나 잘 준비되어 있는지 검증합니다.

### [긍정적 요인 (Strengths)]
1. **정밀한 Mock Exchange 설계 (`core/mock_exchange.py`)**:
   - `MockOKXClient`가 CCXT의 실제 호환 명세(주문 생성, 잔고 조회, 포지션 조회, OHLCV 계산 등)를 완벽하게 모사하고 있습니다.
   - 특히 `set_scenario` 메서드를 통해 `low_balance`, `no_margin`, `max_positions`, `api_error` 등 다양한 예외 상황을 스위칭할 수 있어 카오스 테스트(Chaos Testing) 및 예외 처리 흐름을 디버깅하기에 매우 우수한 하네스 구조를 갖추고 있습니다.
2. **풍부한 테스트 커버리지 및 실행 속도**:
   - 14개 이상의 전용 테스트 파일(`test_risk.py`, `test_liquidation.py`, `test_rotation.py` 등)을 통해 총 123개의 단위/통합 테스트가 13초 내에 완료되는 고속 테스트 피드백 루프가 구축되어 있습니다. 이는 Mock이 네트워크 I/O를 완벽하게 차단하고 있음을 입증합니다.
3. **격리된 비동기 이벤트 루프**:
   - Streamlit의 고유한 Rerun(새로고침) 메커니즘과 비동기 백엔드 엔진을 격리하기 위해, `QuantumEngine`은 백그라운드 스레드에서 별도의 비동기 루프를 생성하여 실행합니다. UI와 백엔드 간의 스레드 충돌을 막아 안전하게 디버깅할 수 있습니다.
4. **Thread-Safe Singleton 패턴**:
   - `QuantumEngine.get_instance()` 메서드에 스레드 락(`threading.Lock()`)이 적용되어 Streamlit 다중 탭 접속이나 세션 리로드 시 중복 엔진 구동을 원천 방어합니다.

### [보완 필요 요인 (Weaknesses)]
- **시뮬레이션 모드(Simulation Mode)의 UI 비노출**:
   - 백그라운드 테스트용 Mock 인프라는 훌륭하지만, 일반 사용자가 실제 UI 상에서 "실거래 가동" 대신 "모의 투자/시뮬레이션 가동"을 토글할 수 있는 실시간 모의 거래 스위치가 존재하지 않습니다. 소스 코드 수정 없이 실시간 UI에서 시뮬레이션 모드로의 전환이 불가능합니다.

### [정량 평가]: **9 / 10** (디버깅 안전성과 테스트 스위트의 품질이 매우 우수함)

---

## 2. AI 코딩 토큰 효율성 및 오케스트레이션 (Orchestration & Token Efficiency) 감사

이 관점에서는 최근 보편화된 AI 에이전트(Gemini, Claude 등) 혹은 바이브 코딩(Vibe Coding)을 이용해 페어 프로그래밍을 진행할 때, 코드 수정 요청 시 AI가 읽어야 할 파일 크기(Context)가 너무 크지 않은지, 그리고 기능별로 모듈화(Separation of Concerns)가 잘 되어 있어 토큰 낭비가 방지되는지 검증합니다.

### [치명적 약점 (Critique: Monolithic Files)]
1. **`app.py` 단일 파일의 거대화 (2,380라인 / 123KB)**:
   - Streamlit 화면을 구성하는 `app.py`는 단일 파일로 모든 탭 화면 레이아웃, 세션 상태 관리, 수익률/승률 누적 통계 연산 및 필터링, 실시간 로그 UI, 차트 생성 로직이 전부 결합해 있습니다.
   - AI 에이전트에게 "차트 색상을 변경해 줘" 혹은 "특정 탭의 버튼 위치를 조정해 줘"라고 가벼운 UI 변경을 요청할 때도 AI는 매번 2,380라인의 컨텍스트를 통째로 읽고 처리해야 합니다. 이는 **엄청난 토큰 소모(회당 3만~4만 토큰 이상)**와 함께 AI가 코드를 병합할 때 라인 일치 에러(Diff Match Failure)를 유발할 확률을 비약적으로 높입니다.
2. **`core/engine.py`에 집중된 책임 과부하 (1,000라인 / 47KB)**:
   - 메인 오케스트레이션 엔진인 `QuantumEngine` 클래스는 전체 흐름 관리뿐만 아니라 다음과 같은 세부 비즈니스 로직을 직접 포함하고 있습니다.
     - 로컬 CSV 거래 이력 누적 동기화 (`_sync_trades_to_csv_async`)
     - 일별 PnL 역산 복원 (`_reconcile_daily_pnl_async`)
     - 포지션 회전 및 정체 포지션 로테이션 감시 (`_run_position_rotation_check_async`)
     - 트레일링 스톱 고점 갱신 및 트리거 감시 (`_run_trailing_stop_check_async`)
   - 이로 인해 핵심 제어 루프와 구체적인 수학적 계산 및 파일 쓰기가 섞여 있어, AI 에이전트가 트레일링 스톱 계산 로직을 하나 고치기 위해 1,000라인이 넘는 중앙 통제 엔진의 거대한 소스를 뜯어봐야 하는 비효율성을 가집니다.

### [아키텍처 결합도 분석]
- **강한 아키텍처적 결합(Tight Coupling)**:
  - 엔진(`engine.py`)과 트레이더(`trader.py`) 간에 상태를 업데이트하고 보존하는 로직(`save_engine_states`, `save_active_positions` 등)이 나누어져 있어, v3.0.7 상태 보존 구현 시 인메모리 순환 참조를 피하기 위해 메서드 내부 로컬 임포트(`import core.engine ...`)를 수행해야만 했습니다. 

### [정량 평가]: **4 / 10** (파일 거대화와 결합도로 인해 AI 코딩 효율이 매우 낮고 병합 리스크가 큼)

---

## 3. 소스 관리 및 아키텍처 개선을 위한 구체적 대책

AI 코딩 시 토큰을 최소화하고, 버그 전파율을 0%에 수렴시키기 위해 즉시 적용 가능한 **3대 아키텍처 리팩토링 로드맵**을 제시합니다.

```mermaid
graph TD
    A[Monolithic app.py] -->|UI 모듈 분할| B(app.py - Entrypoint)
    B --> C[ui/dashboard_tab.py]
    B --> D[ui/scanner_tab.py]
    B --> E[ui/history_tab.py]
    B --> F[ui/settings_tab.py]
    B --> G[ui/chart_helper.py]

    H[Monolithic engine.py] -->|비즈니스 로직 분리| I(QuantumEngine - Loop/Orchestration)
    I --> J[core/trailing_stop_manager.py]
    I --> K[core/pnl_reconciler.py]
    I --> L[core/rotation_manager.py]
```

### 대책 ①: Streamlit UI 레이아웃의 마이크로 모듈화 (app.py 구조 분해)
* **목표**: `app.py`를 200라인 이내로 축소하여 UI 변경 요청 시 토큰 사용량을 90% 이상 절감.
* **구체적 방안**:
  1. `ui/` 폴더를 생성하고 각 탭을 파일로 분할합니다:
     - `ui/dashboard_tab.py` (대시보드 메트릭 카드 및 포지션 목록 렌더링)
     - `ui/scanner_tab.py` (실시간 전종목 스캔 결과 테이블)
     - `ui/history_tab.py` (매매 이력 필터링 및 리스트)
     - `ui/settings_tab.py` (설정 변경 컴포넌트)
     - `ui/chart_helper.py` (수익률 차트 및 꺾은선 추이 그래프 Plotly 생성 로직 분리)
  2. 메인 `app.py`는 `st.set_page_config`와 로그인 보안 화면, 사이드바 레이아웃 및 탭 라우팅 제어만을 전담하도록 극도로 슬림화합니다.

### 대책 ②: 중앙 통제 엔진과 전담 매니저 분리 (engine.py 리팩토링)
* **목표**: `QuantumEngine`은 전체 생명주기와 비동기 루프만 관리하고, 상세 계산과 처리는 개별 매니저로 델리게이션(위임)하여 응집도를 높이고 토큰을 절약합니다.
* **구체적 방안**:
  1. **`core/trailing_stop_manager.py` 신설**:
     - `_run_trailing_stop_check_async` 로직 전체와 `_trailing_highs`/`_trailing_lows` 컬렉션을 독립적으로 관리하는 매니저 클래스를 신설합니다.
  2. **`core/pnl_reconciler.py` 신설**:
     - CSV 동기화 및 당일 PnL 역산 복원 로직(`_sync_trades_to_csv_async`, `_reconcile_daily_pnl_async`)을 하나의 복원기 클래스로 분리합니다.
  3. **`core/rotation_manager.py` 신설**:
     - 로테이션 강제청산 판정 및 쿨다운 관리 함수를 분리합니다.
  * *결과*: `core/engine.py`는 약 250라인 내외의 초간결 Orchestrator로 탈바꿈하며, AI와 트레일링 스톱 로직을 수정할 때는 오직 100라인 남짓한 `trailing_stop_manager.py`만 열어 작업하므로 토큰 사용량과 버그 전파 가능성이 극소화됩니다.

### 대책 ③: 설정 기반 시뮬레이션 모드 동적 지원 (하네스성 보완)
* **목표**: 소스코드 수정 없이도 UI 및 사이드바에서 실거래 모드와 시뮬레이션 모드를 동적으로 스위칭할 수 있는 샌드박스 제공.
* **구체적 방안**:
  1. `config.json`에 `USE_SIMULATION_MODE: bool` 필드를 추가합니다.
  2. `QuantumEngine._initialize_async` 시 `CFG.USE_SIMULATION_MODE`가 `True`이면 `OKXClient` 대신 `MockOKXClient`를 인스턴스화하여 바인딩하도록 분기합니다.
  3. 사이드바에 **"🤖 시뮬레이션(모의투자) 모드"** 토글을 추가하여 실시간으로 Mock 환경과 실거래 환경을 스위칭하고 테스트할 수 있게 합니다.
