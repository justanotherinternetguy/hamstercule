#!/bin/sh
# On a cluster guest: a static Podman in the job's scratch folder, then the end-to-end test with it.
here=$(cd "$(dirname "$0")" && pwd)
d=${TMPDIR:-/tmp}/ps
sh "$here/podman-static.sh" "$d" >/dev/null || exit 1
echo "host $(hostname), $(. /etc/os-release; echo "$PRETTY_NAME"), python $(python3 -V 2>&1)"
python3 "$here/e2e.py" "$d/bin/podman"
