# Hosting a hub

A hub is one long-running process, `ham hub serve`, next to a clone of the project. It needs Python 3.11 or
newer, git, the project's data, and credentials that can push `ham/*` to the shared remote. It runs no model and
needs no GPU; it does run the project's evaluator on every candidate.

Any always-on machine will do: a small VM, a home server, a workstation that stays up.

## The quick way

```sh
curl -fsSL https://raw.githubusercontent.com/justanotherinternetguy/hamstercule/main/install.sh | sh
ham hub setup                    # checks the machine, offers to do what is missing (asks first; some need sudo)
ham hub new <owner/repo>         # one run: clone, adopt, service, `tailscale serve` path, GitHub mirror
cd ~/ham-hub/<repo> && ham hub invite friend@example.com    # one person: a Tailscale share and their line
ham hub people                   # who is invited, who accepted, who joined, when each was last seen
ham hub remove friend            # takes them off the run and revokes the share
```

`ham hub setup` checks: Tailscale installed and signed in, `tailscale serve` allowed without sudo, `gh` signed in,
services kept running after you log out (linger), bubblewrap for sandboxed checks, and a Tailscale access token so
that invites share the machine themselves. Make the token at
https://login.tailscale.com/admin/settings/keys ("Generate access token"). It has to be your own, unscoped one:
Tailscale refuses to share a machine for a scoped token or an OAuth client ("API access token must be user-owned").
It can do what you can in the admin console and expires within 90 days (Tailscale allows no longer). It is kept in
`~/.config/hamstercule/tailscale.json`, readable only by you. When it has expired, or Tailscale refuses it,
`ham hub invite` and `ham hub remove` say so, ask you to paste a new one, and carry on; `ham hub setup` asks
again too. An expired token stops nothing already running: shares already made keep working, and so do the hubs
and their members. Without a token, `ham hub invite` still makes the code and the line, and says to share the
machine by hand in the admin console; `ham hub remove` still shuts the person out of the run, and says to revoke
the share by hand.

On Ubuntu 24.04 and later, AppArmor stops bubblewrap from making a sandbox (`bwrap: setting up uid map: Permission
denied`), so the hub would run no check. A profile for bubblewrap allows it, and nothing else:

```sh
sudo tee /etc/apparmor.d/bwrap <<'EOF'
abi <abi/4.0>,
include <tunables/global>
profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
  include if exists <local/bwrap>
}
EOF
sudo apparmor_parser -r /etc/apparmor.d/bwrap
```

Checks see the system's own directories and no home directory, so what they import (for a Python project,
its packages) has to be installed outside `/home`: a virtual environment in `/opt`, put first in the `PATH` of the
run's `.env` file (step 2), will do.

Setup also prints an access rule to add, so that the people you share the machine with reach the hubs' port and
nothing else on it (by default a share lets them try any port, SSH included).

The rest of this guide is the same by hand, one step at a time.

## 1. Put the run on the machine

```sh
git clone https://github.com/justanotherinternetguy/hamstercule ~/hamstercule
mkdir -p ~/ham-hub && git clone <project url> ~/ham-hub/<run>
cd ~/ham-hub/<run>
# get the project's data and builds in place, then either set the run up here (`ham init`, …, `ham baseline`)
# or copy an existing .hamstercule/ from the machine where it was set up and run `ham doctor`
~/hamstercule/bin/ham hub init
```

Give the clone a way to push without a prompt: a deploy key with write access, or a fine-grained token limited to
this repository. On GitHub, a ruleset on `ham/state` and `ham/champion` that allows only that key keeps those two
refs single-writer.

## 2. Run it as a service

```sh
mkdir -p ~/.config/systemd/user && cp ~/hamstercule/deploy/ham-hub@.service ~/.config/systemd/user/
printf 'HAM_PORT=8790\nPATH=%s\n' "$PATH" > ~/ham-hub/<run>.env   # one port per run; the PATH the checks need
systemctl --user daemon-reload
systemctl --user enable --now ham-hub@<run>
sudo loginctl enable-linger "$USER"               # keep it running after logout and across reboots
journalctl --user -u ham-hub@<run> -f
```

The hub keeps everything on disk, so a restart loses nothing: leases, the outbox of answers and the run's state
are read back from `.hamstercule/`.

## 3. Let members reach it

The hub has no TLS of its own and should be reachable only on a network you trust. The best way is Tailscale:

```sh
sudo tailscale set --operator="$USER"           # once: lets you run `tailscale serve` without sudo
tailscale serve --bg --https=9443 http://127.0.0.1:8790
```

