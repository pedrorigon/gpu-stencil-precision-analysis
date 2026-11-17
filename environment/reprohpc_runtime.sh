# Load an explicitly staged worker for host-side and container-side legacy commands.
stencil_reprohpc_runtime() {
  reprohpc_podman_args=()
  reprohpc_apptainer_args=()
  local worker="${STENCIL_REPROHPC_WORKER:-}"
  if [[ -z "$worker" ]]; then return 0; fi
  if [[ "$worker" != /* || ! -f "$worker" || ! -r "$worker" ]]; then
    printf '%s\n' "STENCIL_REPROHPC_WORKER must point to a readable absolute worker archive" >&2
    return 2
  fi
  export PYTHONPATH="$worker${PYTHONPATH:+:$PYTHONPATH}"
  reprohpc_podman_args=(-v "$worker:/opt/stencil-reprohpc:ro" -e PYTHONPATH=/opt/stencil-reprohpc)
  reprohpc_apptainer_args=(--bind "$worker:/opt/stencil-reprohpc:ro" --env PYTHONPATH=/opt/stencil-reprohpc)
}
