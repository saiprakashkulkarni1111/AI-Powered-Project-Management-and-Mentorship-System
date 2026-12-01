#!/usr/bin/env bash
echo "================================================================="
echo "       AI SCOPE DEFINITION AGENT - ONE-CLICK LAUNCHER"
echo "================================================================="

if [ -f ".venv/bin/python" ]; then
    PY_CMD=".venv/bin/python"
else
    PY_CMD="python3"
fi

$PY_CMD run.py
