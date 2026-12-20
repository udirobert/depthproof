#!/bin/sh
# Terminal demo used for the submission video. It intentionally exercises both
# clean input and malformed input; individual validate/diff commands may exit
# non-zero, so each is separated by an echoed shell-neutral barrier.
set -u
cd "$(dirname "$0")/.."

show() {
    printf '\n\033[1m$ %s\033[0m\n' "$*"
    "$@"
    status=$?
    printf '[exit %s]\n' "$status"
}

show python3 -m depthproof validate fixtures/pair/reference.las
show python3 -m depthproof validate fixtures/wrapped/valid_wrapped.las
show python3 -m depthproof validate fixtures/wvges/4700101200-excerpt.las
show python3 -m depthproof validate fixtures/public/sample_v20_wrapped.las
show python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las
show python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las --tolerance 0.5
printf '\n\033[1m$ python3 test_all.py\033[0m\n'
python3 test_all.py 2>&1 | tail -5
printf '\nDemo complete.\n'
