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
```

The first prototype was syntax-checked with:

```bash
python3 -m py_compile src/utilities/waypoint_manager/waypoint_manager/waypoint_manager.py
```

and built with:

```bash
colcon build --packages-select waypoint_manager --symlink-install
```
