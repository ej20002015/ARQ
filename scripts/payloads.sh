#!/bin/bash
# bld pl [check|write|accept] [payload_regression options]: runs the payload regression tool from the repository root

CONFIG=Release
if [[ "${1,,}" == "dbg" || "${1,,}" == "debug" ]]; then
    CONFIG=Debug
fi
shift || true

MODE=${1:-check}
shift || true

SCRIPT_DIR=$(dirname "$(realpath "$0")")
pushd "$SCRIPT_DIR/.." > /dev/null

".build/bin/$CONFIG/payload_regression" --mode "$MODE" --root . "$@"
ec=$?

popd > /dev/null
exit $ec
