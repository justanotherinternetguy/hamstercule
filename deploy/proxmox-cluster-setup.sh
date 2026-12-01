#!/bin/sh
# Set up the compute cluster of a Hamstercule run. Safe to run again: each step checks first and only does what
# is missing.
#
# 1. On the hub machine, once cluster.toml is written (INFO.md: A compute cluster; in ~/.config/hamstercule/ it
#    serves every run on the machine):
#      sh deploy/proxmox-cluster-setup.sh hub
#    gives each executor of cluster.toml a key and prints the line to run on it.
# 2. On each executor guest, as root, from a clone of Hamstercule:
#      HAM_KEY=<its key> sh deploy/proxmox-cluster-setup.sh executor --hub <the hub's address> [--data DIR]
#    makes the user `ham`, installs Hamstercule for it and task-spooler (the machine's job queue), checks the
#    NVIDIA driver and CUDA, writes /etc/hamstercule/executor.env (root's, 0600) and starts ham-executor.service.
#    Run again with only --hub, it points the executor at another address and keeps its key.
# 3. Back on the hub machine, in a run's folder:
#      sh deploy/proxmox-cluster-setup.sh doctor        (the same as `ham cluster doctor`)
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
ham="$here/bin/ham"
say() { printf '%s\n' "$*"; }
die() { printf 'proxmox-cluster-setup: %s\n' "$*" >&2; exit 1; }

case "${1:-}" in
  hub)
    "$ham" cluster keys
    ;;
  doctor)
    "$ham" cluster doctor
    ;;
  executor)
    shift
    hub="" data=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --hub) hub=${2:-}; shift 2 ;;
        --data) data=${2:-}; shift 2 ;;
        *) die "unknown option $1 (executor --hub <address> [--data DIR], with HAM_KEY set)" ;;
      esac
    done
    [ -n "$hub" ] || die "executor needs --hub <the run's address>"
    [ "$(id -u)" = 0 ] || die "run the executor step as root: it makes a user and a system service"
    if [ -z "${HAM_KEY:-}" ] && [ ! -f /etc/hamstercule/executor.env ]; then
      die "set HAM_KEY to the key \`ham cluster keys\` printed for this machine"
    fi
    command -v python3 >/dev/null || die "python3 is not installed"
    command -v git >/dev/null || die "git is not installed"
    if command -v tsp >/dev/null; then say "task-spooler: there"
    elif command -v apt-get >/dev/null && apt-get install -y -q task-spooler >/dev/null 2>&1; then say "task-spooler: installed"
    else say "note: no task-spooler (tsp): jobs run as the hub places them, with no queue on this machine itself"; fi
    if id ham >/dev/null 2>&1; then say "user ham: there"; else useradd -m -s /bin/sh ham; say "user ham: made"; fi
    for g in video render; do
      if getent group "$g" >/dev/null && ! id -nG ham | tr ' ' '\n' | grep -qx "$g"; then
        usermod -aG "$g" ham && say "user ham: added to $g"
      fi
    done
    if [ -x /home/ham/hamstercule/bin/ham ]; then
      su - ham -c "git -C ~/hamstercule pull -q --ff-only" && say "hamstercule: updated"
    else
      su - ham -c "git clone -q $(git -C "$here" remote get-url origin 2>/dev/null || echo https://github.com/rodentresearch/hamstercule) ~/hamstercule" \
        && say "hamstercule: installed for ham"
    fi
    if command -v nvidia-smi >/dev/null; then
      if su - ham -c "nvidia-smi -L" >/dev/null 2>&1; then
        say "NVIDIA: $(su - ham -c 'nvidia-smi --query-gpu=name,memory.total,compute_cap --format=csv,noheader' | tr '\n' ';')"
      else
        say "WARNING: nvidia-smi is here but fails for ham: in an LXC guest, pass the /dev/nvidia* devices through and"
        say "         install the same driver version as the host's, without its kernel module"
      fi
      if command -v nvcc >/dev/null || [ -d /usr/local/cuda ]; then say "CUDA toolkit: there"
      else say "note: no CUDA toolkit (nvcc); jobs that bring their own (a PyTorch wheel) do not need it"; fi
    else
      say "no nvidia-smi: this executor takes CPU jobs only, unless cluster.toml gives it GPUs (then fix the driver)"
    fi
    mkdir -p /etc/hamstercule
    umask 077
    if [ -n "${HAM_KEY:-}" ]; then
      { printf 'HAM_HUB=%s\nHAM_KEY=%s\n' "$hub" "$HAM_KEY"; if [ -n "$data" ]; then printf 'HAM_DATA=%s\n' "$data"; fi; } \
        > /etc/hamstercule/executor.env.new
      mv /etc/hamstercule/executor.env.new /etc/hamstercule/executor.env
      say "/etc/hamstercule/executor.env: written"
    else                                # its key stays: only where the hub is changes
      { printf 'HAM_HUB=%s\n' "$hub"; grep -v '^HAM_HUB=' /etc/hamstercule/executor.env; } > /etc/hamstercule/executor.env.new
      mv /etc/hamstercule/executor.env.new /etc/hamstercule/executor.env
      say "/etc/hamstercule/executor.env: now serves $hub, with the key it had"
    fi
    install -m 0644 "$here/deploy/ham-executor.service" /etc/systemd/system/ham-executor.service
    systemctl daemon-reload
    systemctl enable -q ham-executor
    systemctl restart ham-executor
    sleep 2
    if systemctl is-active -q ham-executor; then say "ham-executor: running (journalctl -u ham-executor -f)"
    else die "ham-executor did not start: journalctl -u ham-executor -n 50"; fi
    ;;
  *)
    sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
