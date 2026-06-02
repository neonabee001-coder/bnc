[독립 실행 방법]

cd d:\AI\project\8501_bnc

nohup venv/bin/python -m streamlit run app.py --server.port 8401 --server.headless true > streamlit_server.log 2>&1 &

============
가동 중인 서버 삭제
pkill -f "streamlit run"
kill $(lsof -t -i :8401)


==============================================
또는,
screen -dmS bnc8501 /bin/zsh -lc 'cd /Users/l/Documents/project/8501_bnc && exec venv/bin/python -u -m streamlit run app.py --server.port 8501 --server.headless true > streamlit_server.log 2>&1'

확인:

screen -ls
lsof -iTCP:8501 -sTCP:LISTEN -n -P
tail -n 50 streamlit_server.log
중지:

screen -S bnc8501 -X quit
다시 접속해서 내부 터미널 보기:

screen -r bnc8501