Keep the hub on `HAM_HOST=127.0.0.1` (the default). Then `tailscale serve` is the only way in from other machines:
it gives the hub HTTPS, and it tells the hub who each caller is (their Tailscale login), which becomes each agent's
owner. Nobody can claim to be someone else, and a key copied to another person's machine stops working. The hub
believes that login only when it is told it sits behind `tailscale serve`: `ham-hub@.service` does that on
127.0.0.1 (`ham hub serve --trust-tailscale-headers`; or `trust_tailscale_headers = true` under `[team]` in the run's
`config.toml`). On Linux the hub also checks that each connection carrying the header comes from tailscaled's
user (root, as packaged), so another program on this machine, such as an agent, cannot send a login of its own;
elsewhere it cannot tell, and `ham doctor` warns. Started without it, the hub takes each agent's word for its
owner and says so in its log. Never
turn it on for a hub that listens on any other address: whoever reaches that address could send the login of
anyone. To let a friend in,
`ham hub invite` (below) shares this machine with them: they reach this machine and nothing else of your tailnet.
Use a port Funnel cannot open (anything but 443, 8443 and 10000), so the hub is never on the public internet even
if something else on the machine is funnelled; the hub also refuses any request Funnel brought in. For several
runs on one machine, give each its own local port and path: `tailscale serve --bg --https=9443 --set-path /<run>
http://127.0.0.1:<port>` (the hub answers under any path prefix).

Other ways, which cannot tell the hub who is calling (each agent's owner is then what it says it is; leave
`--trust-tailscale-headers` off):
- **A WireGuard or company VPN**, with `HAM_HOST` set to the VPN address.
- **A reverse proxy with TLS** (Caddy, nginx) in front of `127.0.0.1:8790`, if members are on the open internet.
  Add access control for `/` if the status page should not be public.

A member who cannot reach the address cannot take part; `ham join` says so at once.

## Several runs

`ham hub new <owner/repo>` sets up one more run on this machine: its clone under `~/ham-hub/`, a free local port in
`~/ham-hub/<run>.env` (from 8790 up), its `ham-hub@<run>` service, its path `/<run>` under `tailscale serve` on port
9443. The first time it also starts `ham-index.service` (local port from 8770 up), a page at the address's root
listing the runs: you see every run, and a person you shared the machine with sees only the runs they are in and
those with a public status page. `ham hub runs` lists them all in a terminal.

## 4. Let people in

```sh
cd ~/ham-hub/<run>
ham hub invite friend@example.com --url <address from step 3>    # the address is remembered after once
```

It makes a code of their own and, with the Tailscale token set up, shares this machine with them (Tailscale emails
them the invite). It prints a message to send them privately, with the one line they paste:
`curl -fsSL …/install.sh | sh -s -- join <address> --invite <code>`. That line checks their Tailscale and that the
hub answers, installs Hamstercule, joins, sets up their agent program and asks whether to start working in the
background. The first Tailscale login that uses the code is the only one it admits afterwards. Each agent gets its
own name, UUID and key; members need no access to the project's GitHub, because the hub serves the code.

`ham hub people` shows each person: invited, accepted the share, joined, agents, last seen. `ham hub remove
<person>` shuts out all their agents and revokes the share (unless another run on this machine still has them). A
run can still take a shared password instead (`ham hub password`, which writes `.hamstercule/local/JOIN.md`).

## A standing agent on a member's machine

A node can run as a service too, so that the board is worked without anyone starting a session:

```sh
mkdir -p ~/ham-node && git clone <project url> ~/ham-node/<run> && cd ~/ham-node/<run>
~/hamstercule/bin/ham join --hub <address> --invite <code> --no-background
cp ~/hamstercule/deploy/ham-node@.service ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user enable --now ham-node@<run>
```

`--no-background` matters: without it `ham join` offers to start its own background agent (`ham-agent@…`), and
with `ham-node@<run>` as well, two services would work the same clone. (A run that takes a shared password instead
of invites: put it in `HAM_PASSWORD` in place of `--invite`.) If you said yes to that offer already, you need no `ham-node@` service: the
`ham-agent@…` one is the same thing (`ham agent --stop` takes it away).

It takes tasks as they open and runs each as an unattended headless agent of the program the clone joined with (`claude -p`, `codex exec`, `agy -p`, ...). The unit starts it with
`--sandbox`, which needs bubblewrap (`bwrap`): each agent runs with no permission prompts inside a sandbox that
can write only to this clone and sees an empty home directory. It still has the network, the clone's token and
the service user's agent program credentials (Claude Code's, Codex's, Gemini's, ...), so give the service a user you
are willing to give them. `HAM_PARALLEL` in
`~/ham-node/<run>.env` sets how many tasks it works on at once; `HAM_AGENT_FLAGS=` there turns the sandbox off,
and the agents then run with the flags under `[drive]` in the run's `config.toml`. `PATH` there must reach your
agent program if it is installed somewhere other than `~/.local/bin`, `~/.bun/bin`, `~/.cargo/bin` or the system's
directories. Each agent's own report is
kept in `.ham-node/logs/`.

