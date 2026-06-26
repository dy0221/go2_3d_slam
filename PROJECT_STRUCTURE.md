# Project Structure

This repository is a ROS 2 workspace for the Unitree Go2 autonomy stack. It
combines LiDAR-inertial SLAM, terrain analysis, local collision avoidance,
waypoint following, optional route planning, Unity simulation support, and
Unitree-specific utilities.

## Top-Level Entry Points

- `README.md`: Original setup and operation guide.
- `system_simulation.sh`: Starts the Unity simulation binary, sources
  `install/setup.bash`, then launches `vehicle_simulator system_simulation.launch`.
- `system_simulation_with_route_planner.sh`: Simulation stack plus FAR planner.
- `system_real_robot.sh`: Real Go2 stack with SLAM and base autonomy.
- `system_real_robot_with_route_planner.sh`: Real Go2 stack plus FAR planner.
- `unitree_setup.sh`: Unitree/DDS environment setup helper.
- `waypoints_recorded.json`: Recorded waypoint data.

## Source Layout

All ROS packages live under `src`.

```text
src/
  slam/
    point_lio_unilidar/
  base_autonomy/
    local_planner/
    terrain_analysis/
    terrain_analysis_ext/
    sensor_scan_generation/
    vehicle_simulator/
    visualization_tools/
    waypoint_example/
  route_planner/
    far_planner/
    graph_decoder/
    visibility_graph_msg/
    boundary_handler/
  utilities/
    unitree_pkgs/
    calibrate_imu/
    ROS-TCP-Endpoint/
    transform_sensors/
    waypoint_rviz_plugin/
    goalpoint_rviz_plugin/
    teleop_rviz_plugin/
    teleop_rviz_plugin_plus/
```

## Main Subsystems

### SLAM

Path: `src/slam/point_lio_unilidar`

Point-LIO based LiDAR-inertial SLAM for Unitree L1 LiDAR. The real-robot
system uses `launch/mapping_utlidar.launch`, which starts:

- `transform_sensors transform_everything`
- `point_lio_unilidar pointlio_mapping`

Important remaps:

- `/cloud_registered` -> `/registered_scan`
- `/aft_mapped_to_init` -> `/state_estimation`

### Base Autonomy

Path: `src/base_autonomy`

This is the local navigation stack.

- `local_planner`: Builds local paths and follows them.
  - Executables: `localPlanner`, `pathFollower`
  - Launch: `launch/local_planner.launch`
- `terrain_analysis`: Produces the local terrain/obstacle map.
  - Executable: `terrainAnalysis`
- `terrain_analysis_ext`: Produces extended-scale terrain analysis.
  - Executable: `terrainAnalysisExt`
- `sensor_scan_generation`: Generates sensor-frame scan data from registered
  scan/map data.
  - Executable: `sensorScanGeneration`
- `vehicle_simulator`: Simulation node, image republisher, and top-level launch
  orchestration.
  - Executables: `vehicleSimulator`, `sim_image_repub`
- `visualization_tools`: RViz visualization helpers.
- `waypoint_example`: Example node for publishing waypoint/boundary data.

### Route Planner

Path: `src/route_planner`

Optional long-range planning layer based on FAR Planner.

- `far_planner`: Main FAR planner node.
  - Executable: `far_planner`
  - Launch: `launch/far_planner.launch`
- `graph_decoder`: Decodes/bridges visibility graph messages.
  - Executable: `graph_decoder`
- `visibility_graph_msg`: Custom visibility graph messages.
  - Messages: `Graph.msg`, `Node.msg`
- `boundary_handler`: Boundary graph extraction/handling.

The FAR planner launch remaps:

- `/odom_world` -> `/state_estimation`
- `/terrain_cloud` -> `/terrain_map_ext`
- `/scan_cloud` -> `/terrain_map`
- `/terrain_local_cloud` -> `/registered_scan`

### Utilities

Path: `src/utilities`

