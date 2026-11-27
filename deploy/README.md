# Hosting a hub

A hub is one long-running process, `ham hub serve`, next to a clone of the project. It needs Python 3.11 or
newer, git, the project's data, and credentials that can push `ham/*` to the shared remote. It runs no model and
needs no GPU; it does run the project's evaluator on every candidate.

Any always-on machine will do: a small VM, a home server, a workstation that stays up.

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
echo 'HAM_PORT=8790' > ~/ham-hub/<run>.env        # one port per run
systemctl --user daemon-reload
systemctl --user enable --now ham-hub@<run>
sudo loginctl enable-linger "$USER"               # keep it running after logout and across reboots
journalctl --user -u ham-hub@<run> -f
```

The hub keeps everything on disk, so a restart loses nothing: leases, the outbox of answers and the run's state
are read back from `.hamstercule/`.

## 3. Let members reach it

The HTTP API authenticates members by bearer token and has no TLS of its own. The status page at `/` asks for a
member's token too (open it once as `/?token=…`), unless `team.public_status` is set. Expose it only on a network you trust, or behind something that adds TLS. Three ways, simplest first:

- **Nothing.** Leave it on localhost. Members use the git bus (`ham hub invite <name>` without `--url`): slower
  hand-offs (one poll interval, 30 s by default), nothing to expose. The status page is then for you alone.
- **A private network.** With Tailscale: `tailscale serve --bg --set-path /ham/<run> http://127.0.0.1:8790`, and
  invite with `--url https://<machine>.<tailnet>.ts.net/ham/<run>`. The hub answers under any path prefix. A
  WireGuard or company VPN works the same way with `HAM_HOST` set to the VPN address.
- **A reverse proxy with TLS** (Caddy, nginx) in front of `127.0.0.1:8790`, if members are on the open internet.
  Add access control for `/` if the status page should not be public.

Members who cannot reach the address fall back to the git bus on their own; `ham join` tells them.

## 4. Invite

```sh
cd ~/ham-hub/<run>
~/hamstercule/bin/ham hub invite <name> --url <address from step 3>
```

Send the person `.hamstercule/local/JOIN-<name>.md` over a private channel. It holds their token.

## Day to day

| To | Run, in the hub's clone |
|---|---|
| see the run | `ham hub status`, or open the address in a browser |
| stop after this round | `ham stop` |
| add budget | `ham extend --rounds 4` |
| carry on after a halt | read `ham status`, fix what it names, `ham resume` |
| replace a member's token | `ham hub invite <name>` again with the same roles |
| update Hamstercule | `git -C ~/hamstercule pull && systemctl --user restart ham-hub@<run>` |
