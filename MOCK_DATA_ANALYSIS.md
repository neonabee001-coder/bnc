# Mock 데이터 사용 현황 분석 보고서

## 1. Mock 데이터 파일 위치

### 핵심 Mock 클래스
- **[core/mock_exchange.py](core/mock_exchange.py)** - MockOKXClient 클래스 정의
  - 테스트용 가짜 거래소 클라이언트
  - 시나리오 기반 테스트 데이터 생성 (default, low_balance, no_margin, max_positions, with_positions, profitable, losing, api_error)
  - 가짜 OHLCV 데이터 생성 (난수 기반)
  - 가짜 포지션, 주문, 거래 이력 생성

---

## 2. Mock 데이터 사용 위치

### 테스트 파일에서 사용
```
tests/test_engine.py              - MockBinanceClient 사용
tests/test_strategy.py            - MockBinanceClient 사용
tests/test_entry_params.py        - MockBinanceClient 사용
tests/test_performance.py         - MockBinanceClient 사용
tests/test_risk.py                - MockBinanceClient 사용
tests/test_e2e_order_flow.py      - MockBinanceClient 사용
tests/test_chaos.py               - MockBinanceClient 사용
tests/test_regression.py          - MockBinanceClient 사용
tests/test_rotation.py            - MockBinanceClient 사용
```

### 테스트 하네스에서 사용
```
harness.py                        - MockOKXClient 사용 (--mock 플래그)
```

### 프로덕션 코드에서의 Mock 데이터 폴백
```
core/strategy.py                  - Mock/테스트 데이터 폴백 (ssl_up, dot_color 기반)
core/history_helper.py            - "MOCK" order_id 감지 및 처리
core/websocket_client.py          - MockClient 감지 시 웹소켓 구독 우회
```

---

## 3. Mock 데이터 특징

### MockOKXClient의 시나리오
| 시나리오 | 잔고 | 포지션 | 용도 |
|---------|------|--------|------|
| default | 100 USDT | 없음 | 기본 테스트 |
| low_balance | 0.5 USDT | 없음 | 잔고 부족 테스트 |
| no_margin | 50 USDT (사용 중 49.5) | 없음 | 증거금 부족 테스트 |
| max_positions | 100 USDT | MAX_POSITIONS개 | 최대 포지션 테스트 |
| with_positions | 100 USDT | BTC/ETH | 포지션 있는 상태 테스트 |
| profitable | 150 USDT | BTC (수익) | 수익 포지션 테스트 |
| losing | 80 USDT | BTC (손실) | 손실 포지션 테스트 |
| api_error | - | - | API 에러 테스트 |

### 가짜 OHLCV 데이터
- 난수 기반 생성 (seed = hash(symbol))
- 기본 가격: BTC 67000, ETH 3800, SOL 170, DOGE 0.15, XRP 0.55
- 수익률: 정규분포 (평균 0.02%, 표준편차 1.5%)
- 거래량: 균등분포 (1M ~ 50M)

---

## 4. 문제점 및 위험성

### 1. 프로덕션 코드에 Mock 데이터 폴백이 있음
- **core/strategy.py**: Mock/테스트 데이터 폴백 로직
- **core/history_helper.py**: "MOCK" order_id 감지
- **core/websocket_client.py**: MockClient 감지

**위험**: 프로덕션 환경에서 실제 데이터가 없을 때 Mock 데이터로 폴백될 수 있음

### 2. order_id에 "MOCK" 문자열 포함
- MockOKXClient에서 생성하는 order_id: `MOCK-{counter:06d}`
- 실제 거래 이력에 "MOCK" order_id가 섞여 있을 가능성

### 3. 가짜 포지션 데이터
- 시나리오별로 하드코딩된 가짜 포지션
- 실제 거래소 데이터와 불일치 가능성

---

## 5. 현재 상태 확인

### 실제 거래 이력에서 발견된 이상
당신이 보여주신 거래:
- 진입: 2026-05-27 07:15:05, 가격 0.37567
- 청산: 2026-05-30 08:15:19, 가격 0.3441
- 손익: 0.14 USDT

**실제 거래 이력에서 찾은 것**:
- 2026-05-27 07:15:05: TRX/USDT LONG 진입, 가격 0.37567, 수량 266.0
- 2026-05-27 11:15:13: TRX/USDT 청산, 가격 0.37471, 손익 -0.2554 USDT

**불일치**: 당신이 보여주신 청산가(0.3441)와 손익(0.14)은 거래 이력에 없음

---

## 6. 권장사항

1. **프로덕션 코드에서 Mock 폴백 제거**
   - core/strategy.py의 Mock 데이터 폴백 로직 검토
   - core/history_helper.py의 "MOCK" order_id 처리 검토

2. **거래 이력 데이터 검증**
   - 실제 거래 이력과 UI 표시 데이터 비교
   - 데이터 불일치 원인 파악

3. **Mock 데이터 격리**
   - Mock 데이터는 테스트 환경에만 사용
   - 프로덕션 환경에서는 실제 API 데이터만 사용

