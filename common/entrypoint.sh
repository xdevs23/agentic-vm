# SPDX-License-Identifier: MIT
harness_commands="$1"
login_command="$2"
shift 2

case "${1-}" in
  --entrypoint)
    harness="${2-}"
    shift 2 || shift
    ;;
  --entrypoint=*)
    harness="${1#--entrypoint=}"
    shift
    ;;
  *)
    exec "$login_command" "$@"
    ;;
esac

command="$(jq -r --arg harness "$harness" '.[$harness] // empty' "$harness_commands")"
if [ -z "$command" ]; then
  echo "agentic-vm: --entrypoint takes one of: $(jq -r 'keys | join(", ")' "$harness_commands")" >&2
  exit 2
fi
exec "$command" "$@"
