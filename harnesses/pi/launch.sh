# SPDX-License-Identifier: MIT
PROJECT="$1"

AGENT_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
session_slug="${PROJECT#/}"
session_slug="--${session_slug//[\/\\:]/-}--"
SESSION_DIR="$AGENT_DIR/sessions/$session_slug"
mkdir -p "$SESSION_DIR"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$AGENT_DIR" /root/.pi/agent rw
emit rule hidden "$AGENT_DIR/sessions/*"
emit rule rw "$AGENT_DIR/sessions/$session_slug" "$SESSION_DIR"
