#!/usr/bin/env bash
# Prints each pod's current and peak memory in MiB, read from the container's cgroup,
# so no metrics server is needed. Peak is blank when the kernel does not report it.
set -euo pipefail

NS=issuepilot
to_mib() { [ -n "$1" ] && echo $(( $1 / 1048576 )) || echo "-"; }

printf '%-28s %10s %10s\n' POD CURRENT_MIB PEAK_MIB
for pod in $(kubectl get pods -n "$NS" --field-selector=status.phase=Running -o name | sed 's|pod/||'); do
  current=$(kubectl exec -n "$NS" "$pod" -- sh -c 'cat /sys/fs/cgroup/memory.current 2>/dev/null' || true)
  peak=$(kubectl exec -n "$NS" "$pod" -- sh -c 'cat /sys/fs/cgroup/memory.peak 2>/dev/null' || true)
  printf '%-28s %10s %10s\n' "$pod" "$(to_mib "${current:-}")" "$(to_mib "${peak:-}")"
done
