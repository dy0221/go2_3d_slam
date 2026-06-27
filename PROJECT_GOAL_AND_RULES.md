# Project Goal And Rules

This document records the current working goal and collaboration rules so the
context can be recovered in later sessions.

## Rules

1. Code must not be modified unless the user explicitly allows it.
2. The target runtime entry point is `system_real_robot.sh`.
   - Do not switch the main solution path to
     `system_real_robot_with_route_planner.sh`.
   - Route-planner behavior can be inspected for reference, but the intended
     implementation target is the base real-robot stack launched by
     `system_real_robot.sh`.

## Current Verified State

Running `system_real_robot.sh` on the real Go2 has been confirmed to make the
robot move correctly toward a manually selected goal.

This means the real-robot base stack is already functional at least for the
currently tested goal-driven behavior:

- SLAM starts through `point_lio_unilidar`.
- Terrain analysis and local planning run through the base autonomy stack.
- The robot can physically move toward a goal when launched with
  `system_real_robot.sh`.

## Current Goal

Make the robot actually move to a waypoint when a waypoint is specified while
using `system_real_robot.sh`.

The intended outcome is:

- Launch the real robot with `system_real_robot.sh`.
- Specify a waypoint through the expected waypoint interface.
- The robot follows that waypoint on the real robot.

## Important Context For Future Work

- Start investigation from the `system_real_robot.sh` launch path.
- The main launch file is:
  `src/base_autonomy/vehicle_simulator/launch/system_real_robot.launch`.
- The local planner launch file is:
  `src/base_autonomy/local_planner/launch/local_planner.launch`.
- The route planner launch path should not become the primary solution unless
  the user explicitly changes the goal.
- Before modifying any source, launch, config, or script file, ask the user for
  explicit permission and wait for approval.

## `system_real_robot.sh` Waypoint Flow

The base real-robot stack launched by `system_real_robot.sh` receives waypoint
targets through `/way_point`, not `/goal_point`.

Launch chain:

```text
system_real_robot.sh
  -> ros2 launch vehicle_simulator system_real_robot.launch
    -> include local_planner/launch/local_planner.launch
      -> localPlanner
      -> pathFollower
```

Relevant files:

- `system_real_robot.sh`
- `src/base_autonomy/vehicle_simulator/launch/system_real_robot.launch`
- `src/base_autonomy/local_planner/launch/local_planner.launch`
- `src/utilities/waypoint_rviz_plugin/src/waypoint_tool.cpp`
- `src/base_autonomy/local_planner/src/localPlanner.cpp`
- `src/base_autonomy/local_planner/src/pathFollower.cpp`

### RViz Waypoint Input

The RViz config used by `system_real_robot.sh` is:

```text
src/base_autonomy/vehicle_simulator/rviz/vehicle_simulator.rviz
```

This config uses `waypoint_rviz_plugin/WaypointTool`.

`WaypointTool` is based on RViz's pose-style interaction, so the user can click
and drag a waypoint arrow in RViz. Internally, RViz provides:

```text
x, y, theta
```

However, the current `WaypointTool` publishes only:

```text
/way_point
geometry_msgs/msg/PointStamped
```

The published message contains:

```text
header
point.x
point.y
point.z
```

It does not contain orientation, yaw, or theta.

In the current source, `theta` is accepted by:

```cpp
void WaypointTool::onPoseSet(double x, double y, double theta)
```

but only `x`, `y`, and `z` are copied into the `PointStamped`. The `theta`
argument is not used.

### Local Planner Target Handling

`localPlanner` subscribes to:

```text
/way_point
```

and stores only:

```text
goalX = point.x
goalY = point.y
```

The local planner also subscribes to `/state_estimation` to know the current
robot pose. During planning, it computes the direction from the current robot
position to `goalX, goalY`, then selects a local collision-avoiding path in that
direction.

The generated path is published on:

```text
/path
nav_msgs/msg/Path
```

### Path Following And Robot Motion

`pathFollower` subscribes to:

