import sys

file_path = "ver.md"
with open(file_path, "r") as f:
    lines = f.readlines()

new_line = "| v2.13.4 | 2026-05-31 | [UI/UX] 매매 이력 상태 필터의 디폴트 값에서 '청산 완료 (진입유실)' 및 '미기록' 상태 제외 | UI/UX |\n"

lines.insert(0, new_line)

with open(file_path, "w") as f:
    f.writelines(lines)
