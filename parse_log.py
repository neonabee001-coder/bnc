with open("streamlit_server.log", "r") as f:
    for line in f:
        if "[MARGIN DECISION]" in line or "SEI/USDT" in line and "진입" in line:
            print(line.strip())
