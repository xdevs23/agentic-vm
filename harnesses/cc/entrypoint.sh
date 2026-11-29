# SPDX-License-Identifier: MIT
CLAUDE_BIN="$1"
APPEND_PROMPT_FILE="$2"
shift 2

user_file=""
user_text=""
args=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --append-system-prompt)
      user_text="${2-}"
      shift 2 || shift
      ;;
    --append-system-prompt=*)
      user_text="${1#--append-system-prompt=}"
      shift
      ;;
    --append-system-prompt-file)
      user_file="${2-}"
      shift 2 || shift
      ;;
    --append-system-prompt-file=*)
      user_file="${1#--append-system-prompt-file=}"
      shift
      ;;
    *)
      args+=("$1")
      shift
      ;;
  esac
done

user_prompt="$user_text"
if [ -n "$user_file" ]; then
  if [ -r "$user_file" ]; then
    user_prompt="$(<"$user_file")${user_text:+$'\n\n'$user_text}"
  else
    echo "agentic-vm: WARNING: --append-system-prompt-file '$user_file' not readable; ignoring." >&2
  fi
fi

if [ -n "$user_prompt" ]; then
  args=(--append-system-prompt "$user_prompt" "${args[@]}")
fi
if [ -r "$APPEND_PROMPT_FILE" ]; then
  args=(--append-system-prompt-file "$APPEND_PROMPT_FILE" "${args[@]}")
fi

exec "$CLAUDE_BIN" "${args[@]}"
