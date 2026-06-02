import os
import pandas as pd
from datetime import timedelta

CSV_PATH = "data/trade_history.csv"
BACKUP_PATH = "data/trade_history_before_cleanup.csv"

def run_cleanup():
    if not os.path.exists(CSV_PATH):
        print("trade_history.csv 파일이 존재하지 않습니다.")
        return

    # 안전 백업 생성
    df = pd.read_csv(CSV_PATH, encoding="utf-8-sig")
    df.to_csv(BACKUP_PATH, index=False, encoding="utf-8-sig")
    print(f"[BACKUP] 원본 데이터를 {BACKUP_PATH}에 백업 완료.")

    # 1. 스테이블코인 페어 색출
    stablecoin_bases = {"USDC", "USDT", "DAI", "FDUSD", "TUSD", "BUSD", "EUR", "TRY"}
    
    # 심볼에서 Base 추출 함수
    def is_stable(sym):
        if not isinstance(sym, str):
            return False
        base = sym.split("/")[0].upper()
        return base in stablecoin_bases

    # 2. 초타이트 동적 손절 색출 (시간차 1분 이내 + 손익률 0.2% 미만)
    # 주문 ID(주문ID)별로 진입과 청산 시간 비교를 위해 그룹화 준비
    df["datetime"] = pd.to_datetime(df["시간"])
    
    # 주문 ID별 진입시각과 청산시각 찾기
    order_times = {}
    for idx, row in df.iterrows():
        oid = row["주문ID"]
        if pd.isna(oid) or not str(oid).strip():
            continue
        cat = row["유형"]
        dt = row["datetime"]
        if oid not in order_times:
            order_times[oid] = {}
        if "진입" in cat:
            order_times[oid]["entry"] = dt
        elif "청산" in cat:
            order_times[oid]["exit"] = dt

    # 제거 대상 주문 ID 수집
    remove_order_ids = set()
    for oid, times in order_times.items():
        if "entry" in times and "exit" in times:
            duration = abs((times["exit"] - times["entry"]).total_seconds())
            # 1분(60초) 이내 청산된 주문
            if duration <= 60.0:
                # 해당 주문의 청산 행 수익률 확인
                exit_rows = df[(df["주문ID"] == oid) & (df["유형"].str.contains("청산"))]
                for _, er in exit_rows.iterrows():
                    pnl_pct = abs(float(er.get("수익률(%)", 0.0) or 0.0))
                    if pnl_pct < 0.2:
                        remove_order_ids.add(oid)
                        break

    # 최종 필터링 조건 정의
    keep_rows = []
    removed_stable_count = 0
    removed_tight_count = 0

    for idx, row in df.iterrows():
        sym = row["심볼"]
        oid = row["주문ID"]

        # 스테이블코인 제거
        if is_stable(sym):
            removed_stable_count += 1
            continue

        # 초타이트 손절 제거
        if oid in remove_order_ids:
            removed_tight_count += 1
            continue

        keep_rows.append(row)

    # 새로운 CSV 파일 저장
    df_cleaned = pd.DataFrame(keep_rows)
    if "datetime" in df_cleaned.columns:
        df_cleaned = df_cleaned.drop(columns=["datetime"])
        
    df_cleaned.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")

    print("=" * 50)
    print("  매매 이력 정화 작업 완료 보고")
    print("=" * 50)
    print(f"총 제거된 스테이블코인 행 수: {removed_stable_count}개")
    print(f"총 제거된 초타이트 손절 행 수: {removed_tight_count}개 (주문 ID 수: {len(remove_order_ids)}개)")
    print(f"최종 남은 매매 이력 행 수: {len(df_cleaned)}개")
    print("=" * 50)

if __name__ == "__main__":
    run_cleanup()
