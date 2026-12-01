#!/bin/sh
echo "host: $(hostname)  user: $(id)"
. /etc/os-release; echo "os: $PRETTY_NAME  kernel: $(uname -r)"
for c in podman docker buildah tsp flock nvidia-ctk nvidia-container-toolkit fuse-overlayfs slirp4netns pasta newuidmap crun runc; do printf '%s: %s\n' "$c" "$(command -v $c || echo -)"; done
echo "uid_map:"; cat /proc/self/uid_map
echo "subuid:"; cat /etc/subuid 2>/dev/null; echo "subgid:"; cat /etc/subgid 2>/dev/null
ls -l /dev/fuse /dev/net/tun 2>&1
ls /dev/nvidia* 2>&1 | tr '\n' ' '; echo
echo "cgroup: $(stat -fc %T /sys/fs/cgroup)"
systemd-detect-virt 2>&1
cat /proc/sys/kernel/unprivileged_userns_clone 2>&1; cat /proc/sys/user/max_user_namespaces
unshare -Ur id 2>&1
apt-cache policy podman 2>/dev/null | head -3
nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>&1
ls /etc/cdi /var/run/cdi 2>&1
