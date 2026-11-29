# SPDX-License-Identifier: MIT
GEMINI_DIR="$HOME/.gemini"
mkdir -p "$GEMINI_DIR/config/plugins"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$GEMINI_DIR" /root/.gemini rw
emit rule ro "$GEMINI_DIR/config/plugins/agentic-vm" "@plugin@"
