#!/bin/bash
# Starts the course Q&A, write and grade, review and lab pages whenever this Mac user logs in.
# The lab page is left out if it is not installed yet. Run this again after you install it.
#   bash autostart.sh       set it up, and start the pages now
#   bash autostart.sh off   take it away again
set -e

code="$HOME/Documents/GitHub"
box="$HOME/webpages"
label="local.webpages"
plist="$HOME/Library/LaunchAgents/$label.plist"

launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
if [ "$1" = "off" ]; then
  rm -f "$plist"
  echo "Autostart is off. Pages that are open now stay open until you close their window."
  exit 0
fi

missing=0
for d in mobile-robotics-ta claude-cookbooks/grading_agent claude-cookbooks/review_agent; do
  if [ ! -f "$code/$d/app.py" ] || [ ! -x "$code/$d/.venv/bin/python" ]; then
    echo "Not installed yet: $code/$d"
    missing=1
  elif [ ! -f "$code/$d/.env" ]; then
    echo "No API key file (.env) in: $code/$d"
    missing=1
  fi
done
if [ "$missing" = 1 ]; then
  echo "Nothing was changed. Are you in the Ray Mini user?"
  exit 1
fi

lab="$code/claude-cookbooks/lab_agent"
if [ ! -x "$lab/.venv/bin/python" ] || [ ! -f "$lab/.env" ]; then
  echo "The lab page is not installed yet, so it is left out."
fi

mkdir -p "$box" "$HOME/Library/LaunchAgents"
cat > "$box/start.command" <<'START'
#!/bin/bash
# Made by autostart.sh. Runs the pages in this window and restarts one that stops.
export PYTHONUNBUFFERED=1
code="$HOME/Documents/GitHub"

run() { # name, folder, port
  cd "$code/$2" || exit 1
  told=0
  while true; do
    if nc -z 127.0.0.1 "$3" 2>/dev/null; then
      [ $told = 1 ] || echo "$1: already open in another window. This one takes over when that closes."
      told=1
      sleep 5
      continue
    fi
    told=0
    echo "$1: starting on http://127.0.0.1:$3"
    ./.venv/bin/python app.py </dev/null
    echo "$1: stopped at $(date '+%H:%M:%S'). Starting again in 5 seconds."
    sleep 5
  done
}

stop() {
  trap - INT TERM HUP EXIT
  kill 0
}
trap stop INT TERM HUP EXIT

echo "Keep this window open. Closing it stops the web pages."
run "Course Q&A" mobile-robotics-ta 8000 &
run "Write and grade" claude-cookbooks/grading_agent 8001 &
run "Review" claude-cookbooks/review_agent 8002 &
if [ -x "$code/claude-cookbooks/lab_agent/.venv/bin/python" ] && [ -f "$code/claude-cookbooks/lab_agent/.env" ]; then
  run "Lab" claude-cookbooks/lab_agent 8003 &
fi
wait
START
chmod 700 "$box/start.command"

# Terminal opens the file, because Terminal already may read the Documents folder.
cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/open</string>
    <string>-a</string>
    <string>Terminal</string>
    <string>$box/start.command</string>
  </array>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
PLIST
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "Done. A new Terminal window opens now, and again at every login."
