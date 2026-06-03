# Version History

## v1.4.32
Date: 2026-06-03

### 변경 내용
* GitHub 저장소 변경 (neonabee001-coder/bnc) 및 푸시

### 수정 파일
* ver.md

### 비고
* Streamlit 신규 계정/저장소 배포 준비 완료

## v1.4.31
Date: 2026-06-03

### 변경 내용
* GitHub 저장소(bnc) 업로드 및 Streamlit 배포 환경을 위한 .gitignore 추가 및 원격 저장소 푸시

### 수정 파일
* .gitignore

### 비고
* GitHub 푸시 완료

## v1.4.30
Date: 2026-06-03

### 변경 내용
* 미니 차트의 진입 가격을 나타내는 가로선(노란 점선)의 투명도를 1.0으로 상향하고 깜빡임(Blink) 애니메이션 효과 적용

### 수정 파일
* ui/dashboard_tab.py

### 비고
* 사용자 UI 직관성 강화 요청 반영


## v1.4.29
Date: 2026-06-03

### 변경 내용
* 미니 차트의 진입 가격을 나타내는 가로선(노란 점선)을 뚜렷하게(투명도 0.8) 복구

### 수정 파일
* ui/dashboard_tab.py

### 비고
* 사용자 가시성 개선 요청 반영


## v1.4.28
Date: 2026-06-03

### 변경 내용
* 대시보드 미니 차트 진입 시점 표기 UI 개선 (기존 가로선에서 빨간 역삼각형 및 세로 점선으로 변경)

### 수정 파일
* ui/dashboard_tab.py

### 비고
* 사용자 요청 UI 커스텀 반영


## v1.4.27
Date: 2026-06-03

### 변경 내용
* 스퀴즈 돌파 조건 완화를 위해 `SQUEEZE_LOOKBACK`을 8에서 12로 상향 (신호 발생 빈도 증가)

### 수정 파일
* core/config.py

---

## v1.4.23
Date: 2026-06-03

### 변경 내용
* 매매 이력 테이블에서 수익률 0.0 무의미 건 필터링 시 잘못된 키값('profit' 대신 'pnl_usdt') 참조로 인해 테이블 이력 전체가 미노출되는 버그 수정

### 수정 파일
* ui/history_tab.py

### 비고
* 대시보드의 주문 건수(5건)와 매매 이력 테이블의 표시 건수(5건)가 100% 동일하게 일치하도록 정밀 검증 및 조치 완료


## v1.4.25
Date: 2026-06-03

### 변경 내용
* 대시보드 당일 주문 건수(수익/손실 > 0인 건만 집계)와 완벽히 일치하도록, 매매 이력 테이블에서도 수익금이 정확히 0인 무의미한 청산 주문(잔여 포지션 정리 등)을 숨기도록 개선

### 수정 파일
* ui/history_tab.py

### 비고
* 사용자가 분할 청산 파편으로 오해하던 0.0 수익금 주문들을 필터링하여 사용자 혼선 방지


## v1.4.24
Date: 2026-06-03

### 변경 내용
* 대시보드 당일 주문(청산) 건수와 매매 이력 테이블 노출 건수가 불일치하는 현상 해결 (진입 기록이 유실된 청산건을 테이블 기본 노출 대상으로 포함)
* 8501_bnc 및 8601_mxc 포트에도 매매 이력 '최근 초기화 이후 데이터 보기' 토글 스위치 일괄 적용

### 수정 파일
* ui/history_tab.py

### 비고
* UI 노출 필터(default_statuses) 조정 및 토글 기능 포팅 완료


## v1.4.23
Date: 2026-06-03

### 변경 내용
* Binance API 연동 시 PnL 및 reduceOnly 값이 명확하지 않은 청산 내역이 '진입'으로 잘못 기록되던 버그 수정 (positionSide 및 side 대조 방식 추가)
* 분할 청산(Partial Fills) 발생 시 여러 건으로 나뉘어 로깅되던 현상을 단일 건으로 묶도록 `engine.py` 로직 개선

### 수정 파일
* core/exchange.py
* core/engine.py

### 비고
* pnl_reconciler 실행 및 매매 이력(CSV) 정합성 복원 완료

## v1.4.21
Date: 2026-06-03

### 변경 내용
* 이전 분할 청산 로직 패치 적용 시 발생한 들여쓰기 오류(IndentationError) 수정

### 수정 파일
* core/engine.py

### 비고
* 문법 검사(Syntax Check) 통과

## v1.4.22

Date: 2026-06-03

### 변경 내용
* 포지션 진입 불가 현상 해소를 위한 조건 필터 유연화
* Breakout 전략의 ADX(25->20) 및 요구 강도 점수 완화 (100->85)
* Mean Reversion 역추세 타점 RSI 기준 완화 (35/65 -> 40/60)

### 수정 파일
* core/config.py
* core/strategy.py
* core/trader.py

---

## v1.4.20
Date: 2026-06-03

### 변경 내용
* 익절/손절 청산 시 로컬 원장(CSV) 누락 방지를 위한 API 1.5초 대기 및 분할 체결 정밀 합산 로직 완벽 이식 (8401_okx와 동일 구조)
* margin_est 계산 및 분할 체결별 csv_log 개별 기록 후 총합산 로직 적용

### 수정 파일
* core/engine.py

### 비고
* 백테스트 완료, PnL 누락 버그 근본 해결

# 🚀 AI QUANTUM - Version History

## v1.4.20
Date: 2026-06-03

