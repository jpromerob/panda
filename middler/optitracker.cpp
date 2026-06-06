

#include <inttypes.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <fstream>
#include <unistd.h>
#include <termios.h>
#include <vector>

#include <iostream>
#include <cstring>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>  // Include for inet_pton
#include <unistd.h>

#include <NatNetTypes.h>
#include <NatNetCAPI.h>
#include <NatNetClient.h>

#define IP_DST "172.16.222.48"
#define PORT_DST 5000
#define IP_OPTITRACK "172.16.222.18"

int sockfd;
struct sockaddr_in serverAddr;

void NATNET_CALLCONV DataHandler(sFrameOfMocapData* data, void* pUserData);    // receives data from the server
int ConnectClient();
char getch();

static const ConnectionType kDefaultConnectionType = ConnectionType_Multicast;

NatNetClient* g_pClient = NULL;

sNatNetClientConnectParams g_connectParams;

int t_counter = 0;
double init_t = 0.0;


/***********************************************************************************************/
/*                         
/*                                                                                            
/*  Establish a NatNet Client connection                                                                                              
/*                                                                                            
/*                                                                                            
/***********************************************************************************************/
int ConnectClient()
{
    // Release previous server
    g_pClient->Disconnect();

    // Init Client and connect to NatNet server
    int retCode = g_pClient->Connect( g_connectParams );
    if (retCode != ErrorCode_OK)
    {
        printf("Unable to connect to server.  Error code: %d. Exiting", retCode);
        return ErrorCode_Internal;
    }

    return ErrorCode_OK;
}



#include <cmath>

struct Quaternion {
    double w, x, y, z;
};

struct EulerAngles {
    double roll, pitch, yaw;
};


Quaternion ToQuaternion(EulerAngles angles) // yaw (Z), pitch (Y), roll (X)
{
    // Abbreviations for the various angular functions
    double cy = cos(angles.yaw * 0.5);
    double sy = sin(angles.yaw * 0.5);
    double cp = cos(angles.pitch * 0.5);
    double sp = sin(angles.pitch * 0.5);
    double cr = cos(angles.roll * 0.5);
    double sr = sin(angles.roll * 0.5);

    Quaternion q;
    q.w = cr * cp * cy + sr * sp * sy;
    q.x = sr * cp * cy - cr * sp * sy;
    q.y = cr * sp * cy + sr * cp * sy;
    q.z = cr * cp * sy - sr * sp * cy;

    return q;
}

EulerAngles ToEulerAngles(Quaternion q) {
    EulerAngles angles;

    // roll (x-axis rotation)
    double sinr_cosp = 2 * (q.w * q.x + q.y * q.z);
    double cosr_cosp = 1 - 2 * (q.x * q.x + q.y * q.y);
    angles.roll = std::atan2(sinr_cosp, cosr_cosp);

    // pitch (y-axis rotation)
    double sinp = 2 * (q.w * q.y - q.z * q.x);
    if (std::abs(sinp) >= 1)
        angles.pitch = std::copysign(M_PI / 2, sinp); // use 90 degrees if out of range
    else
        angles.pitch = std::asin(sinp);

    // yaw (z-axis rotation)
    double siny_cosp = 2 * (q.w * q.z + q.x * q.y);
    double cosy_cosp = 1 - 2 * (q.y * q.y + q.z * q.z);
    angles.yaw = std::atan2(siny_cosp, cosy_cosp);

    return angles;
}



