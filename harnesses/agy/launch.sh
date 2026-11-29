# SPDX-License-Identifier: MIT
VM_DIR="$2"

GEMINI_DIR="$HOME/.gemini"
SUMMARY_STORE="$VM_DIR/agy-summary-store"
mkdir -p "$GEMINI_DIR/config/plugins" "$SUMMARY_STORE"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$GEMINI_DIR" /root/.gemini rw
emit rule ro "$GEMINI_DIR/config/plugins/agentic-vm" "@plugin@"
for summary_file in conversation_summaries.db conversation_summaries.db-wal conversation_summaries.db-shm; do
  touch "$SUMMARY_STORE/$summary_file"
  emit rule rw "$GEMINI_DIR/antigravity-cli/$summary_file" "$SUMMARY_STORE/$summary_file"
done