### 변경 내용
* 포지션 진입 시 TP/SL(익절/손절) 보호 주문 동시 등록(순차적 처리) 중 실패할 경우 즉시 포지션을 강제 청산(Rollback)하도록 Fail-safe 로직 강화
* 바이낸스 API 화이트리스트 문제 회피를 위한 로컬-서버 IP 관련 안내 추가

### 수정 파일
* core/exchange.py

### 비고
* 무방비 포지션 노출 방지(원자적 처리 대안)

## v1.4.19
Date: 2026-06-03

### 변경 내용
* 익절/손절 다중 분할 체결 시 매매 이력 누락 방지를 위해 청산 감지 API 딜레이(1.5초) 대기 및 부분 체결 합산 로직 추가

### 수정 파일
* core/engine.py

### 비고
* 8401_okx 패치(v3.1.54)와 동일한 다중 체결 합산 처리 적용

## v1.4.18
Date: 2026-06-03

### 변경 내용
* 대시보드 웹 UI에서 API 연결 성공 시, 입력받은 키를 `.env` 파일에 자동 저장하는 로직 추가

### 수정 파일
* app.py

### 비고
* 디버깅 시 키 만료/없음 오류 방지 목적

## v1.4.18
Date: 2026-06-03

### 변경 내용
* 대시보드 UI '사용 중 증거금' 계산식 버그 수정
  * 복리 모드(USE_AUTO_COMPOUND)가 켜져 있을 때 총잔고 비례 증거금이 표기되도록 수정

### 수정 파일
* ui/dashboard_tab.py

### 비고
* 단순 화면 출력용 계산 오류 수정 (8401_okx와 동일 방식)


## v1.4.17
Date: 2026-06-03

### 변경 내용
* 8401(OKX) 매매 설정 파라미터와 100% 동기화 처리 (config.json)

### 수정 파일
* config.json

### 비고
* 코어 로직 보존 및 설정 동기화 완료

## v1.4.16
Date: 2026-06-03

### 변경 내용
* 손절 거래 내역 누락 버그 픽스 (PnL Reconciler NameError 해결)
* 실시간 청산 감지 시 거래 이력 조회 리미트 상향 (5 -> 20)

### 수정 파일
* core/engine.py

### 비고
* 8401_okx 동일 버그 패치 반영

## v1.4.15
Date: 2026-06-03

### 변경 내용
* 대시보드 웹 UI에서 Binance API 연결 성공 시, 입력받은 키를 `.env` 파일에 자동 저장하는 로직 추가
* 기존 `.env`에 남아있던 MEXC 관련 키(`MEXC_API_KEY` 등) 자동 제거 로직 포함

### 수정 파일
* app.py

### 비고
* 백그라운드 앱 재시작 필요 (이후 연결 시 영구 저장)

| 버전 | 일시 | 내용 | 비고 |
| :--- | :--- | :--- | :--- |
| v1.4.14 | 2026-06-03 00:18:00 | [Revert/Core] ATR 기반 동적 손절 로직 캡(Hard Stop) 추가 패치 롤백 (사용자 취소 요청) | Revert |
| v1.4.13 | 2026-06-02 23:59:00 | [Bugfix/Core] ATR 기반 동적 손절(Dynamic SL/TP) 로직에 사용자 지정 최대 손실 제한(Hard Stop) 캡(cap) 추가 | Bugfix |
| v1.4.12 | 2026-06-02 10:10:02 | [Bugfix/Core/UI] Binance 봇 기준으로 거래소 클라이언트, API 환경변수, 사이드바/대시보드 문구를 Binance로 복구 | Bugfix |
| v1.4.11 | 2026-06-02 09:37:45 | [Bugfix/Core] `core.exchange.MexcClient` 임포트 복구 확인 및 Streamlit 앱 기동 시 ImportError 방지 | Bugfix |
| v1.0.7 | 2026-06-02 07:47:00 | [Bugfix/Trade] CCXT 진입 수량 절사로 인한 복리 증거금 과소 책정 수정 및 Dashboard 격리 마진(isolatedWallet) 실제 할당분 표시 | Core/Trade |
| v1.0.6 | 2026-06-02 07:18:00 | [Bugfix/Core] MEXC 트리거(Plan) 주문 취소 로직(유령 주문 방지) 및 트레일링 스탑 Fail-safe(rearm_position_protection) 구현. 주문 가격/수량 정밀도 안전성 강화 | Bugfix |
| v1.0.5 | 2026-06-02 07:11:00 | [Bugfix/UI] MEXC API 연동 시 유효하지 않은 키 사용으로 인한 연결 실패 사유(API Key Info Invalid 등)가 대시보드에 명확히 표시되도록 수정 및 기존 입력 키 복구 | Bugfix |
| v1.0.4 | 2026-06-02 00:03:00 | [UI/UX] 대시보드의 'BNC v1.0.3' 및 'Binance 연결' 텍스트를 'MEXC'로 일괄 수정 | UI/UX |
| v1.0.3 | 2026-06-02 00:01:00 | [Bugfix/Core] 앱 진입점(app.py) 및 테스트 파일들에 남아있던 BinanceClient/MockBinanceClient 의존성 임포트를 MexcClient로 완전 교체 | Bugfix |
| v1.0.2 | 2026-06-01 23:58:00 | [Config/Env] 기존 바이낸스(더미) API 키 및 혼선 유발 설정 제거 | Config/Env |
| v1.0.1 | 2026-06-01 23:56:00 | [Config/Env] 코드베이스 내 바이낸스 API 환경변수 이름(BINANCE_API_KEY 등)을 MEXC_API_KEY로 일괄 업데이트 | Config/Env |
| v1.0.0 | 2026-06-01 23:54:00 | [Release] 자동매매봇 거래소 연동 API MEXC 전면 교체 (기존 전략 유지) | Release |
