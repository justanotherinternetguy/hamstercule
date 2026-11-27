# Hosting a hub

A hub is one long-running process, `cog hub serve`, next to a clone of the project. It needs Python 3.11 or
newer, git, the project's data, and credentials that can push `cog/*` to the shared remote. It runs no model and
needs no GPU; it does run the project's evaluator on every candidate.

Any always-on machine will do: a small VM, a home server, a workstation that stays up.

## 1. Put the run on the machine

```sh
git clone https://github.com/justanotherinternetguy/hamstercule ~/hamstercule
mkdir -p ~/cog-hub && git clone <project url> ~/cog-hub/<run>
cd ~/cog-hub/<run>
# get the project's data and builds in place, then either set the run up here (`cog init`, …, `cog baseline`)
# or copy an existing .cogentic/ from the machine where it was set up and run `cog doctor`
~/hamstercule/bin/cog hub init
```

Give the clone a way to push without a prompt: a deploy key with write access, or a fine-grained token limited to
this repository. On GitHub, a ruleset on `cog/state` and `cog/champion` that allows only that key keeps those two
refs single-writer.

## 2. Run it as a service

```sh
mkdir -p ~/.config/systemd/user && cp ~/hamstercule/deploy/cog-hub@.service ~/.config/systemd/user/
echo 'COG_PORT=8790' > ~/cog-hub/<run>.env        # one port per run
systemctl --user daemon-reload
systemctl --user enable --now cog-hub@<run>
sudo loginctl enable-linger "$USER"               # keep it running after logout and across reboots
journalctl --user -u cog-hub@<run> -f
```

The hub keeps everything on disk, so a restart loses nothing: leases, the outbox of answers and the run's state
are read back from `.cogentic/`.

## 3. Let members reach it

The HTTP API authenticates members by bearer token and has no TLS of its own, and the status page at `/` needs no
token. Expose it only on a network you trust, or behind something that adds TLS. Three ways, simplest first:

- **Nothing.** Leave it on localhost. Members use the git bus (`cog hub invite <name>` without `--url`): slower
  hand-offs (one poll interval, 30 s by default), nothing to expose. The status page is then for you alone.
- **A private network.** With Tailscale: `tailscale serve --bg --set-path /cog/<run> http://127.0.0.1:8790`, and
  invite with `--url https://<machine>.<tailnet>.ts.net/cog/<run>`. The hub answers under any path prefix. A
  WireGuard or company VPN works the same way with `COG_HOST` set to the VPN address.
- **A reverse proxy with TLS** (Caddy, nginx) in front of `127.0.0.1:8790`, if members are on the open internet.
  Add access control for `/` if the status page should not be public.

Members who cannot reach the address fall back to the git bus on their own; `cog join` tells them.

## 4. Invite

```sh
cd ~/cog-hub/<run>
~/hamstercule/bin/cog hub invite <name> --url <address from step 3>
```

Send the person `.cogentic/local/JOIN-<name>.md` over a private channel. It holds their token.

## Day to day

| To | Run, in the hub's clone |
|---|---|
| see the run | `cog hub status`, or open the address in a browser |
| stop after this round | `cog stop` |
| add budget | `cog extend --rounds 4` |
| carry on after a halt | read `cog status`, fix what it names, `cog resume` |
| replace a member's token | `cog hub invite <name>` again with the same roles |
| update Hamstercule | `git -C ~/hamstercule pull && systemctl --user restart cog-hub@<run>` |