```text
/path
/state_estimation
/joy
/speed
/stop
```

It follows the local path and publishes:

```text
/cmd_vel
geometry_msgs/msg/TwistStamped
```

For the real robot, it also publishes Unitree sport-mode requests on:

```text
/api/sport/request
unitree_api/msg/Request
```

This is the final command path that physically moves the Go2.

### Why RViz Direction Can Feel Like It Matters

Even though RViz allows selecting a waypoint arrow direction, the current
`system_real_robot.sh` base stack does not use that selected waypoint
orientation.

The robot can still appear to follow a direction because:

- `localPlanner` computes the direction from the robot's current position to the
  waypoint position.
- `pathFollower` turns the robot to follow the selected local path.
- The selected local path has its own heading based on the waypoint position,
  obstacle layout, and current robot pose.

Therefore, any apparent orientation-following behavior is currently caused by
the path direction and controller behavior, not by the RViz waypoint `theta`
value.

### Practical Verification

To verify this behavior at runtime, echo the waypoint topic while selecting the
same waypoint position with different RViz arrow directions:

```bash
ros2 topic echo /way_point
```

Expected result: the message changes only by `point.x`, `point.y`, and
`point.z`. There is no orientation/yaw field in the message.

## Topic-Based Waypoint Manager Prototype

A lightweight prototype package was added at:

```text
src/utilities/waypoint_manager
```

This is intentionally placed under `src/utilities` because it is a thin control
layer above the existing base autonomy stack. It does not replace or modify
`localPlanner`, `pathFollower`, or `system_real_robot.sh`.

Package type:

```text
ament_python
```

Runtime executable:

```text
ros2 run waypoint_manager waypoint_manager
```

The prototype provides this topic-level interface:

Input:

```text
/waypoint_goal
geometry_msgs/msg/PointStamped
```

Internal output to the existing autonomy stack:

```text
/way_point
geometry_msgs/msg/PointStamped

/joy
sensor_msgs/msg/Joy
```

Monitoring inputs:

```text
/state_estimation
nav_msgs/msg/Odometry

/cmd_vel
geometry_msgs/msg/TwistStamped
```

Status outputs:

```text
/waypoint_reached
std_msgs/msg/Bool

/waypoint_distance
std_msgs/msg/Float32

/waypoint_status
std_msgs/msg/String
```

The manager republishes the active `/waypoint_goal` to `/way_point` at a fixed
rate and computes distance to the target using `/state_estimation`.

It also publishes a `/joy` message matching the RViz `WaypointTool` navigation
command while a waypoint is active. This is required because `/way_point` alone
sets the target position, but the existing `localPlanner` and `pathFollower`
also need joystick/autonomy input to produce nonzero `/cmd_vel`.

Default active navigation joy message:

```text
axes:    [0.0, 0.0, -1.0, 0.0, 1.0, 1.0, 0.0, 0.0]
buttons: [0,   0,   0,    0,   0,   0,   0,   1,   0, 0, 0]
```

After arrival, the manager publishes stop joy messages because simply stopping
`/joy` publication can leave `pathFollower` with the last forward joystick
input. Stop joy uses:

```text
axes[4] = 0.0
```

The number of stop joy messages is controlled by `stop_joy_publish_count`.

Default arrival condition:

```text
XY distance to target <= 0.5 m for at least 0.5 seconds
```

This can be configured with parameters:

```text
xy_tolerance
hold_time
z_tolerance
require_stop
publish_rate
publish_joy
joy_topic
joy_speed_axis
joy_yaw_axis
stop_joy_publish_count
```

The first prototype was syntax-checked with:

```bash
python3 -m py_compile src/utilities/waypoint_manager/waypoint_manager/waypoint_manager.py
```

and built with:

```bash
colcon build --packages-select waypoint_manager --symlink-install
```

## Verified Topic-Based Operation

The topic-based waypoint flow was tested on the real Go2 setup.

### Key Finding

