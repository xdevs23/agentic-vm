# SPDX-License-Identifier: MIT
PROJECT="$1"

GEMINI_DIR="$HOME/.gemini"
STATE_DIR="$GEMINI_DIR/antigravity-cli"
project_name="${PROJECT#/}"
project_hash="$(printf '%s' "$PROJECT" | sha256sum)"
PROJECT_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/agentic-vm/agy/${project_name//\//-}-${project_hash:0:16}"

seeded_cache_files=(default_project_id.txt nux_state.json onboarding.json)
auth_files=(antigravity-oauth-token antigravity-oauth-token-unified antigravity-oauth-token-unified-session)
shared_files=(installation_id jetski_state.pbtxt settings.json)
for path in "$PROJECT_STATE" "$PROJECT_STATE/cache"; do
  if [ -L "$path" ]; then
    echo "agy: refusing to use $path because it is a symbolic link" >&2
    exit 1
  fi
done
mkdir -p "$GEMINI_DIR/config/plugins" "$STATE_DIR/cache/marketplaces" "$PROJECT_STATE/cache"
for name in "${seeded_cache_files[@]}"; do
  target="$PROJECT_STATE/cache/$name"
  if [ -f "$STATE_DIR/cache/$name" ] && [ ! -L "$target" ] && [ ! -e "$target" ]; then
    tmp="$(mktemp "$PROJECT_STATE/cache/.seed.XXXXXX")"
    if ! cp -p "$STATE_DIR/cache/$name" "$tmp"; then
      rm -f "$tmp"
      exit 1
    fi
    ln "$tmp" "$target" 2>/dev/null || true
    rm -f "$tmp"
  fi
done

declare -A seen_auth_files=()
resolved_auth_files=()
add_auth_file() {
  local name="$1"
  if [[ "$name" =~ ^antigravity-oauth-token(-[A-Za-z0-9._-]+)?$ ]] && [ -z "${seen_auth_files[$name]+x}" ]; then
    seen_auth_files["$name"]=1
    resolved_auth_files+=("$name")
  fi
}

collect_auth_files() {
  local LC_ALL=C
  local name path
  for name in "${auth_files[@]}"; do
    add_auth_file "$name"
  done
  shopt -s nullglob
  for path in "$STATE_DIR"/antigravity-oauth-token-*; do
    if [ -f "$path" ]; then
      add_auth_file "${path##*/}"
    fi
  done
  for path in "$PROJECT_STATE"/antigravity-oauth-token-*; do
    add_auth_file "${path##*/}"
  done
  shopt -u nullglob
}
collect_auth_files

emit() {
  local IFS=$'\t'
  echo "$*"
}

emit share "$GEMINI_DIR" /root/.gemini rw
emit rule ro "$GEMINI_DIR/config/plugins/agentic-vm" "@plugin@"
emit rule rw "$STATE_DIR" "$PROJECT_STATE"
emit rule rw "$STATE_DIR/cache/marketplaces" "$STATE_DIR/cache/marketplaces"
for name in "${resolved_auth_files[@]}"; do
  if [ -f "$STATE_DIR/$name" ]; then
    emit rule rw "$STATE_DIR/$name" "$STATE_DIR/$name"
  else
    emit rule hidden "$STATE_DIR/$name"
  fi
done
for name in "${shared_files[@]}"; do
  if [ -f "$STATE_DIR/$name" ]; then
    emit rule rw "$STATE_DIR/$name" "$STATE_DIR/$name"
  fi
done
