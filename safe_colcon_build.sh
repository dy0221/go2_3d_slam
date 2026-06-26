#!/usr/bin/env bash
set -euo pipefail

# Conservative build settings for machines that freeze during parallel colcon
# builds, especially systems with no swap configured.
export MAKEFLAGS="${MAKEFLAGS:--j2 -l2}"
export CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-2}"

colcon build \
  --executor sequential \
  --parallel-workers 1 \
  --symlink-install \
  --cmake-args -DCMAKE_BUILD_TYPE=Release "$@"