/***********************************************************************************************/
/*                         
/*                                                                                            
/*  DataHandler receives data from the server                                                                                         
/*                                                                                            
/*                                                                                            
/***********************************************************************************************/
void NATNET_CALLCONV DataHandler(sFrameOfMocapData* data, void* pUserData)
{
    NatNetClient* pClient = (NatNetClient*) pUserData;

    /* Timestamps start at 0.000 */
    if (t_counter == 0) {
        init_t = data->fTimestamp;
        t_counter++;
    }


    int i=0;
	
    // timecode - for systems with an eSync and SMPTE timecode generator - decode to values
	int hour, minute, second, frame, subframe;
    NatNet_DecodeTimecode( data->Timecode, data->TimecodeSubframe, &hour, &minute, &second, &frame, &subframe );

	// Rigid Bodies
	for(i=0; i < data->nRigidBodies; i++)
	{
        // params
        // 0x01 : bool, rigid body was successfully tracked in this frame
        bool bTrackingValid = data->RigidBodies[i].params & 0x01;
        Quaternion my_q;
        my_q.w = data->RigidBodies[i].qw;
        my_q.x = data->RigidBodies[i].qx;
        my_q.y = data->RigidBodies[i].qy;
        my_q.z = data->RigidBodies[i].qz;
        
        EulerAngles my_angles = ToEulerAngles(my_q);

        double values[10] = {data->RigidBodies[i].x,
                           data->RigidBodies[i].y, 
                           data->RigidBodies[i].z, 
                           my_angles.roll*180/M_PI, 
                           my_angles.pitch*180/M_PI, 
                           my_angles.yaw*180/M_PI,
                           my_q.w,
                           my_q.x,
                           my_q.y,
                           my_q.z}; 

        // printf("%0.3f | %0.3f | %0.3f | %0.3f | %0.3f | %0.3f\n", 
        //             data->RigidBodies[i].x, 
        //             data->RigidBodies[i].y, 
        //             data->RigidBodies[i].z,
        //             my_angles.roll*180/M_PI,
        //             my_angles.pitch*180/M_PI,
        //             my_angles.yaw*180/M_PI);

        // Send the 6 floats to the Python script
        sendto(sockfd, values, sizeof(values), 0, (struct sockaddr *)&serverAddr, sizeof(serverAddr));


     
	}
	
}



/***********************************************************************************************/
/*                         
/*                                                                                            
/*  Get data ... 
/*                                                                                            
/*                                                                                            
/***********************************************************************************************/
char getch()
{
    char buf = 0;
    termios old = { 0 };

    fflush( stdout );

    if ( tcgetattr( 0, &old ) < 0 )
        perror( "tcsetattr()" );

    old.c_lflag &= ~ICANON;
    old.c_lflag &= ~ECHO;
    old.c_cc[VMIN] = 1;
    old.c_cc[VTIME] = 0;

    if ( tcsetattr( 0, TCSANOW, &old ) < 0 )
        perror( "tcsetattr ICANON" );

    if ( read( 0, &buf, 1 ) < 0 )
        perror( "read()" );

    old.c_lflag |= ICANON;
    old.c_lflag |= ECHO;

    if ( tcsetattr( 0, TCSADRAIN, &old ) < 0 )
        perror( "tcsetattr ~ICANON" );


    return buf;
}


/***********************************************************************************************/
/*                                                                              
/*  ./optitracker.exe 172.16.222.48 5000 
/*                                                                                            
/***********************************************************************************************/
int main(int argc, char* argv[])
{
    // create NatNet client
    g_pClient = new NatNetClient();

    // Set defaults
    const char* ip_dst = IP_DST;
    int port_dst = PORT_DST;

    // If arguments are provided, use them
    if (argc >= 2) {
        ip_dst = argv[1];   // First arg: IP address
    }
    if (argc >= 3) {
        port_dst = atoi(argv[2]); // Second arg: Port
    }

    // Print config being used
    std::cout << "Using destination IP: " << ip_dst 
              << "  Port: " << port_dst << std::endl;

    // Create a UDP socket
    sockfd = socket(AF_INET, SOCK_DGRAM, 0);
    if (sockfd == -1) {
        std::cerr << "Error creating socket." << std::endl;
        return 1;
    }

    serverAddr.sin_family = AF_INET;
    serverAddr.sin_port = htons(port_dst);

    // Convert the destination IP address to network format
    if (inet_pton(AF_INET, ip_dst, &(serverAddr.sin_addr)) <= 0) {
        std::cerr << "Error converting IP address." << std::endl;
        return 1;
    }

    // set the frame callback handler
    g_pClient->SetFrameReceivedCallback(DataHandler, g_pClient);

    g_connectParams.connectionType = kDefaultConnectionType;
    g_connectParams.serverAddress = IP_OPTITRACK;

    int iResult = ConnectClient();
    if (iResult != ErrorCode_OK) {
        printf("Error initializing client. See log for details. Exiting\n");
        return 1;
    }

    // Ready to receive marker stream!
    printf("Reading Optitrack Data :)\n");
    int c;
    bool bExit = false;
    while ((c = getch())) {
        if (c == 'q') {
            bExit = true;
        }
        if (bExit) break;
    }

    // Done - clean up.
    if (g_pClient) {
        g_pClient->Disconnect();
        delete g_pClient;
        g_pClient = NULL;
    }

    close(sockfd);

    return ErrorCode_OK;
}