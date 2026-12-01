## What changed

Added `-f` to the cached workspace removal in `strip_workspace` and `Hub.track_upstream`. Both operate on throwaway indexes, so differing hub working files no longer prevent removal. Production changes are limited to the two requested files.

## How it was checked

Ran `files/probe.py` through `ham compute run`, job `J0aa738d7a21d` on `pve1-gpu`; all three checks passed (see `files/probe.log`). The probe reproduced the original staged-content refusal without `-f`, verified both fixed paths remove workspace entries while preserving code, the hub working file and normal index, and completed a board submission containing a differing `files/check.sh` with its code landed. All probe repositories were temporary.

`git diff --check` passed. The full suite was left for the hub as instructed.
