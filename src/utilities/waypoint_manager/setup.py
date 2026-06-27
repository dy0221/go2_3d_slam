from glob import glob

from setuptools import setup

package_name = 'waypoint_manager'

setup(
    name=package_name,
    version='0.0.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='user',
    maintainer_email='user@example.com',
    description='Topic-based waypoint command and arrival monitor for the Go2 base autonomy stack.',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'waypoint_manager = waypoint_manager.waypoint_manager:main',
            'waypoint_sequence_runner = waypoint_manager.waypoint_sequence_runner:main',
        ],
    },
)
