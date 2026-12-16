# SPDX-License-Identifier: MIT
PROJECT="$1"

CODEX_DIR="$(realpath -m -- "${CODEX_HOME:-$HOME/.codex}")"
project_name="${PROJECT#/}"
project_hash="$(printf '%s' "$PROJECT" | sha256sum)"
PROJECT_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/agentic-vm/codex/${project_name//\//-}-${project_hash:0:16}"

if [ -L "$PROJECT_STATE" ]; then
  echo "codex: refusing to use $PROJECT_STATE because it is a symbolic link" >&2
  exit 1
fi
mkdir -p -- "$CODEX_DIR/skills" "$PROJECT_STATE"

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$PROJECT_STATE" /root/.codex rw
emit rule rw "$PROJECT_STATE/skills" "$CODEX_DIR/skills"
for name in AGENTS.md auth.json config.toml installation_id; do
  if [ -f "$CODEX_DIR/$name" ]; then
    emit rule rw "$PROJECT_STATE/$name" "$CODEX_DIR/$name"
  fi
done
