# SPDX-License-Identifier: MIT
PROJECT="$1"
GUEST_CWD="${ISOLATED_VM_GUEST_CWD:?}"

pi_slug() {
  local stripped="${1#/}"
  printf '%s' "--${stripped//[\/\\:]/-}--"
}

AGENT_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
session_slug="$(pi_slug "$PROJECT")"
guest_slug="$(pi_slug "$GUEST_CWD")"
SESSION_DIR="$AGENT_DIR/sessions/$session_slug"
mkdir -p "$SESSION_DIR"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$AGENT_DIR" /root/.pi/agent rw
emit rule hidden "$AGENT_DIR/sessions/*"
emit rule rw "$AGENT_DIR/sessions/$guest_slug" "$SESSION_DIR"