Publishing only `/way_point` is not sufficient in the current base autonomy
stack. The waypoint target is received, but `/cmd_vel` can remain zero because
the existing `localPlanner` and `pathFollower` also depend on joystick/autonomy
input.

This was confirmed by publishing:

```text
/waypoint_goal -> waypoint_manager -> /way_point
```

and observing:

```text
/way_point published correctly
/waypoint_reached stayed false
/cmd_vel stayed all zeros
```

Manually publishing the same `/joy` message used by the RViz `WaypointTool`
caused the robot to move:

```bash
ros2 topic pub --once /joy sensor_msgs/msg/Joy \
  "{axes: [0.0, 0.0, -1.0, 0.0, 1.0, 1.0, 0.0, 0.0], buttons: [0,0,0,0,0,0,0,1,0,0,0]}"
```

Therefore, `waypoint_manager` was updated to automatically publish `/joy` while
a waypoint is active.

### Confirmed Current Behavior

After updating `waypoint_manager` to publish both `/way_point` and `/joy`, the
robot moved correctly from a topic-only waypoint command. This confirms that
RViz is not required for waypoint execution when using the manager.

Current working flow:

```text
/waypoint_goal
  -> waypoint_manager
    -> /way_point
    -> /joy
      -> localPlanner
      -> pathFollower
      -> /cmd_vel
      -> /api/sport/request
      -> Go2 moves
```

### Commands Used For Verification

Build only the manager package:

```bash
colcon build --packages-select waypoint_manager --symlink-install
source install/setup.bash
```

Run the robot stack without RViz:

```bash
./system_real_robot_no_rviz.sh
```

Run the waypoint manager:

```bash
ros2 run waypoint_manager waypoint_manager
```

The updated manager log should include `joy=/joy`:

```text
Waypoint manager ready: /waypoint_goal -> /way_point, joy=/joy, odom=/state_estimation
```

Send a waypoint command:

```bash
ros2 topic pub --once /waypoint_goal geometry_msgs/msg/PointStamped \
  "{header: {frame_id: 'map'}, point: {x: 1.0, y: 0.0, z: 0.0}}"
```

Monitor arrival and distance:

```bash
ros2 topic echo /waypoint_reached
ros2 topic echo /waypoint_distance
ros2 topic echo /waypoint_status
```

Monitor whether the base stack is producing motion commands:

```bash
ros2 topic echo /cmd_vel
```

### Current Position Check On Foxy

On ROS 2 Foxy, this field-specific echo command may fail:

```bash
ros2 topic echo --once /state_estimation pose.pose.position
```

Use the full message instead:

```bash
ros2 topic echo --once /state_estimation
```

Then read:

```text
pose:
  pose:
    position:
      x: ...
      y: ...
      z: ...
```

or filter with:

```bash
ros2 topic echo --once /state_estimation | grep -A 4 "position:"
```

## Topic-Based Waypoint Sequence Runner

A sequence runner was added to run a fixed list of competition waypoints above
the topic-based `waypoint_manager`.

New files:

```text
src/utilities/waypoint_manager/waypoint_manager/waypoint_sequence_runner.py
src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

`setup.py` was updated so the runner can be launched with:

```bash
ros2 run waypoint_manager waypoint_sequence_runner
```

### Intended Layering

The runner does not publish directly to the base autonomy stack. It sends goals
to the existing manager:

```text
competition_waypoints.yaml
  -> waypoint_sequence_runner
    -> /waypoint_goal
      -> waypoint_manager
        -> /way_point
        -> /joy
          -> localPlanner/pathFollower
```

This keeps the single-waypoint execution and arrival checking in
`waypoint_manager`, while `waypoint_sequence_runner` only decides which waypoint
to send next.

### Waypoint File Format

Example:

```yaml
waypoints:
  - name: wp1
    x: 1.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.5

  - name: wp2
    x: 2.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.5
