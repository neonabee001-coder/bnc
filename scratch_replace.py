import os
for root, dirs, files in os.walk('.'):
    if 'venv' in dirs: dirs.remove('venv')
    if '.git' in dirs: dirs.remove('.git')
    for file in files:
        if file.endswith('.py'):
            filepath = os.path.join(root, file)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                if 'MexcClient' in content:
                    content = content.replace('MexcClient', 'MexcClient')
                    with open(filepath, 'w', encoding='utf-8') as f:
                        f.write(content)
            except Exception as e:
                print(f"Error on {filepath}: {e}")
