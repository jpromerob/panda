
import socket
import struct
import multiprocessing
import numpy as np
import math
import pdb
import time
import os
from geometry import *
import argparse

IP_PANDA = "172.16.222.48"
IP_NUC = "172.16.222.46"
IP_SLEIPNER = "172.16.222.28"
IP_HUGIN = "172.16.222.30"

PORT_PLOTTER_GT = 5999
PORT_RECORDER_GT = 5998
PORT_MERGER_BASE = 3000
PORT_VISUALIZER_BASE = 4330
PORT_OPTITRACKER = 5000

min_x_2d = -1.0
max_x_2d = 1.0
min_y_2d = -1.0
max_y_2d = 1.0

min_x_3d = -0.8
max_x_3d = 0.2
min_y_3d = 0.0
max_y_3d = 1.0
min_z_3d = 0.0
max_z_3d = 1.0

res_x_2d = 1280
res_y_2d = 720

res_x_3d = 1280
res_y_3d = 1280
res_z_3d = 1280


def get_pixel_spaces_from_optitrack(args):


    cam_poses = set_cam_poses()
    r2w = get_rotmats(cam_poses)
    trl = get_transmats(cam_poses)
    focl = set_focal_lengths()
    pp_coor = set_pp_coordinates()

    c2w = np.zeros((4,4,3))
    for i in range(3):
        c2w[:,:,i] = trl[:,:,i].dot(r2w[:,:,i])

    opt_in_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    opt_in_socket.bind((IP_PANDA, PORT_OPTITRACKER))  
    

    vis_out_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    mrg_out_socket = [] # mrg as in MeRGer
    mrg_address_euler = []

    mrg_out_socket.append(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
    mrg_out_socket.append(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
    mrg_out_socket.append(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))

    if args.merger_pc == "panda":
        IP_MERGER = IP_PANDA
    elif args.merger_pc == "sleipner":
        IP_MERGER = IP_SLEIPNER
    else:
        IP_MERGER = IP_HUGIN
    

    print(f"Merging will be performed by PC @ {IP_MERGER}")


    mrg_address_euler.append((IP_MERGER, PORT_MERGER_BASE+1))
    mrg_address_euler.append((IP_MERGER, PORT_MERGER_BASE+2))
    mrg_address_euler.append((IP_MERGER, PORT_MERGER_BASE+3))

    
    plotter_address = (IP_NUC, PORT_PLOTTER_GT)
    plotter_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    
    recorder_address = (IP_SLEIPNER, PORT_RECORDER_GT)
    recorder_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


    optitrack_pt_counter = 0
    rounder= 5 
    
    data_pt_counter = 0
    data_set_counter = 0

    # NUMPY ARRAYS FOR STORED DATA 
    tda_3d_float = np.zeros((args.nb_lines, 3))
    tda_2d_float = np.zeros((args.nb_lines, 2*3))

    time.sleep(1) # to make sure we are getting optitrack
    while True:

        rec_flag = args.record_data and data_pt_counter < args.nb_lines and data_set_counter < args.parts

        if rec_flag:
            if optitrack_pt_counter % min(1000, args.nb_lines/5) == 0:
                print(f"Dataset {data_set_counter+1}/{args.parts}:")
                print(f"{args.nb_lines-data_pt_counter} missing ...")

        data, addr = opt_in_socket.recvfrom(1024)
        values = struct.unpack('10d', data)
        for i in range(3): # we forget the angles for now
            xyz_array[i] = round(values[i],3)   # CARTESIAN COORDINATES
            abg_array[i] = round(values[i+3],3) # EULER ANGLES
        
        xyz_ground_truth = [xyz_array[0], xyz_array[1], xyz_array[2], 1]
        plotter_socket.sendto(struct.pack('ffffff', xyz_array[0], xyz_array[1], xyz_array[2], abg_array[0], abg_array[1], abg_array[2]), plotter_address)
        recorder_socket.sendto(struct.pack('ffffff', xyz_array[0], xyz_array[1], xyz_array[2], abg_array[0], abg_array[1], abg_array[2]), recorder_address)



        off_x = int(args.res_x/2)
        off_y = int(args.res_y/2)
        xy_scalers = np.ones((3,2))

        xy_scalers[0][0] = 1
        xy_scalers[0][1] = 1
        xy_scalers[1][0] = 1
        xy_scalers[1][1] = 1
        xy_scalers[2][0] = 1
        xy_scalers[2][1] = 1

        if not args.disable_opt_px:
            perspective = get_perspectives(c2w, xyz_ground_truth)
            px_space_array = np.zeros(6)
            presence = [1,1,1] 

            
            if rec_flag:

                tda_3d_float[data_pt_counter,0]=round(xyz_array[0],rounder)
                tda_3d_float[data_pt_counter,1]=round(xyz_array[1],rounder)
                tda_3d_float[data_pt_counter,2]=round(xyz_array[2],rounder)

            for i in range(3): # for each camera
                cam_id = i+1
                angles = get_angles_from_pos(perspective[:,i])
                px_space_array[i*2], px_space_array[i*2+1] = get_dvs_from_angles(angles, focl, args.res_y, pp_coor, i+1)
                                
                message = f"{int(px_space_array[i*2])},{int(px_space_array[i*2+1])}"
                vis_out_sock.sendto(message.encode(), (IP_NUC, PORT_VISUALIZER_BASE+cam_id))

                px_x = (px_space_array[i*2]-off_x)/off_x
                px_y = (px_space_array[i*2+1]-off_y)/off_y
                px_z = 0

                # To calculate the orientation (roll, pitch, yaw) 
                # of the object from the perspective of the camera, 
                # you can subtract the camera's orientation from the 
                # object's orientation in the 'world' frame. 

                px_a = (abg_array[0]*math.pi/180 - cam_poses[i][3])/math.pi # from -1 to 1 (instead of -pi to pi)
                px_b = (abg_array[1]*math.pi/180 - cam_poses[i][4])/math.pi # from -1 to 1 (instead of -pi to pi)
                px_g = (abg_array[2]*math.pi/180 - cam_poses[i][5])/math.pi # from -1 to 1 (instead of -pi to pi)


                data_euler = struct.pack('fffffff', px_x, px_y, px_z, px_a, px_b, px_g, presence[i])
                
                if abs(px_x) < 1 and abs(px_y) < 1 and abs(px_z) < 1:
                    mrg_out_socket[i].sendto(data_euler, mrg_address_euler[i])


                if rec_flag:
                    tda_2d_float[data_pt_counter, i*2] = round(px_x,rounder)
                    tda_2d_float[data_pt_counter, i*2+1] = round(px_y,rounder)

            # RECORD DATA IF NEEDED    
            if rec_flag:            
                data_pt_counter +=1
                if data_pt_counter == args.nb_lines:
                    print(f"End of data storing for dataset #{data_set_counter+1}")
                    np.save(f"training/data/trash_3d_float_pt{data_set_counter+1}.npy", tda_3d_float)
                    np.save(f"training/data/trash_2d_float_pt{data_set_counter+1}.npy", tda_2d_float)
                    data_pt_counter = 0
                    data_set_counter +=1
                    if data_set_counter == args.parts:
                        print("Finished with all datasets")




        
        optitrack_pt_counter+=1
            
    plotter_socket.close()        

def get_optitrack_pose():
    os.system(f"./optitracker.exe {IP_PANDA} {PORT_OPTITRACKER}")

def parse_args():

    parser = argparse.ArgumentParser(description='Optitracker')
    
    parser.add_argument('-d', '--disable-opt-px', action='store_true', help="Disable Optitrack's pixel space")
    parser.add_argument('-r', '--record-data', action='store_true', help="Record Data")
    parser.add_argument('-n', '--nb-lines', type= int, help="Number of Data Points to Record (per Dataset)", default=1000)
    parser.add_argument('-p', '--parts', type= int, help="Number of Separate Datasets", default=1)
    parser.add_argument('-mpc', '--merger-pc', type= str, help="PC hosting Merger", default="panda")
    parser.add_argument('-x', '--res-x', type= int, help="Image scale", default=1280)
    parser.add_argument('-y', '--res-y', type= int, help="Image scale", default=720)

    return parser.parse_args()
        

if __name__ == '__main__':


    args = parse_args()


    xyz_array = multiprocessing.Array('d', [0.0,0.0,0.0])
    abg_array = multiprocessing.Array('d', [0.0,0.0,0.0])

    receiver = multiprocessing.Process(target=get_pixel_spaces_from_optitrack, args=(args,))
    sender = multiprocessing.Process(target=get_optitrack_pose)

    receiver.start()
    sender.start()

    receiver.join()
    sender.join()