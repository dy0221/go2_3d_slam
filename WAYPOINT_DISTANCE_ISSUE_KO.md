# Waypoint Distance 문제 정리

이 문서는 `waypoint_manager`와 `waypoint_sequence_runner`를 실제 Go2에서
테스트하면서 관찰한 `/waypoint_distance` 관련 현상을 정리한 문서입니다.

## 현재 구조

현재 waypoint 실행 구조는 다음과 같습니다.

```text
waypoint_sequence_runner
  -> /waypoint_goal
    -> waypoint_manager
      -> /way_point
      -> /joy
        -> localPlanner
        -> pathFollower
        -> Go2 이동
```

`waypoint_sequence_runner`는 YAML 파일에서 waypoint를 읽고 `/waypoint_goal`로
보냅니다.

`waypoint_manager`는 `/waypoint_goal`을 받아 기존 주행 스택이 사용하는
`/way_point`와 `/joy`를 publish합니다.

## /waypoint_distance 계산 방식

`/waypoint_distance`는 `waypoint_manager`가 계산합니다.

계산에 사용하는 입력:

```text
target  = 마지막으로 받은 /waypoint_goal
current = /state_estimation.pose.pose.position
```

계산식:

```text
dx = current.x - target.x
dy = current.y - target.y

waypoint_distance = sqrt(dx^2 + dy^2)
```

즉 `/waypoint_distance`는 현재 위치와 목표 위치 사이의 XY 평면 직선거리입니다.

중요한 점:

- 누적 이동 거리가 아닙니다.
- 경로를 따라 얼마나 진행했는지를 의미하지 않습니다.
- 최종 목표점까지의 직선거리입니다.

## 도착 판정

현재 도착 판정은 다음과 같습니다.

```text
waypoint_distance <= xy_tolerance
```

이 상태가 `hold_time` 동안 유지되면 도착으로 판단합니다.

기본값:

```text
xy_tolerance = 0.5 m
hold_time = 0.5 s
```

도착하면:

```text
/waypoint_reached = true
```

가 publish됩니다.

## 관찰된 문제

실제 테스트에서 다음 현상이 관찰됐습니다.

1. waypoint를 주면 로봇은 바로 움직입니다.
2. 그런데 `/waypoint_distance`가 초반에 거의 줄지 않습니다.
3. 한동안 5m 근처 또는 1m 근처에서 비슷한 값으로 흔들립니다.
4. 이후 어느 순간부터 값이 빠르게 줄어듭니다.

예시:

```text
5.03
5.02
5.00
4.99
5.01
...
4.97
4.94
4.87
4.77
...
3.48
3.19
2.80
...
1.50
1.09
0.88
0.64
0.41
0.30
```

이 패턴은 "처음에는 거리가 줄지 않다가, 나중에 SLAM pose 또는 이동 방향이
목표 방향으로 반영되며 거리 감소가 시작되는" 형태입니다.

## 확인된 사실

`/state_estimation` 위치는 실제로 변합니다.

예시:

```text
position:
  x: 0.1339
  y: 0.0165

position:
  x: 0.1899
  y: 0.0103

position:
  x: 0.2874
  y: 0.0313

position:
  x: 0.8893
  y: 0.0588
```

따라서 `/waypoint_distance` 계산 자체가 멈춘 것은 아닙니다.

## 가능한 원인

### 1. /waypoint_distance는 직선거리다

`/waypoint_distance`는 현재 위치와 최종 목표점 사이의 직선거리입니다.

로봇이 움직여도 목표점 방향으로 바로 가까워지지 않으면 값이 크게 줄지 않을 수
있습니다.

예를 들어 목표가 정면 5m 지점인데 로봇이 초반에 자세 정렬, 회전, 측면 이동,
local planner 경로 선택을 하면 실제 움직임은 있어도 목표까지의 직선거리는 거의
유지될 수 있습니다.

### 2. 현재 스택은 route planner 없이 local planner 중심이다

현재 목표는 `system_real_robot.sh` 또는 `system_real_robot_no_rviz.sh` 기반입니다.
즉 `system_real_robot_with_route_planner.sh`를 쓰지 않습니다.

따라서 FAR Planner 같은 장거리 route planner 없이, 기존 `localPlanner`가
`/way_point` 방향으로 local path를 계속 선택합니다.

긴 거리 waypoint 하나를 주면 처음부터 목표까지 직선으로 가기보다, local planner가
짧은 경로를 반복적으로 고르기 때문에 초반 거리 변화가 기대와 다를 수 있습니다.

### 3. /state_estimation은 SLAM pose다

`/state_estimation`은 wheel odom이 아니라 Point-LIO 기반 SLAM pose입니다.

