#!/bin/sh
set -e
IN=.hamstercule/board/T113/files/_in
TMP=$(mktemp -d)
git -c advice.detachedHead=false clone -q $IN/repo.bundle $TMP/r
PYTHONPATH=$PWD python3 .hamstercule/board/T113/files/example.py $TMP/r $IN/board .hamstercule/board/T113/files/out
rm -rf $TMP
