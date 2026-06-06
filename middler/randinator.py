import numpy as np
import time
import random
import socket
import struct
import threading
import argparse


'''

This script produces 'random' trajectories for the Panda to explore.

'''



# Workspace limits
MIN_X, MAX_X = -0.200, 0.100
MIN_Y, MAX_Y = 0.400, 0.700
MIN_Z, MAX_Z = 0.100, 0.400
MIN_DIST = 0.100   # minimum distance between consecutive destinations
t_wait = 25       # ms

NB_PTS = 80

# UDP target
IP_PANDA = "172.16.222.48"   # destination IP
IP_SLEIPNER = "172.16.222.28"   # destination IP

UDP_PORT_PANDA_W = 2600 # target port (for sending trajectory)
UDP_PORT_PANDA_R = 6200 # state port (for receiving ee-state)

UDP_PORT_RECORD_TARGET = 2626 # communicating target with recorder
UDP_PORT_RECORD_STATE = 6262  # communicating state with recorder

lock = threading.Lock()


payload_format = "6f"

shared_payload = [0.0]*6  # x,y,z,a,b,g
shared_state   = [0.0]*6       # STATE


def trajectory_generator(mode):
    a = b = g = 0.0

    if mode == "large":
        min_x = MIN_X
        max_x = MAX_X
        min_y = MIN_Y
        max_y = MAX_Y
        min_z = MIN_Z
        max_z = MAX_Z
        min_d = MIN_DIST
    else:
        bin_x = (MAX_X-MIN_X)/4
        bin_y = (MAX_Y-MIN_Y)/4
        bin_z = (MAX_Z-MIN_Z)/4
        min_x = MIN_X+bin_x
        max_x = MAX_X-bin_x
        min_y = MIN_Y+bin_y
        max_y = MAX_Y-bin_y
        min_z = MIN_Z+bin_z
        max_z = MAX_Z-bin_z
        min_d = MIN_DIST/2


    # start at random initial point
    old_dest = np.array([0,min_y, max_z-min_d])
    new_dest = np.array([0,min_y, max_z])

    while True:

        # interpolate between old_dest and new_dest (100 points)
        xs = np.linspace(old_dest[0], new_dest[0], NB_PTS)
        ys = np.linspace(old_dest[1], new_dest[1], NB_PTS)
        zs = np.linspace(old_dest[2], new_dest[2], NB_PTS)

        for x, y, z in zip(xs, ys, zs):
            with lock:
                shared_payload[0] = x
                shared_payload[1] = y
                shared_payload[2] = z
                shared_payload[3] = a
                shared_payload[4] = b
                shared_payload[5] = g
            time.sleep(t_wait/1000)

        # update old_dest position
        old_dest = new_dest

        # find a valid new destination at least MIN_DIST away
        while True:
            """Generate a random (X,Y,Z) within workspace."""
            x = random.uniform(min_x, max_x)
            y = random.uniform(min_y, max_y)
            z = random.uniform(min_z, max_z)
            new_dest = np.array([x, y, z])
            dist = np.linalg.norm(new_dest - old_dest)
            if dist >= MIN_DIST:
                break



def udp_sender(ip_recorder_pc):
    """Thread that sends the TARGET pose via UDP"""
    sock_tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    while True:
        with lock:
            data = struct.pack(payload_format, *shared_payload)
        sock_tx.sendto(data, (IP_PANDA, UDP_PORT_PANDA_W))
        sock_tx.sendto(data, (ip_recorder_pc, UDP_PORT_RECORD_TARGET))
        time.sleep(0.001)  # send rate (20 Hz)


def udp_receiver(ip_recorder_pc):
    """Thread that receives the robot STATE via UDP"""
    sock_rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock_rx.bind(("", UDP_PORT_PANDA_R))

    # Separate socket for forwarding (so it's not bound)
    sock_tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    while True:
        data, addr = sock_rx.recvfrom(1024)

        # Forward raw packet to recorder PC
        sock_tx.sendto(data, (ip_recorder_pc, UDP_PORT_RECORD_STATE))
        
        if len(data) == struct.calcsize(payload_format):
            values = struct.unpack(payload_format, data)
            with lock:
                for i in range(6):
                    shared_state[i] = values[i]


def pose_printer():
    """Print both TARGET (to robot) and STATE (from robot)"""
    while True:
        with lock:
            tx, ty, tz, ta, tb, tg = shared_payload
            sx, sy, sz, sa, sb, sg = shared_state
        print(f"TARGET: {tx:.3f}, {ty:.3f}, {tz:.3f}, {ta:.3f}, {tb:.3f}, {tg:.3f}")
        print(f"STATE: {sx:.3f}, {sy:.3f}, {sz:.3f}, {sa:.3f}, {sb:.3f}, {sg:.3f}")
        time.sleep(0.5)



def parse_args():

    parser = argparse.ArgumentParser(description="'Random' Trajectory Generator")
    
    parser.add_argument('-rpc', '--rpc', type=str, help="Recording PC", default="sleipner")
    parser.add_argument('-m', '--mode', type=str, help="Mode: large | small", default="large")

    return parser.parse_args()

if __name__ == "__main__":

    args = parse_args()

    if args.rpc == "panda":
        IP_REC_PC = IP_PANDA
    if args.rpc == "sleipner":
        IP_REC_PC = IP_SLEIPNER


    t1 = threading.Thread(target=trajectory_generator, args=(args.mode,), daemon=True)
    t2 = threading.Thread(target=udp_sender, args=(IP_REC_PC,), daemon=True)
    t3 = threading.Thread(target=udp_receiver, args=(IP_REC_PC,), daemon=True)
    t4 = threading.Thread(target=pose_printer, daemon=True)

    t1.start()
    t2.start()
    t3.start()
    t4.start()

    # Keep main thread alive
    t1.join()
    t2.join()
    t3.join()
    t4.join()
