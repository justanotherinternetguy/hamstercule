#!/bin/sh
# The whole suite as the hub would run it: 16 at once, on a machine with no global git identity.
hostname; nproc; ls -l /bin/sh
echo "git email: $(git config --global user.email || echo none)"
GIT_CONFIG_GLOBAL=/dev/null python3 tests/run.py -j 16 2>&1 | tail -150
