#!/bin/bash
# Opens the dashboard, starting it first if it isn't running.
cd "$(dirname "$0")" || exit 1
URL=http://localhost:8501
ready() { [ "$(curl -s -m 2 "$URL/_stcore/health")" = "ok" ]; }

if ! ready; then
    nohup .venv/bin/python -m streamlit run app.py --server.port 8501 --server.address localhost \
        --server.headless true > "$HOME/Library/Logs/expense-tracker.log" 2>&1 < /dev/null &
    for _ in $(seq 60); do ready && break; sleep 0.5; done
fi
ready || { echo "The dashboard didn't start. Details are in ~/Library/Logs/expense-tracker.log" >&2; exit 1; }
[ "$1" = "--no-open" ] || open "$URL"
