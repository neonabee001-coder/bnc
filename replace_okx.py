import os

files_to_update = ["app.py", "ui/dashboard_tab.py", "ui/scanner_tab.py", ".env.example", ".env"]

for file in files_to_update:
    if os.path.exists(file):
        with open(file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # We replace OKX -> Binance, okx -> binance where appropriate.
        content = content.replace('OKX_API_KEY', 'MEXC_API_KEY')
        content = content.replace('OKX_SECRET_KEY', 'MEXC_SECRET_KEY')
        content = content.replace('OKX_PASSPHRASE', 'MEXC_PASSPHRASE')
        content = content.replace('OKX API', 'Binance API')
        content = content.replace('OKX 연결', 'Binance 연결')
        content = content.replace('OKX Auto-Trading', 'Binance Auto-Trading')
        content = content.replace('OKX Trader', 'Binance Trader')
        
        with open(file, 'w', encoding='utf-8') as f:
            f.write(content)

print("Replacement done.")
