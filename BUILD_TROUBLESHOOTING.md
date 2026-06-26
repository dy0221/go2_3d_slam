# Build Troubleshooting

## Symptom: the computer freezes during `colcon build`

The normal build command is:

```bash
colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release
```

On some machines this can make the desktop stop responding or appear frozen.
This is usually caused by parallel compilation exhausting memory.

## What was observed on this machine

The checked machine had:

```text
CPU threads: 20
RAM: 15 GiB
Swap: 0 B
```

`colcon build` uses the parallel executor by default. On a 20-thread machine it
can try to build many packages at the same time. This repository contains many
C++/`ament_cmake` packages, so a clean build can start several compiler
processes at once. With no swap configured, a memory spike can make the system
unresponsive.

## Why it may work on the Go2 but freeze here

This does not necessarily mean the source code only builds on the Go2. The
difference can come from the build environment:

- The Go2 may have fewer CPU threads, so `colcon` starts fewer parallel jobs.
- The Go2 may have swap or zram configured.
- The Go2 build may not have been a clean build, so less code had to compile.
- This machine has more CPU threads but no swap, so the default build can be
  more aggressive and hit peak memory faster.

In short, a faster external PC can freeze because it tries to compile too much
at once.

## Recommended safe build

Use the conservative build wrapper from the workspace root:

```bash
./safe_colcon_build.sh
```

This script keeps the same Release build type but limits parallelism:

- `colcon` builds one package at a time.
- CMake/Make compilation is limited to two jobs.

Equivalent command:

```bash
MAKEFLAGS="-j2 -l2" CMAKE_BUILD_PARALLEL_LEVEL=2 \
colcon build --executor sequential --parallel-workers 1 \
  --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release
```

## If it still freezes

Use a stricter one-job build:

```bash
MAKEFLAGS="-j1 -l1" CMAKE_BUILD_PARALLEL_LEVEL=1 ./safe_colcon_build.sh
```

This will be slower, but it minimizes memory pressure.

## After building

Source the workspace as usual:

```bash
source install/setup.bash
```
