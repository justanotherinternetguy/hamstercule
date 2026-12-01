#!/bin/sh
d=${TMPDIR:-/tmp}/ps
sh "$(dirname "$0")/podman-static.sh" "$d" || exit 1
ls "$d/podman-linux-amd64/usr/local/bin" "$d/podman-linux-amd64/usr/local/lib/podman" 2>&1 | tr '\n' ' '; echo
P=$d/bin/podman
$P --version
$P info --format '{{.Store.GraphDriverName}} {{.Host.OCIRuntime.Name}} rootless={{.Host.Security.Rootless}}' 2>&1 | tail -5
$P run --rm --network host docker.io/library/busybox sh -c 'id; echo hello from busybox' 2>&1 | tail -8
