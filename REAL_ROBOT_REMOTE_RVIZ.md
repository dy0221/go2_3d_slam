# Real Go2 With Remote RViz

This setup runs all robot-side computation on the Go2 and runs RViz2 only on a
laptop/control station.

## Responsibility split

Go2 robot computer:

- Receives lidar/IMU/joystick data.
- Runs SLAM.
- Runs terrain analysis.
- Runs local planning and path following.
- Publishes robot command topics.
- Optionally runs route planning.

Laptop:

- Runs RViz2 only.
- Visualizes the topics published by the Go2.
- Sends waypoint/goal clicks through RViz tools over the ROS2 network.

The SLAM computation is done on the Go2 in this setup. The laptop is only a
visualization and operator input machine.

## Network assumptions

The Go2 and laptop must be on the same ROS2 DDS network.

Check these before running:

- Both machines use the same ROS2 distribution setup expected by the project.
- Both machines use the same `ROS_DOMAIN_ID`, if it is set.
- Unitree/CycloneDDS setup is sourced where required.
- The laptop can see Go2 topics with `ros2 topic list`.

## On the Go2 robot computer

Run the system without RViz:

```bash
cd ~/go2_3d_slam
do_ros
./system_real_robot_no_rviz.sh
```

This launches:

- `point_lio_unilidar/pointlio_mapping`
- `transform_sensors/transform_everything`
- `terrain_analysis/terrainAnalysis`
- `local_planner/localPlanner`
- `local_planner/pathFollower`
- `joy/joy_node`

To run with the route planner:

```bash
cd ~/go2_3d_slam
do_ros
./system_real_robot_with_route_planner_no_rviz.sh
```

This additionally launches:

- `terrain_analysis_ext/terrainAnalysisExt`
- `far_planner/far_planner`
- `graph_decoder`

## On the laptop

Run RViz only after the Go2 system is running.

For the base autonomy RViz config:

```bash
cd ~/go2_3d_slam
do_ros
source install/setup.bash
rviz2 -d install/vehicle_simulator/share/vehicle_simulator/rviz/vehicle_simulator.rviz
```

For the route planner RViz config:

```bash
cd ~/go2_3d_slam
do_ros
source install/setup.bash
rviz2 -d install/far_planner/share/far_planner/rviz/default.rviz
```

## Notes

- The original `system_real_robot.sh` still starts RViz on the same machine.
- Use `system_real_robot_no_rviz.sh` when running on the Go2 headlessly.
- Use `system_real_robot_with_route_planner_no_rviz.sh` when the Go2 should run
  route planning but RViz should stay on the laptop.
- If RViz opens but shows no data, first check ROS2 network visibility with
  `ros2 topic list` on the laptop.
- If the robot passes the selected goal and keeps moving, see
  `NAVIGATION_TROUBLESHOOTING.md`.
