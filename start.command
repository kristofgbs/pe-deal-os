#!/usr/bin/env bash
# macOS: double-click this file in Finder to start PE Deal OS.
# (Do NOT double-click start.sh — macOS opens .sh files in Xcode instead of running them.)
cd "$(dirname "$0")"
printf '\033]0;PE Deal OS\033\\'
clear 2>/dev/null || true

./start.sh
status=$?

if [ "$status" -ne 0 ]; then
  echo ""
  echo "PE Deal OS could not start (exit code $status)."
  echo "Read the message above, or send it to Kristof."
  echo ""
  read -n 1 -s -r -p "Press any key to close this window…"
  echo ""
fi
