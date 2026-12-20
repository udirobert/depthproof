#!/bin/sh
# Terminal demo used for the submission video. Arc: clean validation ->
# wrapped mode -> real-world excerpt -> batch scan with visual dashboard ->
# malformed input strictness -> semantic diff. Individual commands may exit
# non-zero by design, so each is separated by an echoed [exit N] barrier.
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
REPORTS="$(mktemp -d)"
show python3 -m depthproof scan fixtures --recursive --reports "$REPORTS"
printf 'intake dashboard: %s/index.html\n' "$REPORTS"
show python3 -m depthproof validate fixtures/public/sample_v20_wrapped.las
show python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las
show python3 -m depthproof diff fixtures/pair/reference.las fixtures/pair/candidate.las --tolerance 0.5
printf '\n\033[1m$ python3 test_all.py\033[0m\n'
python3 test_all.py 2>&1 | tail -5
printf '\nDemo complete.\n'
