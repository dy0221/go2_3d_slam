# Waypoint Manager 사용 문서

이 문서는 `system_real_robot.sh` 또는 `system_real_robot_no_rviz.sh` 기반에서
RViz 없이 waypoint를 보내고, 여러 waypoint를 순서대로 따라가게 하는 방법을
정리한 문서입니다.

## 현재 구조

기존 Go2 주행 스택은 그대로 사용합니다.

```text
system_real_robot_no_rviz.sh
  -> SLAM
  -> terrain_analysis
  -> localPlanner
  -> pathFollower
  -> /api/sport/request
```

새로 추가한 계층은 두 개입니다.

```text
waypoint_sequence_runner
  -> /waypoint_goal
    -> waypoint_manager
      -> /way_point
      -> /joy
        -> 기존 localPlanner/pathFollower
```

역할은 다음과 같습니다.

- `waypoint_manager`: waypoint 하나를 받아서 기존 스택으로 전달하고 도착 여부를 판단합니다.
- `waypoint_sequence_runner`: YAML 파일에 적힌 waypoint들을 순서대로 보냅니다.

## 중요한 개념

기본 모드에서 waypoint 좌표는 상대 이동 거리가 아닙니다.

```text
x=1.0, y=0.0
```

은 "현재 위치에서 앞으로 1m"가 아니라, map 좌표계의 절대 좌표
`(1.0, 0.0)`으로 이동하라는 뜻입니다.

대회처럼 시작 위치가 항상 같다면, 로봇을 직접 움직여 원하는 위치의
`/state_estimation` 좌표를 기록한 뒤 그 좌표를 waypoint 파일에 넣으면 됩니다.

또는 `coordinate_mode:=initial`을 사용하면 YAML 좌표를 sequence runner 시작
시점의 로봇 기준 좌표로 해석할 수 있습니다. 이 경우:

```text
x=1.0, y=0.0
```

은 "sequence runner를 시작했을 때 로봇이 바라보던 방향 기준 전방 1m"가 됩니다.

## 현재 위치 확인

ROS 2 Foxy에서는 필드만 바로 echo하는 명령이 안 될 수 있으므로 전체 메시지를
확인합니다.

```bash
ros2 topic echo --once /state_estimation
```

출력에서 아래 부분을 봅니다.

```text
pose:
  pose:
    position:
      x: ...
      y: ...
      z: ...
```

간단히 보려면:

```bash
ros2 topic echo --once /state_estimation | grep -A 4 "position:"
```

예를 들어 다음과 같이 나오면:

```text
position:
  x: 1.23
  y: -0.45
  z: 0.02
```

해당 위치의 waypoint 좌표는 대략 다음입니다.

```text
x: 1.23
y: -0.45
z: 0.0
```

## Waypoint 파일 수정

파일 위치:

```bash
~/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

수정:

```bash
nano ~/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

예시:

```yaml
waypoints:
  - name: wp1
    x: 1.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.5

  - name: wp2
    x: -1.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.5
```

각 항목의 의미:

- `name`: 로그에 표시될 waypoint 이름
- `x`, `y`, `z`: map 기준 절대 좌표
- `wait_after_reached`: 도착 후 다음 waypoint를 보내기 전 기다리는 시간, 초 단위

## 빌드

처음 pull한 뒤 또는 코드를 수정한 뒤에는 빌드합니다.

```bash
cd ~/dy_ws_3d
source ~/go2_ros2_env.sh
colcon build --packages-select waypoint_manager --symlink-install
source install/setup.bash
```

## 실행 방법

터미널 1: 실제 로봇 주행 스택 실행

```bash
cd ~/dy_ws_3d
source ~/go2_ros2_env.sh
source install/setup.bash
./system_real_robot_no_rviz.sh
```

터미널 2: waypoint manager 실행

```bash
cd ~/dy_ws_3d
source ~/go2_ros2_env.sh
source install/setup.bash
ros2 run waypoint_manager waypoint_manager
```

정상 실행 시 다음과 비슷한 로그가 나옵니다.

```text
Waypoint manager ready: /waypoint_goal -> /way_point, joy=/joy, odom=/state_estimation
```

터미널 3: waypoint sequence runner 실행

```bash
cd ~/dy_ws_3d
source ~/go2_ros2_env.sh
source install/setup.bash
ros2 run waypoint_manager waypoint_sequence_runner --ros-args -p waypoint_file:=/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

주의: `waypoint_file`에는 폴더가 아니라 YAML 파일 전체 경로를 넣어야 합니다.

올바른 예:

```text
/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml
```

잘못된 예:

```text
/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/
```

## 초기 로봇 기준 좌표 모드

절대 map 좌표 대신, sequence runner 시작 시점의 로봇 위치와 방향을 기준으로
waypoint를 해석하려면 `coordinate_mode:=initial`을 사용합니다.

```bash
ros2 run waypoint_manager waypoint_sequence_runner --ros-args \
  -p waypoint_file:=/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml \
  -p coordinate_mode:=initial
