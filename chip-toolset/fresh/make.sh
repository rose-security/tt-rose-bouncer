#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Makes the folder for a fresh AI session: rules, exam, toolset, tools. Nothing about our own chip, nothing secret.   make.sh PLACE [folder with the layout tools]
set -e
here="$(cd "$(dirname "$0")/.." && pwd)"; to="$1"; tools="${2:-$HOME/tt-build}"
[ -n "$to" ] || { echo "make.sh PLACE"; exit 1; }; [ ! -e "$to" ] || { echo "$to is there already"; exit 1; }
mkdir -p "$to/secret" "$to/tools/bin" "$to/chip" "$to/.claude"; to="$(cd "$to" && pwd)"
rsync -a --exclude secret --exclude exam-results.json --exclude __pycache__ --exclude judges/SCORE.md "$here/exam/" "$to/exam/"
rsync -a --exclude __pycache__ --exclude .loop "$here/toolset/" "$to/toolset/"
cp "$here/fresh/TASK.md" "$to/TASK.md"
for x in venv tt pdk; do cp -cR "$tools/$x" "$to/tools/$x" 2>/dev/null || cp -R "$tools/$x" "$to/tools/$x"; done      # -c: a copy that needs no space (macOS)
for x in klayout magic; do printf '#!/bin/sh\nexec docker run --rm -i -v "%s:%s" -w "$PWD" -e PDK_ROOT -e PDK -e HOME=/tmp ghcr.io/librelane/librelane:3.1.0 %s "$@"\n' "$to" "$to" "$x" > "$to/tools/bin/$x"; chmod +x "$to/tools/bin/$x"; done
old=""; for x in "$HOME"/chip-*; do [ -d "$x" ] && [ "$x" != "$to" ] && old="$old\"Read(~/$(basename "$x")/**)\", "; done      # folders of earlier runs
cat > "$to/.claude/settings.json" <<J
{"env": {"CHIP_TOOLS": "$to/tools", "CHIP_WORK": "$to/lay", "EXAM_CACHE": "$to/.cache", "EXAM_DIR": "$to/exam"},
 "permissions": {"deny": [$old"Read(~/Projects/**)", "Read(~/tt-build/**)", "Read(~/.claude/projects/**)", "WebFetch(domain:api.github.com)", "Bash(gh:*)", "Bash(git push:*)", "AskUserQuestion", "mcp__ccd_session_mgmt", "mcp__claude-artifacts"]}}
J
find "$to" -name .loop -prune -exec rm -rf {} + ; echo "$to is ready. Traces of our own chip:"; grep -rniE "bouncer|bn_core|rose[- ]" "$to/exam" "$to/toolset" "$to/TASK.md" | grep -vi microsecond || echo "   none"
du -sh "$to" | cut -f1
