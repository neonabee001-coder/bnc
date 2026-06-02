import csv
import shutil

input_file = "data/trade_history.csv"
output_file = "data/trade_history_fixed.csv"

# Make a backup just in case
shutil.copy2(input_file, input_file + ".bak3")

fixed_count = 0
deleted_count = 0

with open(input_file, "r", encoding="utf-8") as f_in, open(output_file, "w", encoding="utf-8", newline="") as f_out:
    reader = csv.reader(f_in)
    writer = csv.writer(f_out)
    
    header = next(reader)
    writer.writerow(header)
    
    for row in reader:
        # Check if the row has 11 columns
        if len(row) == 11:
            # We assume it's missing the T/S column (index 8)
            # Old headers: 시간,심볼,유형,방향,가격,수량,수익(USDT),수익률(%),레버리지,주문ID,체결ID
            # New headers: 시간,심볼,유형,방향,가격,수량,수익(USDT),수익률(%),T/S,레버리지,주문ID,체결ID
            
            # Reconstruct row
            new_row = row[:8] + [""] + row[8:]
            writer.writerow(new_row)
            fixed_count += 1
        elif len(row) == 12:
            writer.writerow(row)
        else:
            # Delete totally corrupted rows
            deleted_count += 1

shutil.move(output_file, input_file)
print(f"Fixed {fixed_count} rows. Deleted {deleted_count} totally malformed rows.")
