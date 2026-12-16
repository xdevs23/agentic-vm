# SPDX-License-Identifier: MIT
CODEX_BIN="$1"
PROMPT_FILE="$2"
shift 2

original_args=("$@")
filtered_args=()
caller_instructions=()
subcommand=""
has_bypass=0
parsing_options=1

extract_developer_instructions() {
  local assignment="$1"
  if [[ "$assignment" =~ ^[[:space:]]*developer_instructions[[:space:]]*=(.*)$ ]]; then
    local val="${BASH_REMATCH[1]}"
    val="${val#"${val%%[![:space:]]*}"}"
    caller_instructions+=("$val")
    return 0
  fi
  return 1
}

while [ "$#" -gt 0 ]; do
  arg="$1"
  shift

  if [ "$parsing_options" -eq 0 ]; then
    filtered_args+=("$arg")
    continue
  fi

  case "$arg" in
    --)
      parsing_options=0
      filtered_args+=("$arg")
      ;;
    --dangerously-bypass-approvals-and-sandbox|--yolo)
      has_bypass=1
      filtered_args+=("$arg")
      ;;
    -c|--config)
      if [ "$#" -eq 0 ]; then
        filtered_args+=("$arg")
        continue
      fi
      val="$1"
      shift
      if ! extract_developer_instructions "$val"; then
        filtered_args+=("$arg" "$val")
      fi
      ;;
    --config=*)
      if ! extract_developer_instructions "${arg#--config=}"; then
        filtered_args+=("$arg")
      fi
      ;;
    -c?*)
      if ! extract_developer_instructions "${arg#-c}"; then
        filtered_args+=("$arg")
      fi
      ;;
    -m|--model|-p|--profile|-s|--sandbox|-C|--cd|-a|--ask-for-approval|-i|--image|--enable|--disable|--remote|--remote-auth-token-env|--local-provider|--add-dir)
      filtered_args+=("$arg")
      if [ "$#" -gt 0 ]; then
        filtered_args+=("$1")
        shift
      fi
      ;;
    -*)
      filtered_args+=("$arg")
      ;;
    *)
      if [ -z "$subcommand" ]; then
        subcommand="$arg"
      fi
      filtered_args+=("$arg")
      ;;
  esac
done

if [ "$subcommand" = "login" ] || [ "$subcommand" = "logout" ]; then
  exec "$CODEX_BIN" -c 'cli_auth_credentials_store="file"' "${original_args[@]}"
fi

prefix=()
if [ "$has_bypass" -eq 0 ]; then
  prefix+=(--dangerously-bypass-approvals-and-sandbox)
fi
prefix+=(
  -c 'approval_policy="never"'
  -c 'sandbox_mode="danger-full-access"'
  -c 'cli_auth_credentials_store="file"'
)

prompt_args=(--arg vm_prompt "")
if [ -r "$PROMPT_FILE" ] && [ -s "$PROMPT_FILE" ]; then
  prompt_args=(--rawfile vm_prompt "$PROMPT_FILE")
fi
combined_toml="$(
  jq -n "${prompt_args[@]}" \
    '[$vm_prompt, ($ARGS.positional[] | (fromjson? | strings) // .)] | map(select(length > 0)) | if length > 0 then join("\n\n") else empty end' \
    --args -- "${caller_instructions[@]}"
)"
if [ -n "$combined_toml" ]; then
  prefix+=(-c "developer_instructions=$combined_toml")
fi

exec "$CODEX_BIN" "${prefix[@]}" "${filtered_args[@]}"