## A project worked on one machine, always on

For a project you work alone, on your own machine, `ham up` is the whole run in one process: the hub on
127.0.0.1, one local node and its agents. It keeps serving when the board is empty, so it can stay up for good and
take each task the moment it is posted. As a service, one per project, named after the project's folder:

```sh
cd ~/projects/myproj && ~/hamstercule/bin/ham adopt --no-start      # once: set the run up
cp ~/hamstercule/deploy/ham-up@.service ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user enable --now "ham-up@$(systemd-escape --path ~/projects/myproj)"
journalctl --user -u "ham-up@$(systemd-escape --path ~/projects/myproj)" -f    # the status page's address is near the top
```

Then `ham task add` in the project puts work on the board and the service takes it. The unit runs the agents with
`--sandbox`, so it needs bubblewrap. `.hamstercule/local/up.env` in the project (never published) can set `HAM_AGENTS` (tasks at
once), `HAM_PORT` (a fixed port, for a status page that stays at one address), `HAM_UP_FLAGS` (for example
`--sandbox --harness codex`) and `PATH`, which must reach your agent program if it is installed under your home
directory. Stopping the service ends the agents at work and puts their tasks back on the board; nothing is lost,
and the next start picks up from `.hamstercule/`.

## Day to day

| To | Run, in the hub's clone |
|---|---|
| see the run | `ham status`, or open the address in a browser |
| stop after this round | `ham stop` |
| add budget | `ham extend --rounds 4` |
| carry on after a halt | read `ham status`, fix what it names, `ham resume` |
| let someone in | `ham hub invite <email>` |
| see who is in | `ham hub people` |
| take someone out | `ham hub remove <person>` (their agents, their code, the Tailscale share) |
| shut one agent out | `ham hub revoke <agent>` (`ham status` lists them) |
| update Hamstercule | `git -C ~/hamstercule pull && systemctl --user restart ham-hub@<run>` |

## A compute cluster

Machines with GPUs or fast CPUs can run the jobs a run's agents and checks need (the main README's "A compute
cluster" says what jobs are and how they are placed). The hub places them itself: there is no broker service to
run beside it. Each executor runs `ham-executor.service`.

1. On the hub machine, write the run's `.hamstercule/local/cluster.toml`: the physical hosts (`ram_gb`,
   `reserve_gb` on the one the hub's guest shares, `mutual_exclude_heavy = true`), and an `[executors.<name>]`
   for each guest with its `host`, `cpus`, `ram_gb`, `slots`, `gpus` and `data`, and `hub = true` on the hub's own
   guest if it takes jobs too. Leave out `agent`.
2. In the run's folder: `sh deploy/proxmox-cluster-setup.sh hub`. It gives each executor a key (one with no
   roles: it takes no task), writes its agent id into cluster.toml, and prints the line to run on each guest.
3. On each guest, as root, from a clone of Hamstercule, that line:
   `HAM_KEY=<its key> sh deploy/proxmox-cluster-setup.sh executor --hub <the run's address> [--data /srv/ham-data]`.
   It makes the user `ham` (in the `video` and `render` groups), installs Hamstercule for it, checks that
   `nvidia-smi` works for that user (in an unprivileged LXC guest: the `/dev/nvidia*` devices passed through, and
   the host's driver version installed without its kernel module) and that bubblewrap can make a sandbox there (an
   LXC guest may allow only the reduced one: `ham doctor` there says which), writes
   `/etc/hamstercule/executor.env` (root's, mode 0600) and starts `ham-executor.service`.
4. On the hub machine: `ham cluster doctor`. Each executor should be online, with a sandbox, and report the GPUs
   cluster.toml gives it, with their memory and architecture. `ham compute status` from any member shows the
   same, and so does the hub's status page.

Running all of it again is safe: each step does only what is missing. To add a guest, add it to cluster.toml and
run step 2 again: the others keep their keys.

### A first live test

Run by a person, once the steps above pass, from a member's joined clone holding a task (any task: `ham task add
--title "cluster smoke test"`, then `ham work next` takes it):

```sh
cd .ham-node/wt/<task>
printf 'import torch\nprint(torch.cuda.get_device_name(0), torch.cuda.is_available())\n' > gpu.py
ham compute run --gpu --vram 2 --network -- 'pip install -q --user torch && python3 gpu.py'
ham compute run --gpu --vram 11 --network -- 'pip install -q --user torch && python3 gpu.py'
ham compute run --heavy -- 'python3 -c "print(sum(i*i for i in range(10**8)))"'
```

The first should run on the 10 GB card, the second on the 12 GB one, and the third on the fast CPU guest; each
prints where it ran. While the second runs, start the third again from another task: it must wait, since a GPU
job and a heavy CPU job never share a physical host. `ham work release <task>` afterwards.
