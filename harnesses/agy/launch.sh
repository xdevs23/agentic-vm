# SPDX-License-Identifier: MIT
PROJECT="$1"

GEMINI_DIR="$HOME/.gemini"
STATE_DIR="$GEMINI_DIR/antigravity-cli"
project_name="${PROJECT#/}"
project_hash="$(printf '%s' "$PROJECT" | sha256sum)"
PROJECT_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/agentic-vm/agy/${project_name//\//-}-${project_hash:0:16}"

project_directories=(annotations brain conversations crashes implicit log plugin_data presence)
project_files=(
  conversation_summaries.db
  conversation_summaries.db-shm
  conversation_summaries.db-wal
  history.jsonl
  jetbox_summaries_proto.pb
)
mkdir -p "$GEMINI_DIR/config/plugins" "${project_directories[@]/#/$PROJECT_STATE/}"
touch "${project_files[@]/#/$PROJECT_STATE/}"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$GEMINI_DIR" /root/.gemini rw
emit rule ro "$GEMINI_DIR/config/plugins/agentic-vm" "@plugin@"
for name in "${project_directories[@]}" "${project_files[@]}"; do
  emit rule rw "$STATE_DIR/$name" "$PROJECT_STATE/$name"
done
