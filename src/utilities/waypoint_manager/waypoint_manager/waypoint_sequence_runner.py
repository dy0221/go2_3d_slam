#!/usr/bin/env python3
import math
import os

import rclpy
from rclpy.duration import Duration
from rclpy.node import Node

from geometry_msgs.msg import PointStamped
from nav_msgs.msg import Odometry
from std_msgs.msg import Bool
from std_msgs.msg import Float32
from std_msgs.msg import String

import yaml


class WaypointSequenceRunner(Node):
    def __init__(self):
        super().__init__('waypoint_sequence_runner')

        self.declare_parameter('waypoint_file', '')
        self.declare_parameter('goal_topic', '/waypoint_goal')
        self.declare_parameter('odom_topic', '/state_estimation')
        self.declare_parameter('reached_topic', '/waypoint_reached')
        self.declare_parameter('distance_topic', '/waypoint_distance')
        self.declare_parameter('sequence_status_topic', '/waypoint_sequence_status')
        self.declare_parameter('frame_id', 'map')
        self.declare_parameter('coordinate_mode', 'map')
        self.declare_parameter('start_delay', 1.0)
        self.declare_parameter('min_travel_time', 1.0)
        self.declare_parameter('republish_goal_count', 3)
        self.declare_parameter('republish_goal_period', 0.2)
        self.declare_parameter('loop', False)
        self.declare_parameter('auto_start', True)

        self.waypoint_file = self.get_parameter('waypoint_file').value
        self.goal_topic = self.get_parameter('goal_topic').value
        self.odom_topic = self.get_parameter('odom_topic').value
        self.reached_topic = self.get_parameter('reached_topic').value
        self.distance_topic = self.get_parameter('distance_topic').value
        self.sequence_status_topic = self.get_parameter(
            'sequence_status_topic').value
        self.frame_id = self.get_parameter('frame_id').value
        self.coordinate_mode = self.get_parameter('coordinate_mode').value
        self.start_delay = float(self.get_parameter('start_delay').value)
        self.min_travel_time = float(
            self.get_parameter('min_travel_time').value)
        self.republish_goal_count = int(
            self.get_parameter('republish_goal_count').value)
        self.republish_goal_period = float(
            self.get_parameter('republish_goal_period').value)
        self.loop = bool(self.get_parameter('loop').value)
        self.auto_start = bool(self.get_parameter('auto_start').value)

        if self.coordinate_mode not in ('map', 'initial'):
            raise RuntimeError(
                'coordinate_mode must be "map" or "initial", got "%s"' %
                self.coordinate_mode)

        self.waypoints = self.load_waypoints(self.waypoint_file)
        self.current_index = -1
        self.current_goal_start_time = None
        self.wait_until_time = None
        self.last_reached = False
        self.last_distance = None
        self.done = False
        self.started = False
        self.pending_republish = 0
        self.last_goal_publish_time = None
        self.origin_set = False
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.origin_z = 0.0
        self.origin_yaw = 0.0

        self.goal_pub = self.create_publisher(
            PointStamped, self.goal_topic, 10)
        self.status_pub = self.create_publisher(
            String, self.sequence_status_topic, 10)

        self.reached_sub = self.create_subscription(
            Bool, self.reached_topic, self.reached_callback, 10)
        self.distance_sub = self.create_subscription(
            Float32, self.distance_topic, self.distance_callback, 10)
        self.odom_sub = self.create_subscription(
            Odometry, self.odom_topic, self.odom_callback, 10)

        self.start_time = self.get_clock().now()
        self.timer = self.create_timer(0.1, self.timer_callback)

        self.publish_status(
            'loaded %d waypoint(s) from %s coordinate_mode=%s' %
            (len(self.waypoints), self.waypoint_file,
             self.coordinate_mode))

    def load_waypoints(self, waypoint_file):
        if not waypoint_file:
            raise RuntimeError('waypoint_file parameter is required')

        expanded_path = os.path.expanduser(waypoint_file)
        with open(expanded_path, 'r') as stream:
            data = yaml.safe_load(stream)

        if data is None or 'waypoints' not in data:
            raise RuntimeError('waypoint file must contain a waypoints list')

        waypoints = data['waypoints']
        if not isinstance(waypoints, list) or len(waypoints) == 0:
            raise RuntimeError('waypoints must be a non-empty list')

        parsed = []
        for index, item in enumerate(waypoints):
            if item is None:
                raise RuntimeError('waypoint %d is empty' % index)

            parsed.append({
                'name': str(item.get('name', 'wp%d' % (index + 1))),
                'x': float(item['x']),
                'y': float(item['y']),
                'z': float(item.get('z', 0.0)),
                'wait_after_reached': float(
                    item.get('wait_after_reached', 0.0)),
            })

        return parsed

    def reached_callback(self, msg):
        self.last_reached = bool(msg.data)

    def distance_callback(self, msg):
        self.last_distance = float(msg.data)

    def odom_callback(self, msg):
        if self.origin_set or self.coordinate_mode != 'initial':
            return

        position = msg.pose.pose.position
        orientation = msg.pose.pose.orientation
        self.origin_x = position.x
        self.origin_y = position.y
        self.origin_z = position.z
        self.origin_yaw = self.yaw_from_quaternion(orientation)
        self.origin_set = True
        self.publish_status(
            'initial origin set x=%.3f y=%.3f z=%.3f yaw=%.3f rad' %
            (self.origin_x, self.origin_y, self.origin_z,
             self.origin_yaw))

    def timer_callback(self):
        now = self.get_clock().now()
        elapsed_since_start = (now - self.start_time).nanoseconds / 1e9

        if self.done:
            return

        if not self.started:
            if not self.auto_start:
                return
            if self.coordinate_mode == 'initial' and not self.origin_set:
                self.publish_status('waiting_for_initial_pose')
                return
            if elapsed_since_start < self.start_delay:
                return
            self.started = True
            self.send_next_waypoint()
            return

        self.maybe_republish_goal(now)

        if self.wait_until_time is not None:
            if now >= self.wait_until_time:
                self.wait_until_time = None
                self.send_next_waypoint()
            return

        if self.current_goal_start_time is None:
            return

        travel_time = (now - self.current_goal_start_time).nanoseconds / 1e9
        if self.last_reached and travel_time >= self.min_travel_time:
            waypoint = self.waypoints[self.current_index]
            wait_time = waypoint['wait_after_reached']
            self.publish_status(
                'reached %s distance=%s' %
                (waypoint['name'], self.format_distance()))

            if wait_time > 0.0:
                self.wait_until_time = now + Duration(seconds=wait_time)
            else:
                self.send_next_waypoint()

    def send_next_waypoint(self):
        self.current_index += 1
        if self.current_index >= len(self.waypoints):
            if self.loop:
                self.current_index = 0
            else:
                self.done = True
                self.publish_status('sequence complete')
                return

        self.last_reached = False
        self.current_goal_start_time = self.get_clock().now()
        self.pending_republish = max(self.republish_goal_count, 1)
        self.last_goal_publish_time = None
        self.publish_current_goal()

        waypoint = self.waypoints[self.current_index]
        goal_x, goal_y, goal_z = self.resolve_waypoint(waypoint)
        self.publish_status(
            'sent %d/%d %s x=%.3f y=%.3f z=%.3f goal_x=%.3f goal_y=%.3f goal_z=%.3f' %
            (self.current_index + 1, len(self.waypoints), waypoint['name'],
             waypoint['x'], waypoint['y'], waypoint['z'],
             goal_x, goal_y, goal_z))

    def maybe_republish_goal(self, now):
        if self.pending_republish <= 0:
            return

        if self.last_goal_publish_time is None:
            self.publish_current_goal()
            return

        elapsed = (now - self.last_goal_publish_time).nanoseconds / 1e9
        if elapsed >= self.republish_goal_period:
            self.publish_current_goal()

    def publish_current_goal(self):
        if self.current_index < 0 or self.current_index >= len(self.waypoints):
            return

        waypoint = self.waypoints[self.current_index]
        goal_x, goal_y, goal_z = self.resolve_waypoint(waypoint)
        msg = PointStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.frame_id
        msg.point.x = goal_x
        msg.point.y = goal_y
        msg.point.z = goal_z
        self.goal_pub.publish(msg)

        self.last_goal_publish_time = self.get_clock().now()
        self.pending_republish -= 1

    def resolve_waypoint(self, waypoint):
        if self.coordinate_mode == 'map':
            return waypoint['x'], waypoint['y'], waypoint['z']

        cos_yaw = math.cos(self.origin_yaw)
        sin_yaw = math.sin(self.origin_yaw)
        local_x = waypoint['x']
        local_y = waypoint['y']
        local_z = waypoint['z']
        goal_x = self.origin_x + cos_yaw * local_x - sin_yaw * local_y
        goal_y = self.origin_y + sin_yaw * local_x + cos_yaw * local_y
        goal_z = self.origin_z + local_z
        return goal_x, goal_y, goal_z

    @staticmethod
    def yaw_from_quaternion(q):
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        return math.atan2(siny_cosp, cosy_cosp)

    def publish_status(self, text):
        msg = String()
        msg.data = text
        self.status_pub.publish(msg)
        self.get_logger().info(text)

    def format_distance(self):
        if self.last_distance is None:
            return 'unknown'
        return '%.3f' % self.last_distance


def main(args=None):
    rclpy.init(args=args)
    node = WaypointSequenceRunner()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
