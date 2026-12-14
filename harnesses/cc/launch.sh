# SPDX-License-Identifier: MIT
PROJECT="$1"
VM_DIR="$2"
DATA_DIR="$3"
GUEST_CWD="${ISOLATED_VM_GUEST_CWD:?}"

CLAUDE_DIR="$HOME/.claude"
GUEST_CLAUDE_DIR=/root/.claude
SLUG="$(python3 @slugTool@ "$PROJECT")"
GUEST_SLUG="$(python3 @slugTool@ "$GUEST_CWD")"
SESSION_DIR="$CLAUDE_DIR/projects/$SLUG"
mkdir -p "$SESSION_DIR"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$CLAUDE_DIR" "$GUEST_CLAUDE_DIR" rw
namespace_paths=("$CLAUDE_DIR")
if [ "$CLAUDE_DIR" != "$GUEST_CLAUDE_DIR" ]; then
  at_host_path="$VM_DIR/claude-dir-at-host-path"
  namespace_paths+=("$at_host_path")
  emit share "$CLAUDE_DIR" "$CLAUDE_DIR" rw "$at_host_path"
fi

for namespace_path in "${namespace_paths[@]}"; do
  emit rule hidden "$namespace_path/projects/*"
  emit rule rw "$namespace_path/projects/$GUEST_SLUG" "$SESSION_DIR"
done
if [ -n "${at_host_path-}" ]; then
  emit rule hidden "$at_host_path/CLAUDE.md"
fi

if [ -f "$HOME/.claude.json" ]; then
  cp "$HOME/.claude.json" "$DATA_DIR/claude.json"
  chmod 600 "$DATA_DIR/claude.json"
fi

if [ -n "${CLAUDE_CODE_NO_FLICKER-}" ]; then
  emit env CLAUDE_CODE_NO_FLICKER "$CLAUDE_CODE_NO_FLICKER"
fi