```

이 모드에서는 runner가 `/state_estimation`을 구독해서 처음 받은 pose를 origin으로
저장합니다.

```text
origin_x, origin_y, origin_z, origin_yaw
```

그리고 YAML 좌표를 초기 로봇 기준 좌표로 보고 map 좌표로 변환한 뒤
`/waypoint_goal`로 보냅니다.

변환식:

```text
map_x = origin_x + cos(origin_yaw) * local_x - sin(origin_yaw) * local_y
map_y = origin_y + sin(origin_yaw) * local_x + cos(origin_yaw) * local_y
map_z = origin_z + local_z
```

예시:

```yaml
waypoints:
  - name: forward_1m
    x: 1.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.5
```

`coordinate_mode:=initial`에서는 위 waypoint가 "초기 로봇 기준 전방 1m"입니다.

주의사항:

- 로봇을 시작 위치에 둔 뒤 실행해야 합니다.
- SLAM pose가 안정화된 뒤 `waypoint_sequence_runner`를 실행해야 합니다.
- 이 모드에서 YAML의 `x`, `y`는 map 절대 좌표가 아니라 초기 로봇 기준 좌표입니다.
- 기본값은 기존 동작을 유지하기 위해 `coordinate_mode:=map`입니다.

## 실행 상태 확인

Sequence runner 로그에서 다음처럼 나오면 정상입니다.

```text
loaded 2 waypoint(s) from .../competition_waypoints.yaml
sent 1/2 wp1 x=1.000 y=0.000 z=0.000
reached wp1 distance=0.323
sent 2/2 wp2 x=-1.000 y=0.000 z=0.000
reached wp2 distance=0.364
sequence complete
```

토픽으로도 확인할 수 있습니다.

```bash
ros2 topic echo /waypoint_reached
ros2 topic echo /waypoint_distance
ros2 topic echo /cmd_vel
```

sequence runner 상태:

```bash
ros2 topic echo /waypoint_sequence_status
```

단, 이 토픽은 메시지가 계속 나오는 토픽이 아니라 상태가 바뀔 때 publish됩니다.
터미널 로그를 같이 보는 것이 가장 확실합니다.

## 도착 판정

현재 기본 도착 판정은 다음입니다.

```text
목표점까지 XY 거리 <= 0.5m
```

따라서 로그에 다음처럼 나와도 정상 도착입니다.

```text
reached wp1 distance=0.323
```

더 정확히 붙이고 싶다면 `waypoint_manager` 실행 시 `xy_tolerance`를 줄일 수 있습니다.

예:

```bash
ros2 run waypoint_manager waypoint_manager --ros-args -p xy_tolerance:=0.3
```

## 도착 시 정지 동작

`waypoint_manager`는 waypoint가 active인 동안 `/joy`에 전진 입력을 보냅니다.

```text
axes[4] = joy_speed_axis
```

도착 후 단순히 `/joy` publish를 중단하면, 기존 `pathFollower`가 마지막 전진
입력을 계속 사용할 수 있습니다. 그러면 `/cmd_vel`이 0으로 떨어지지 않고 로봇이
더 움직일 수 있습니다.

이를 막기 위해 현재 `waypoint_manager`는 도착 판정 후 정지용 `/joy`를 여러 번
publish합니다.

정지 joy의 핵심:

```text
axes[4] = 0.0
```

관련 파라미터:

```text
stop_joy_publish_count
```

기본값은 `10`입니다. 도착 후에도 더 밀고 가는 현상이 있으면 값을 키울 수 있습니다.

```bash
ros2 run waypoint_manager waypoint_manager --ros-args \
  -p joy_speed_axis:=0.3 \
  -p stop_joy_publish_count:=20
```

## 왜 /joy도 같이 보내는가

처음에는 `/way_point`만 보내면 될 것처럼 보였지만, 실제 테스트에서 `/way_point`
만으로는 `/cmd_vel`이 0으로 남는 경우가 확인됐습니다.

RViz의 `WaypointTool`은 waypoint를 보낼 때 `/joy`도 같이 보냅니다. 이 `/joy`가
기존 `localPlanner`와 `pathFollower`에 autonomy mode와 속도 입력을 주기 때문에
로봇이 실제로 움직입니다.

그래서 현재 `waypoint_manager`는 waypoint가 active인 동안 다음 두 토픽을 함께
publish합니다.

```text
/way_point
/joy
```

## 대회 준비 절차 추천

1. 항상 같은 시작 위치에 로봇을 둡니다.
2. 로봇을 수동 또는 RViz로 움직여 원하는 중간 지점에 놓습니다.
3. 그때의 `/state_estimation` position 값을 기록합니다.
4. 기록한 `x`, `y`, `z` 값을 `competition_waypoints.yaml`에 순서대로 적습니다.
5. `system_real_robot_no_rviz.sh`, `waypoint_manager`, `waypoint_sequence_runner`를 실행합니다.
6. 로그에서 각 waypoint 도착과 `sequence complete`를 확인합니다.

## 현재 확인된 상태

실제 Go2에서 두 개의 waypoint를 순서대로 실행하는 테스트가 성공했습니다.

확인된 흐름:

```text
wp1 전송
wp1 도착
wp2 전송
wp2 도착
sequence complete
```
