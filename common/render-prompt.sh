# SPDX-License-Identifier: MIT
text="$1"
facts="$2"
env_file="$3"
out="$4"
render_nodes="$5"
extra="${6-}"

shopt -s nullglob
render_node_files=("$render_nodes"/renderD*)
shopt -u nullglob

tmp="$(mktemp "${out}.XXXXXX")"
trap 'rm -f "$tmp"' EXIT

{
  cat "$text"
  if [ "${#render_node_files[@]}" -gt 0 ]; then
    printf -- '- The host GPU is passed through to this VM.\n'
  fi
  if [ -n "$extra" ] && [ -s "$extra" ]; then
    printf '\n'
    cat "$extra"
  fi
  printf '\nThis part of the prompt can be re-read in %s. Please read it before issuing host commands, especially voidport ones.\n' "\`$out\`"
  if [ -r "$facts" ]; then
    set -a
    if [ -r "$env_file" ]; then
      # shellcheck source=/dev/null
      . "$env_file"
    fi
    # shellcheck source=/dev/null
    . "$facts"
    set +a
    printf '\n# This VM\n\n'
    printf 'These are this VM as the host sees it. Use them in host commands that name this\n'
    printf 'VM; the file server tool and namespace are the ones a mount request goes\n'
    printf 'through.\n\n'
    printf -- '- VM ID: %s\n' "${ISOLATED_VM_ID-}"
    if [ -n "${ISOLATED_VM_PROJECT_DIR-}" ]; then
      printf -- '- Project path: %s\n' "${ISOLATED_VM_PROJECT_DIR}"
    fi
    printf -- '- Host PID: %s\n' "${ISOLATED_VM_HOST_PID-}"
    printf -- '- vsock context id: %s\n' "${ISOLATED_VM_VSOCK_CID-}"
    printf -- '- file server tool: %s\n' "${ISOLATED_VM_FILE_SERVER-}"
    printf -- '- voidport namespace: %s\n' "${ISOLATED_VM_NAMESPACE-}"
  fi
} > "$tmp"

chmod 644 "$tmp"
mv -f "$tmp" "$out"
