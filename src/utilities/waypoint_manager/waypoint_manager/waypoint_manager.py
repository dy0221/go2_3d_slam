#!/usr/bin/env python3
import math

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import PointStamped
from geometry_msgs.msg import PoseStamped
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
from sensor_msgs.msg import Joy
from std_msgs.msg import Bool
from std_msgs.msg import Float32
from std_msgs.msg import String


class WaypointManager(Node):
    def __init__(self):
        super().__init__('waypoint_manager')

        self.declare_parameter('goal_topic', '/waypoint_goal')
        self.declare_parameter('waypoint_topic', '/way_point')
        self.declare_parameter('joy_topic', '/joy')
        self.declare_parameter('odom_topic', '/state_estimation')
        self.declare_parameter('robot_pose_topic', '/utlidar/robot_pose')
        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('reached_topic', '/waypoint_reached')
        self.declare_parameter('distance_topic', '/waypoint_distance')
        self.declare_parameter('status_topic', '/waypoint_status')
        self.declare_parameter('distance_pose_source', 'state_estimation')
        self.declare_parameter('use_yaw_alignment', True)
        self.declare_parameter('publish_rate', 5.0)
        self.declare_parameter('xy_tolerance', 0.5)
        self.declare_parameter('z_tolerance', -1.0)
        self.declare_parameter('hold_time', 0.5)
        self.declare_parameter('publish_joy', True)
        self.declare_parameter('joy_speed_axis', 1.0)
        self.declare_parameter('joy_yaw_axis', 0.0)
        self.declare_parameter('stop_joy_publish_count', 10)
        self.declare_parameter('require_stop', False)
        self.declare_parameter('stopped_linear_threshold', 0.03)
        self.declare_parameter('stopped_angular_threshold', 0.05)

        self.goal_topic = self.get_parameter('goal_topic').value
        self.waypoint_topic = self.get_parameter('waypoint_topic').value
        self.joy_topic = self.get_parameter('joy_topic').value
        self.odom_topic = self.get_parameter('odom_topic').value
        self.robot_pose_topic = self.get_parameter('robot_pose_topic').value
        self.cmd_vel_topic = self.get_parameter('cmd_vel_topic').value
        self.reached_topic = self.get_parameter('reached_topic').value
        self.distance_topic = self.get_parameter('distance_topic').value
        self.status_topic = self.get_parameter('status_topic').value
        self.distance_pose_source = self.get_parameter(
            'distance_pose_source').value
        self.use_yaw_alignment = bool(
            self.get_parameter('use_yaw_alignment').value)
        self.publish_rate = float(self.get_parameter('publish_rate').value)
        self.xy_tolerance = float(self.get_parameter('xy_tolerance').value)
        self.z_tolerance = float(self.get_parameter('z_tolerance').value)
        self.hold_time = float(self.get_parameter('hold_time').value)
        self.publish_joy_enabled = bool(self.get_parameter('publish_joy').value)
        self.joy_speed_axis = float(self.get_parameter('joy_speed_axis').value)
        self.joy_yaw_axis = float(self.get_parameter('joy_yaw_axis').value)
        self.stop_joy_publish_count = int(
            self.get_parameter('stop_joy_publish_count').value)
        self.require_stop = bool(self.get_parameter('require_stop').value)
        self.stopped_linear_threshold = float(
            self.get_parameter('stopped_linear_threshold').value)
        self.stopped_angular_threshold = float(
            self.get_parameter('stopped_angular_threshold').value)

        if self.distance_pose_source not in (
                'state_estimation', 'robot_pose_delta'):
            raise RuntimeError(
                'distance_pose_source must be "state_estimation" or '
                '"robot_pose_delta", got "%s"' % self.distance_pose_source)

        self.target = None
        self.current_odom = None
        self.current_robot_pose = None
        self.last_cmd_vel = None
        self.active = False
        self.reach_start_time = None
        self.pending_stop_joy_count = 0
        self.distance_reference = None

        self.goal_sub = self.create_subscription(
            PointStamped, self.goal_topic, self.goal_callback, 10)
        self.odom_sub = self.create_subscription(
            Odometry, self.odom_topic, self.odom_callback, 10)
        self.robot_pose_sub = self.create_subscription(
            PoseStamped, self.robot_pose_topic, self.robot_pose_callback, 10)
        self.cmd_vel_sub = self.create_subscription(
            TwistStamped, self.cmd_vel_topic, self.cmd_vel_callback, 10)

        self.waypoint_pub = self.create_publisher(
            PointStamped, self.waypoint_topic, 10)
        self.joy_pub = self.create_publisher(
            Joy, self.joy_topic, 10)
        self.reached_pub = self.create_publisher(
            Bool, self.reached_topic, 10)
        self.distance_pub = self.create_publisher(
            Float32, self.distance_topic, 10)
        self.status_pub = self.create_publisher(
            String, self.status_topic, 10)

        timer_period = 1.0 / max(self.publish_rate, 0.1)
        self.timer = self.create_timer(timer_period, self.timer_callback)

        self.publish_status('idle')
        self.get_logger().info(
            'Waypoint manager ready: %s -> %s, joy=%s, odom=%s, '
            'distance_pose_source=%s, robot_pose=%s' %
            (self.goal_topic, self.waypoint_topic, self.joy_topic,
             self.odom_topic, self.distance_pose_source,
             self.robot_pose_topic))

    def goal_callback(self, msg):
        self.target = PointStamped()
        self.target.header = msg.header
        self.target.point = msg.point
        if not self.target.header.frame_id:
            self.target.header.frame_id = 'map'

        self.active = True
        self.reach_start_time = None
        self.pending_stop_joy_count = 0
        self.distance_reference = None
        self.try_capture_distance_reference()
        self.publish_reached(False)
        if self.needs_distance_reference():
            self.publish_status('waiting_for_distance_reference')
        else:
            self.publish_status('active')
        self.publish_waypoint()
        if not self.needs_distance_reference():
            self.publish_navigation_joy()

        self.get_logger().info(
            'New waypoint: frame=%s x=%.3f y=%.3f z=%.3f' %
            (self.target.header.frame_id, self.target.point.x,
             self.target.point.y, self.target.point.z))

    def odom_callback(self, msg):
        self.current_odom = msg

    def robot_pose_callback(self, msg):
        self.current_robot_pose = msg

    def cmd_vel_callback(self, msg):
        self.last_cmd_vel = msg

    def timer_callback(self):
        if not self.active or self.target is None:
            self.publish_pending_stop_joy()
            return

        self.publish_waypoint()

        if self.current_odom is None:
            self.publish_status('waiting_for_odom')
            return

        if not self.try_capture_distance_reference():
            self.publish_status('waiting_for_distance_reference')
            return

        self.publish_navigation_joy()

        distance_xy, distance_z = self.compute_distance()
        if distance_xy is None:
            self.publish_status('waiting_for_distance_pose')
            return

        distance_msg = Float32()
        distance_msg.data = float(distance_xy)
        self.distance_pub.publish(distance_msg)

        reached_position = distance_xy <= self.xy_tolerance
        if self.z_tolerance >= 0.0:
            reached_position = reached_position and distance_z <= self.z_tolerance

        reached = reached_position
        if self.require_stop:
            reached = reached and self.is_stopped()

        now = self.get_clock().now()
        if reached:
            if self.reach_start_time is None:
                self.reach_start_time = now

            held = (now - self.reach_start_time).nanoseconds / 1e9
            if held >= self.hold_time:
                self.active = False
                self.pending_stop_joy_count = max(
                    self.stop_joy_publish_count, 0)
                self.publish_reached(True)
                self.publish_status('reached')
                self.publish_pending_stop_joy()
                self.get_logger().info(
                    'Waypoint reached: distance_xy=%.3f distance_z=%.3f' %
                    (distance_xy, distance_z))
        else:
            self.reach_start_time = None
            self.publish_reached(False)
            self.publish_status('active distance_xy=%.3f' % distance_xy)

    def publish_waypoint(self):
        if self.target is None:
            return

        msg = PointStamped()
        msg.header = self.target.header
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.point = self.target.point
        self.waypoint_pub.publish(msg)

    def publish_navigation_joy(self):
        if not self.publish_joy_enabled:
            return

        msg = Joy()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'waypoint_manager'
        msg.axes = [
            0.0,
            0.0,
            -1.0,
            self.joy_yaw_axis,
            self.joy_speed_axis,
            1.0,
            0.0,
            0.0,
        ]
        msg.buttons = [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]
        self.joy_pub.publish(msg)

    def publish_pending_stop_joy(self):
        if self.pending_stop_joy_count <= 0:
            return

        self.publish_stop_joy()
        self.pending_stop_joy_count -= 1

    def publish_stop_joy(self):
        if not self.publish_joy_enabled:
            return

        msg = Joy()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'waypoint_manager_stop'
        msg.axes = [
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            1.0,
            0.0,
            0.0,
        ]
        msg.buttons = [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]
        self.joy_pub.publish(msg)

    def compute_distance(self):
        if self.distance_pose_source == 'robot_pose_delta':
            return self.compute_robot_pose_delta_distance()

        pose = self.current_odom.pose.pose.position
        dx = pose.x - self.target.point.x
        dy = pose.y - self.target.point.y
        dz = pose.z - self.target.point.z
        return math.sqrt(dx * dx + dy * dy), abs(dz)

    def compute_robot_pose_delta_distance(self):
        if self.current_robot_pose is None or self.distance_reference is None:
            return None, None

        pose = self.current_robot_pose.pose.position
        dx = pose.x - self.distance_reference['target_x']
        dy = pose.y - self.distance_reference['target_y']
        dz = pose.z - self.distance_reference['target_z']
        return math.sqrt(dx * dx + dy * dy), abs(dz)

    def try_capture_distance_reference(self):
        if self.distance_pose_source != 'robot_pose_delta':
            return True

        if self.distance_reference is not None:
            return True

        if (self.target is None or self.current_odom is None or
                self.current_robot_pose is None):
            return False

        state_pose = self.current_odom.pose.pose
        robot_pose = self.current_robot_pose.pose

        delta_x = self.target.point.x - state_pose.position.x
        delta_y = self.target.point.y - state_pose.position.y
        delta_z = self.target.point.z - state_pose.position.z

        if self.use_yaw_alignment:
            state_yaw = self.yaw_from_quaternion(state_pose.orientation)
            robot_yaw = self.yaw_from_quaternion(robot_pose.orientation)
            yaw_offset = robot_yaw - state_yaw
            cos_yaw = math.cos(yaw_offset)
            sin_yaw = math.sin(yaw_offset)
            robot_delta_x = cos_yaw * delta_x - sin_yaw * delta_y
            robot_delta_y = sin_yaw * delta_x + cos_yaw * delta_y
        else:
            yaw_offset = 0.0
            robot_delta_x = delta_x
            robot_delta_y = delta_y

        self.distance_reference = {
            'target_x': robot_pose.position.x + robot_delta_x,
            'target_y': robot_pose.position.y + robot_delta_y,
            'target_z': robot_pose.position.z + delta_z,
            'yaw_offset': yaw_offset,
        }
        self.get_logger().info(
            'Robot-pose distance reference: target_x=%.3f target_y=%.3f '
            'target_z=%.3f yaw_offset=%.3f' %
            (self.distance_reference['target_x'],
             self.distance_reference['target_y'],
             self.distance_reference['target_z'],
             self.distance_reference['yaw_offset']))
        return True

    def needs_distance_reference(self):
        return (self.distance_pose_source == 'robot_pose_delta' and
                self.distance_reference is None)

    @staticmethod
    def yaw_from_quaternion(q):
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        return math.atan2(siny_cosp, cosy_cosp)

    def is_stopped(self):
        if self.last_cmd_vel is None:
            return False

        twist = self.last_cmd_vel.twist
        linear = math.sqrt(
            twist.linear.x * twist.linear.x +
            twist.linear.y * twist.linear.y +
            twist.linear.z * twist.linear.z)
        angular = abs(twist.angular.z)
        return (linear <= self.stopped_linear_threshold and
                angular <= self.stopped_angular_threshold)

    def publish_reached(self, reached):
        msg = Bool()
        msg.data = bool(reached)
        self.reached_pub.publish(msg)

    def publish_status(self, text):
        msg = String()
        msg.data = text
        self.status_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = WaypointManager()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
