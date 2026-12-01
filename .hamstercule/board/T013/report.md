## What changed

A project that declares an environment now runs every cluster job in that environment's container. The image is built on the executor's own guest.

- **Which environment** (`hamstercule/compute.py`, `container`): the hub decides this when the job is submitted, from the run's `[compute]` section and the names in the job's tar. `[compute] image` names a ready image. `[compute] dockerfile` names a Dockerfile in the job's files. Without either, a `Dockerfile` at the root is used. With none of these, the job runs as it does today. The hub's own offloaded checks and evaluations take the same path. `[compute]` was added to `ws.DEFAULTS` (one line in `hamstercule/ws.py`, outside the declared scope): without it, `load_config` rejects the section that the task text asks for.
- **Placement**: a container job goes only to an executor whose beat reports a runtime. If no executor has ever reported one, submit refuses with a message that points to the setup script, so no job runs without its container by mistake. `Broker.beat` keeps `runtime` and `images`, so `status()` returns them. `finish` stores the job's `image` (`ref`, `id`, `digest`, `hash`, `runtime`) in its result. `panel()` gets an `images` field.
- **Executor** (`hamstercule/executor.py`):
  - It uses the first of `podman` and `docker` it finds, and sends its version and its images with each beat. The image list is refreshed at most once a minute, and after each container job.
  - The build is part of the job's own task-spooler command, so it waits in the guest's queue like any job, and its output starts the job's log. It is guarded by `flock` so that two jobs with the same inputs build only once.
  - The tag is `ham-env:<hash>`. The hash covers the Dockerfile, `.dockerignore`, and every file the COPY/ADD lines take from the context (`copied`, `context_hash`). It errs toward rebuilding: it never skips a needed build.
  - The job runs with `run --rm --name ham-<job> --pull never --network host`. Its files are mounted at the same path and used as the working directory. The run's data directory is mounted where the links point. GPU jobs get `--device nvidia.com/gpu=<index>` (CDI) on Podman, or `--gpus device=<index>` on Docker.
  - On stop or timeout, the container is removed first. If `rm -f` fails, the executor kills the container's PID itself and removes it again. The result's `image` comes from `image inspect`, and the log also prints the image's tag and digest.
- **`ham compute status`** (`cli.py`, status branch only, as the orchestrator allowed): adds an `images (<runtime>): <tag> <digest[:19]>, …` line under each executor that reports images.
- **`deploy/proxmox-cluster-setup.sh executor`** installs rootless Podman (`podman uidmap`). `--no-containers` skips this step.
  - If `ham`'s subordinate ids lie outside the guest's own id map, the script moves them to `10000-65533` and sets `ignore_chown_errors`. This is the case in the LXC guests: they map 65536 ids, and useradd gave `ham` 100000 and up, which was checked on pve1-gpu.
  - It writes `containers.conf` for `ham` (cgroupfs, file events, because the executor runs with no login session), enables linger, and adds a `docker.io` short-name drop-in only if none is set.
  - It checks `podman unshare` and `podman info` as `ham`, with a hint about `nesting=1` if they fail.
  - On GPU guests, it installs `nvidia-container-toolkit` from NVIDIA's apt repository, removes the old OCI hook, writes the CDI spec, and checks `nvidia.com/gpu=0`.
- **Docs**: `deploy/README.md` has a new section, "Jobs in the project's container".
- **Why rootless Podman**: it has no daemon and runs nothing as root. Docker's daemon is root, and membership in its group is root-equivalent. Podman is in Debian 13 and Ubuntu 24.04. Its CDI support gives the card to a rootless container without NVIDIA's runtime hook. In the test below, rootless Podman with native overlay ran as `ham` inside the unprivileged Debian 13 LXC. An executor where only Docker is installed uses Docker.

## How it was checked

All runs were on the cluster with `ham compute run`. Nothing ran on this laptop.

- **Guest probe** (`files/probe.sh`) on pve1-gpu (Debian 13 LXC) and pve1-cpu (Ubuntu 24.04): neither has podman or docker. In the LXC, `uid_map` is `0 100000 65536` while `/etc/subuid` gives `ham:100000:65536`, which lies outside that map. This is why the setup script moves the range.
- **End-to-end test on pve1-gpu** (`files/e2e/`, log in `files/e2e-pve1-gpu.log`): **13/13 passed**. Podman is not installed on any guest, and I did not run the setup script. So the test unpacks a static rootless Podman 6.2.1 into the job's scratch folder, with stand-in `newuidmap`/`newgidmap` that map only `ham`'s own id. The test runs a test hub (the tests' `BoardTeam`), the real `Executor` with that Podman, and its own task-spooler queue. It checked:
  - Submit was refused before any executor had a runtime.
  - The first job built `ham-env:7e4f…` on the guest, ran in it (it read the file the Dockerfile copied), exited 0, sent back its output file, and its result carried `"digest": "sha256:6c63a18f…"`.
  - A second job, after a change to a file the Dockerfile does not copy, did not rebuild and had the same digest.
  - A third job, after a change to a copied file, rebuilt and had a new digest.
  - A running job was the container `ham-<job>`. After cancel, no container was left. The first two attempts failed this check: `podman rm -f` returned "given PID did not die within timeout". The PID-kill fallback fixed it.
  - The beat listed both images.
  - `cmd_compute status` printed `images (podman version 6.2.1): localhost/ham-env:73b2… sha256:e405930bbab3, …`.
- **Unit test** in `tests/test_compute_cluster.py`: the COPY/ADD parser and the cache hash (uncopied files do not change it; copied and newly globbed files do), `container()`, and the rule that a container job is placed only where a runtime is.
- **Whole suite**: `python3 tests/run.py -j 16` on pve2-cpu passed 425 tests (`files/suite.log`). `py_compile` and `sh -n` on the setup script also passed.
- **Merge check**: a trial three-way merge of every changed file against fa5d961 (T019 landed, plus T012's change to `cmd_compute status`) had no conflicts.
- **Not checked**:
  - The setup script itself, which the owner runs.
  - A GPU job through CDI: no guest has `nvidia-ctk` yet.
  - The `[compute] image` (pull) path.
  - Docker.
  - Podman 4.9 on the Ubuntu VMs: AppArmor there blocks plain `unshare -U` for `ham`. I expect Ubuntu's podman AppArmor profile to allow it, and the script prints a warning if `podman unshare` fails.

## Worth knowing

- The owner's done-check: after `sh deploy/proxmox-cluster-setup.sh executor --hub …` on one guest, any job of a project with a root `Dockerfile` goes to that guest. `GET /v1/compute/jobs/<id>` then has `image.digest`, and the job's log has a `[ham] runs in ham-env:…, sha256:…` line.
- Once a project has a Dockerfile, its jobs wait for an executor with a runtime. Install the runtime on every guest that should take them, GPU guests included.
- The build counts against the job's timeout. The first job after a Dockerfile change may need a longer `--timeout`.
