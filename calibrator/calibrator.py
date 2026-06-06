import cv2
import numpy as np
import math
import argparse
import multiprocessing as mp
import aestream
import time
import pdb


pattern = (6, 9)
show_for = 10


# termination criteria
criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)

# prepare object points, like (0,0,0), (1,0,0), (2,0,0) ....,(6,5,0)
objp = np.zeros((pattern[0]*pattern[1],3), np.float32)
objp[:,:2] = np.mgrid[0:pattern[0],0:pattern[1]].T.reshape(-1,2)
# Arrays to store object points and image points from all the images.
objpoints = [] # 3d point in real world space
imgpoints = [] # 2d points in image plane.

def parse_args():
    parser = argparse.ArgumentParser(description='Display From AEstream')
    parser.add_argument('-p', '--port', type=int, help="Port for aestream", default=6460)
    parser.add_argument('-s', '--scale', type=int, help="Image scale", default=1)
    parser.add_argument('-l', '--length', type=int, help="Image length", default=1280)
    parser.add_argument('-w', '--width', type=int, help="Image width", default=720)
    return parser.parse_args()


def main():
    args = parse_args()

    res_x = args.length
    res_y = args.width
    new_l = math.ceil(res_x * args.scale)
    new_w = math.ceil(res_y * args.scale)

    window_name = f'Display From AEstream (port {args.port})'
    cv2.namedWindow(window_name)

    accumulated = np.zeros((res_x, res_y), dtype=np.uint8) 

    frame = np.zeros((res_x, res_y, 3))

    micro_frame_counter = 0

    time.sleep(2)
    with aestream.UDPInput((res_x, res_y), device='cpu', port=args.port) as stream1:
        while len(objpoints) < 25:
            reading = stream1.read()
            frame[0:res_x, 0:res_y, 1] = reading*255

            green_image = image = cv2.resize(frame.transpose(1, 0, 2), (new_l, new_w), interpolation=cv2.INTER_AREA) / 4
            image = (cv2.resize(frame.transpose(1, 0, 2), (new_l, new_w), interpolation=cv2.INTER_AREA) / 4).astype(np.uint8)
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            # cv2.imwrite("output.png", gray)



            # Find the chess board corners
            ret, corners = cv2.findChessboardCornersSB(gray, pattern, cv2.CALIB_CB_ADAPTIVE_THRESH
                                                                + cv2.CALIB_CB_EXHAUSTIVE
                                                                + cv2.CALIB_CB_FAST_CHECK)
            # If found, add object points, image points (after refining them)
            if ret == True:
                objpoints.append(objp)
                imgpoints.append(corners)
                # Draw and display the corners
                cv2.drawChessboardCorners(image, pattern, corners, ret)
                print(f"good img: {len(objpoints)} images saved")
            cv2.imshow(window_name, gray)
            time.sleep(0.100)
            
            cv2.waitKey(1)


    # pdb.set_trace()

    ret, mtx, dist, rvecs, tvecs = cv2.calibrateCamera(objpoints, imgpoints, gray.shape[::-1], None, None)

    # mtx = np.array([
    # [582.15044163,   0.        , 308.98866563],
    # [  0.        , 582.21980802, 247.0406608 ],
    # [  0.        ,   0.        ,   1.        ])
    
    # dist = np.array([[-0.09199419,  0.1521509 ,  0.00021658,  0.0008386 ,  0.15141294]])


    print("mtx")
    print(mtx)

    print("dist")
    print(dist)


    mean_error = 0
    for i in range(len(objpoints)):
        imgpoints2, _ = cv2.projectPoints(objpoints[i], rvecs[i], tvecs[i], mtx, dist)
        error = cv2.norm(imgpoints[i], imgpoints2, cv2.NORM_L2)/len(imgpoints2)
        mean_error += error
    print( "total error: {}".format(mean_error/len(objpoints)) )


if __name__ == '__main__':
    mp.set_start_method('spawn')  # Needed for safety on some platforms (esp. Mac/Win)
    main()


