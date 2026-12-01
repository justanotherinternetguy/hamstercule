#!/bin/sh
# A self-contained rootless Podman in folder $1 (nothing installed, nothing outside $1): for a test where the
# runtime is not installed yet. Leaves $1/bin/podman, a wrapper with its own config and storage.
set -eu
d=$(mkdir -p "$1" && cd "$1" && pwd)
cd "$d"
if [ ! -x podman-linux-amd64/usr/local/bin/podman ]; then
  curl -fsSL -o p.tgz https://github.com/mgoltzsche/podman-static/releases/latest/download/podman-linux-amd64.tar.gz
  tar xzf p.tgz && rm p.tgz
fi
b=$d/podman-linux-amd64
mkdir -p conf storage run bin
cat > conf/containers.conf <<C
[engine]
cgroup_manager = "cgroupfs"
events_logger = "file"
conmon_path = ["$b/usr/local/lib/podman/conmon"]
helper_binaries_dir = ["$b/usr/local/lib/podman", "$b/usr/local/libexec/podman", "$b/usr/local/bin"]
runtime = "crun"
[engine.runtimes]
crun = ["$b/usr/local/bin/crun"]
C
cat > conf/storage.conf <<C
[storage]
driver = "overlay"
graphroot = "$d/storage"
runroot = "$d/run"
[storage.options.overlay]
ignore_chown_errors = "true"
C
printf 'unqualified-search-registries = ["docker.io"]\n' > conf/registries.conf
printf '{"default":[{"type":"insecureAcceptAnything"}]}\n' > conf/policy.json
# newuidmap and newgidmap are setuid tools that only root installs. For this test, stand-ins map ham's own id only
# (what an unprivileged process may write), and storage.conf ignores the chown errors that leaves.
mkdir -p fake
printf '#!/bin/sh\nprintf "%%s %%s 1\\n" "$2" "$3" > /proc/$1/uid_map\n' > fake/newuidmap
printf '#!/bin/sh\necho deny > /proc/$1/setgroups\nprintf "%%s %%s 1\\n" "$2" "$3" > /proc/$1/gid_map\n' > fake/newgidmap
chmod +x fake/newuidmap fake/newgidmap
cat > bin/podman <<C
#!/bin/sh
export CONTAINERS_CONF=$d/conf/containers.conf CONTAINERS_STORAGE_CONF=$d/conf/storage.conf
export CONTAINERS_REGISTRIES_CONF=$d/conf/registries.conf PATH=$d/fake:$b/usr/local/bin:$b/usr/local/lib/podman:\$PATH
exec $b/usr/local/bin/podman --signature-policy=$d/conf/policy.json "\$@"
C
sed -i 's/--signature-policy=[^ ]* //' bin/podman     # only build/pull take it; set it through the env instead
sed -i "2i export CONTAINERS_POLICY_JSON=$d/conf/policy.json" bin/podman
chmod +x bin/podman
