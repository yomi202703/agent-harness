#!/bin/sh
# Serve this tracked teardown view from its .ivy directory.
cd "$(dirname "$0")"
PORT=${1:-8082}
echo "open http://localhost:$PORT/ | stop: lsof -ti:$PORT | xargs kill"
exec python3 "$HOME/Projects/ivy/templates/ivy-serve.py" "$PORT"