따라서 로봇 몸이 바로 움직여도 SLAM pose가 즉각적으로 같은 방식으로 반영되지 않을
수 있습니다.

관찰된 패턴:

- 로봇은 바로 걷기 시작함
- `/waypoint_distance`는 초반에 거의 유지됨
- 어느 순간 `/state_estimation` 위치가 더 크게 반영되며 distance가 줄기 시작함

이 현상은 LiDAR/SLAM 업데이트 특성, scan matching 안정화, LiDAR delay 등과 관련될
수 있습니다.

### 4. waypoint가 너무 멀 수 있다

5m 같은 긴 waypoint 하나를 주면, 목표까지의 직선거리가 초반에 잘 줄지 않는 현상이
더 뚜렷할 수 있습니다.

현재 base autonomy stack은 짧은 local waypoint를 따라가는 데 더 적합합니다.

## 현재 추천 운용

### 1. waypoint를 촘촘히 나누기

긴 목표 하나보다 0.5m~1.0m 간격으로 waypoint를 나누는 것이 더 안정적입니다.

예:

```yaml
waypoints:
  - name: wp1
    x: 1.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.2

  - name: wp2
    x: 2.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.2

  - name: wp3
    x: 3.0
    y: 0.0
    z: 0.0
    wait_after_reached: 0.2
```

`coordinate_mode:=initial`을 쓰면 위 좌표는 초기 로봇 기준 좌표로 해석됩니다.

### 2. 속도를 낮추기

`waypoint_manager` 실행 시 `joy_speed_axis`를 낮춥니다.

예:

```bash
ros2 run waypoint_manager waypoint_manager --ros-args \
  -p joy_speed_axis:=0.3
```

`/joy`에서 `axes[4]`가 0.3으로 나오면 적용된 것입니다.

확인:

```bash
ros2 topic echo /joy
```

### 2-1. 도착 시 정지 joy 보내기

기존에는 `waypoint_manager`가 도착을 판단하면 `/way_point`와 `/joy` publish를
중단했습니다.

하지만 publish 중단만으로는 기존 `pathFollower`가 마지막 전진 joy 입력을 계속
사용할 수 있습니다. 이 경우 `/cmd_vel`이 계속 나오면서 로봇이 목표를 지나쳐 더
움직일 수 있습니다.

그래서 현재 `waypoint_manager`는 도착 시 정지 joy를 여러 번 publish합니다.

이동 joy:

```text
axes[4] = joy_speed_axis
```

정지 joy:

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

### 3. tolerance 조정

너무 정확한 도착을 요구하면 로봇이 지나치거나 도착 판정이 늦어질 수 있습니다.

예:

```bash
ros2 run waypoint_manager waypoint_manager --ros-args \
  -p joy_speed_axis:=0.3 \
  -p xy_tolerance:=0.7
```

### 4. SLAM 안정화 후 시작

runner 시작 전에 SLAM pose가 안정적으로 나오는지 확인합니다.

```bash
ros2 topic echo --once /state_estimation | grep -A 4 "position:"
```

필요하면 runner에 시작 지연을 줍니다.

```bash
ros2 run waypoint_manager waypoint_sequence_runner --ros-args \
  -p waypoint_file:=/home/unitree/dy_ws_3d/src/utilities/waypoint_manager/config/competition_waypoints.yaml \
  -p coordinate_mode:=initial \
  -p start_delay:=10.0
```

## 확인 명령

현재 목표:

```bash
ros2 topic echo --once /way_point
```

현재 위치:

```bash
ros2 topic echo --once /state_estimation | grep -A 4 "position:"
```

목표까지 거리:

```bash
ros2 topic echo /waypoint_distance
```

실제 명령 속도:

```bash
ros2 topic echo /cmd_vel
```

waypoint manager 상태:

```bash
ros2 topic echo /waypoint_status
```

sequence runner 상태:

```bash
ros2 topic echo /waypoint_sequence_status
```

## 현재 결론

현재 문제는 `/waypoint_distance` 계산식 오류라기보다 다음 특성이 합쳐져 나타나는
것으로 보입니다.

```text
1. waypoint_distance는 목표까지의 직선거리다.
2. local planner는 긴 목표를 향해 바로 직선 이동하지 않을 수 있다.
3. /state_estimation은 SLAM pose라 실제 몸 움직임과 초반 반영 타이밍이 다를 수 있다.
4. 긴 waypoint 하나를 주면 초반 distance 변화가 작게 보일 수 있다.
```

따라서 대회 운용에서는 긴 waypoint 하나보다 짧은 waypoint를 촘촘히 배치하고,
속도를 낮추고, tolerance를 적절히 조정하는 방식이 현재 구조에 더 적합합니다.
