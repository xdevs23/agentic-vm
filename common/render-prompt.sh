# SPDX-License-Identifier: MIT
text="$1"
facts="$2"
out="$3"
render_nodes="$4"
extra="${5-}"

shopt -s nullglob
render_node_files=("$render_nodes"/renderD*)
shopt -u nullglob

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
} > "$out"