```

The coordinates are absolute map-frame coordinates. This matches the current
`/way_point` behavior.

### Runner Behavior

The runner:

- Loads the YAML waypoint list.
- Publishes the current target on `/waypoint_goal`.
- Waits for `/waypoint_reached == true`.
- Ignores reached messages for `min_travel_time` seconds after sending a new
  target to reduce stale-topic false positives.
- Waits `wait_after_reached` seconds if configured.
- Sends the next waypoint.
- Publishes progress text on `/waypoint_sequence_status`.

Default runner parameters:

```text
waypoint_file: required
goal_topic: /waypoint_goal
odom_topic: /state_estimation
reached_topic: /waypoint_reached
distance_topic: /waypoint_distance
sequence_status_topic: /waypoint_sequence_status
frame_id: map
coordinate_mode: map
start_delay: 1.0
min_travel_time: 1.0
republish_goal_count: 3
republish_goal_period: 0.2
loop: false
auto_start: true
```

### Example Execution

Terminal 1:

```bash
./system_real_robot_no_rviz.sh
```

Terminal 2:

```bash
ros2 run waypoint_manager waypoint_manager
```

Terminal 3:

```bash
ros2 run waypoint_manager waypoint_sequence_runner --ros-args \
  -p waypoint_file:=/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

Monitor sequence progress:

```bash
ros2 topic echo /waypoint_sequence_status
```

The runner was checked with Python compilation and the package was rebuilt:

```bash
python3 -m py_compile \
  src/utilities/waypoint_manager/waypoint_manager/waypoint_sequence_runner.py

colcon build --packages-select waypoint_manager --symlink-install
```

### Verified Sequence Runner Operation

The sequence runner was tested on the real Go2 setup with two waypoints.

Observed runner log:

```text
loaded 2 waypoint(s) from .../competition_waypoints.yaml
sent 1/2 wp1 x=1.000 y=0.000 z=0.000
reached wp1 distance=0.323
sent 2/2 wp2 x=-1.000 y=0.000 z=0.000
reached wp2 distance=0.364
sequence complete
```

This confirms the complete topic-based sequence flow works:

```text
waypoint_sequence_runner
  -> /waypoint_goal
  -> waypoint_manager
  -> /way_point + /joy
  -> localPlanner/pathFollower
  -> Go2 moves
  -> /waypoint_reached
  -> next waypoint
  -> sequence complete
```

The `distance=0.323` and `distance=0.364` values are acceptable with the current
default `waypoint_manager` arrival tolerance:

```text
xy_tolerance = 0.5 m
```

Therefore, the current system can run a fixed competition waypoint list without
RViz, assuming the waypoint coordinates are recorded in the same map frame from
the same starting location.

Important reminder:

- Waypoint coordinates are absolute map-frame coordinates, not relative
  distances.
- `x=1.0, y=0.0` means "go to map coordinate `(1.0, 0.0)`", not "move forward
  1 meter from the current pose".
- For competition use, record `/state_estimation` positions at desired points
  and place those absolute coordinates into `competition_waypoints.yaml`.

### Initial-Origin Coordinate Mode

`waypoint_sequence_runner` also supports interpreting YAML coordinates relative
to the robot pose at runner startup:

```bash
ros2 run waypoint_manager waypoint_sequence_runner --ros-args \
  -p waypoint_file:=/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml \
  -p coordinate_mode:=initial
```

In this mode, the runner waits for `/state_estimation`, stores the first pose as
the origin, and transforms each YAML waypoint into a map-frame goal before
publishing `/waypoint_goal`.

Transform:

```text
map_x = origin_x + cos(origin_yaw) * local_x - sin(origin_yaw) * local_y
map_y = origin_y + sin(origin_yaw) * local_x + cos(origin_yaw) * local_y
map_z = origin_z + local_z
```

This transform was checked with simple cases:

```text
yaw 0 deg:   local forward x=1 -> map +x
yaw 90 deg:  local forward x=1 -> map +y
yaw 90 deg:  local left y=1    -> map -x
yaw 180 deg: local forward x=1 -> map -x
```

Use this mode when the waypoint file should describe the course relative to the
robot's initial starting pose instead of absolute SLAM/map coordinates.