- `unitree_pkgs/unitree_go`: Unitree Go2 message definitions.
- `unitree_pkgs/unitree_api`: Unitree API message definitions.
- `unitree_pkgs/go2_sport_api`: Go2 sport-mode command bridge.
  - Executable: `vel_ctrl`
- `unitree_pkgs/go2_h264_repub`: Republishes Go2 H.264 camera stream as ROS
  images.
  - Executable: `go2_h264_repub`
- `calibrate_imu`: IMU calibration for the L1 LiDAR IMU.
  - Executable: `calibrate_imu`
- `ROS-TCP-Endpoint`: Unity ROS TCP endpoint package.
- `transform_sensors`: Python frame/topic transform helper.
  - Entry point: `transform_everything`
- `waypoint_rviz_plugin`, `goalpoint_rviz_plugin`, `teleop_rviz_plugin`,
  `teleop_rviz_plugin_plus`: RViz interaction plugins.

## Launch Compositions

### Simulation

Shell entry point: `./system_simulation.sh`

Launch file: `src/base_autonomy/vehicle_simulator/launch/system_simulation.launch`

Starts:

- `joy joy_node`
- `local_planner/local_planner.launch`
- `terrain_analysis/terrain_analysis.launch`
- `terrain_analysis_ext/terrain_analysis_ext.launch`
- `vehicle_simulator/vehicle_simulator.launch`
- `sensor_scan_generation/sensor_scan_generation.launch`
- `visualization_tools/visualization_tools.launch`
- `ros_tcp_endpoint default_server_endpoint`
- `vehicle_simulator sim_image_repub`
- `rviz2`

### Simulation With Route Planner

Shell entry point: `./system_simulation_with_route_planner.sh`

Same as simulation, plus:

- `far_planner/far_planner.launch`
- `graph_decoder/decoder.launch` through the FAR planner launch

### Real Robot

Shell entry point: `./system_real_robot.sh`

Launch file:
`src/base_autonomy/vehicle_simulator/launch/system_real_robot.launch`

Starts:

- `joy joy_node`
- `point_lio_unilidar/mapping_utlidar.launch`
- `local_planner/local_planner.launch`
- `terrain_analysis/terrain_analysis.launch`
- `rviz2`
- Static TF `/map -> /camera_init`
- Static TF `/aft_mapped -> /sensor`

`terrain_analysis_ext`, `sensor_scan_generation`, and `visualization_tools` are
present in the launch file but commented out in the real-robot base launch.

### Real Robot With Route Planner

Shell entry point: `./system_real_robot_with_route_planner.sh`

Same as real robot, plus:

- `terrain_analysis_ext/terrain_analysis_ext.launch`
- `far_planner/far_planner.launch`
- `graph_decoder/decoder.launch` through the FAR planner launch

## Important Runtime Topics

Sensor input on real Go2:

- `/utlidar/cloud`
- `/utlidar/imu`

SLAM outputs:

- `/registered_scan`
- `/state_estimation`

Planner/map topics commonly used across the stack:

- `/terrain_map`
- `/terrain_map_ext`
- `/planner_nav_graph`

## Build

Typical build command from the workspace root:

```bash
colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release
```

If the machine freezes during compilation, use the conservative build script:

```bash
./safe_colcon_build.sh
```

It builds one package at a time and limits package-level compilation to two
jobs. See `BUILD_TROUBLESHOOTING.md` for details.

Then source:

```bash
source install/setup.bash
```

## Notes For Future Agents

- Treat this as a ROS 2 colcon workspace.
- Prefer reading launch files first when tracing behavior; the top-level shell
  scripts mostly source the workspace and launch a ROS composition.
- `vehicle_simulator` owns the top-level launch files for both simulation and
  real-robot runs.
- Real-robot operation depends on Unitree DDS setup before launching.
- The SLAM-to-autonomy interface is mainly `/registered_scan` and
  `/state_estimation`.
- The route planner is optional and layered on top of base autonomy; it feeds
  goal/path behavior while local collision avoidance remains in `local_planner`.
