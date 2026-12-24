# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise production draw ordering, snapshot wrap and live wait policy."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def extract(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


class Competitive(unittest.TestCase):
    def test_hotpaths(self):
        draw = (ROOT / "code/renderervk/tr_main.c").read_text()
        client = (ROOT / "code/client/cl_cgame.c").read_text()
        sample = extract(client, "qboolean CL_GetSnapshot(")
        sample = sample[sample.index("count = clSnap->numEntities;"):]
        program = r"""
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#define MAX_DRAWSURFS 65536
#define MAX_PARSE_ENTITIES 1024
#define MAX_ENTITIES_IN_SNAPSHOT 256
#define Com_DPrintf(...) ((void)0)
#define MIN(a,b) ((a)<(b)?(a):(b))
#define Com_Memcpy memcpy
typedef struct { unsigned sort, id; void *surface; } drawSurf_t;
typedef struct { int data[52]; } entityState_t;
typedef struct { int numEntities, parseEntitiesNum; } clSnapshot_t;
typedef struct { int numEntities; entityState_t entities[257]; } snapshot_t;
static struct { entityState_t parseEntities[MAX_PARSE_ENTITIES]; } cl;
static drawSurf_t items[MAX_DRAWSURFS], ref[MAX_DRAWSURFS];
static int cmp(const void *pa,const void *pb) {
    const drawSurf_t *a=pa,*b=pb;
    if (a->sort!=b->sort) return a->sort<b->sort?-1:1;
    return (int)a->id-(int)b->id;
}
""" + extract(draw, "static void R_RadixSort(") + r"""
static int copy(const clSnapshot_t *clSnap, snapshot_t *snapshot) {
    int count;
    const entityState_t *entities=cl.parseEntities;
""" + sample.replace("return qtrue;", "return 1;").rstrip()[:-1] + r"""
    return 1;
}
int main(void) {
    const unsigned masks[]={0,255,0xff00,0xffffff,0xff0000ff,~0u};
    const int sizes[]={0,1,2,8,16,17,31,257,1100,MAX_DRAWSURFS};
    unsigned seed=1;
    for(int k=0;k<6;k++) for(int t=0;t<10;t++) {
        int n=sizes[t];
        for(int j=0;j<n;j++) {
            seed=1664525u*seed+1013904223u;
            items[j].sort=seed&masks[k];
            items[j].id=j;
            items[j].surface=&items[j];
        }
        memcpy(ref,items,n*sizeof(*items));
        qsort(ref,n,sizeof(*ref),cmp);
        R_RadixSort(items,n);
        assert(!memcmp(items,ref,n*sizeof(*items)));
        R_RadixSort(items,n);
        assert(!memcmp(items,ref,n*sizeof(*items)));
    }
    static snapshot_t snap;
    for(int i=0;i<1024;i++) for(int j=0;j<52;j++) cl.parseEntities[i].data[j]=i+j;
    for(int start=0;start<2048;start+=3) for(int n=0;n<=288;n+=16) {
        clSnapshot_t src={n,start};
        snap.entities[MIN(n,256)].data[0]=-1;
        copy(&src,&snap);
        assert(snap.numEntities==MIN(n,256));
        assert(snap.entities[snap.numEntities].data[0]==-1);
        for(int j=0;j<snap.numEntities;j++)
            assert(!memcmp(&snap.entities[j], &cl.parseEntities[(start+j)&1023], sizeof(entityState_t)));
    }
    return 0;
}
"""
        self.compile_and_run(program)

    @staticmethod
    def compile_and_run(program):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "hot.c").write_text(program)
            compiler = (["cl", "/nologo", "/std:c11", "hot.c"] if shutil.which("cl")
                        else ["cc", "-std=c11", "hot.c", "-o", "hot"])
            subprocess.run(compiler, cwd=work, check=True)
            subprocess.run([work / ("hot.exe" if (work / "hot.exe").exists() else "hot")],
                           cwd=work, check=True)

    def test_live_wait(self):
        common = (ROOT / "code/qcommon/common.c").read_text()
        frame = extract(common, "void Com_Frame(")
        wait = frame[frame.index("const int liveWait"):frame.index("Com_FrameTimeSample();")]
        wait = wait[:wait.index("\n    } else {")]
        inp = (ROOT / "code/client/cl_input.c").read_text()
        report = extract(inp, "static void CL_OqUsercmdStats_f(")
        report = report[report.index("int count"):report.index("Com_Printf(")]
        program = r"""
#include <assert.h>
#include <stdint.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#ifndef _WIN32
#define _WIN32
#endif
#include <limits.h>
#define MAX(a,b) ((a)>(b)?(a):(b))
#define CMD_BACKUP 256
#define CMD_MASK 255
#define CA_ACTIVE 4
#define CL_CMD_MSEC 4
static struct { int state,demoplaying; } clc={CA_ACTIVE,0};
static struct { int cmdNumber,cmdPacketFloor; struct {int serverTime;} cmds[256]; } cl;
static void check_report(void) {
    cl.cmdNumber=1200;
    cl.cmdPacketFloor=1197;
    for (int j=1198;j<=1200;j++) cl.cmds[j&255].serverTime=9000+4*j;
""" + report + r"""
    assert(intervals==2 && fixed==2 && maximum==4);
}
typedef struct {int integer;} option;
static option on={1},off,setting;
static option *com_oqLatency=&on,*com_busyWait=&off,*com_sv_running=&off,
 *com_dedicated=&off,*com_unfocused=&off,*com_minimized=&off,*com_oqWaitBudget=&setting;
static int now,polls,previous,com_framePhase,com_frameTargetUs;
static int CL_SubMsecFrames(void){return 1;}
static int Sys_Microseconds(void){return now++;}
static int queued=INT_MAX, timers, unsupported, wake,svCalls;
static int SV_SendQueuedPackets(void){svCalls++;return queued;}
static int NET_WaitForPacketUs(int64_t n) {
    assert(n>0);
    timers++;
    if (unsupported) return 0;
    if (wake) { now+=wake;wake=0;return 1; }
    now+=(int)n;return 1;
}
static int Sys_SleepMicroseconds(int n){now+=n;return 1;}
static void Com_NextFrameTarget(int64_t t,int rate,int period,int drop){com_frameTargetUs=period;}
static void NET_Sleep(int n){
    assert(!n);
    previous=now-1;
    polls++;
}
static void run(int capUs,int requested) {
    int timeValSV,nowUs=0,targetFps=1000000/capUs;
    now=polls=timers=svCalls=0;setting.integer=requested;
""" + wait + r"""
    assert(previous>=capUs && previous<=capUs+(queued!=INT_MAX) && now==previous+1);
}
int main(void){
    check_report();
    run(4000,0); assert(timers==1 && polls==33);
    run(1000,0); assert(!timers && polls==41);
    run(4000,300); assert(!timers && polls==7);
    wake=250;
    run(8000,0); assert(timers==2 && polls==33);
    unsupported=1;
    run(4000,0); assert(timers==1 && polls==41);
    unsupported=0;
    com_sv_running=&on;
    run(2000,0); assert(timers==1 && svCalls==34);
    queued=0;
    run(2000,0); assert(!timers && svCalls==1001);
    com_sv_running=&off;queued=INT_MAX;
    com_busyWait=&on;
    run(2000,0); assert(!timers && polls==2001);
    return 0;
}
"""
        self.compile_and_run(program)

    @unittest.skipUnless(shutil.which("cl"), "requires Windows SDK")
    def test_win_udp_timer(self):
        source = (ROOT / "code/qcommon/net_ip.c").read_text()
        wait = source[source.index("static struct {\n    SOCKET socket[2];"):source.index("\n#endif\n\nvoid NET_Config(")]
        self.compile_and_run(r"""
#include <winsock2.h>
#include <stdint.h>
#include <assert.h>
#pragma comment(lib,"ws2_32.lib")
typedef int qboolean;
enum {qfalse,qtrue};
static SOCKET ip_socket,ip6_socket=INVALID_SOCKET;
static int networkingEnabled=1, steam, packets;
static struct {int integer;} off,on={1}, *sv_p2p=&off,*com_sv_running=&off;
static int Steam_NetActive(void){return steam;}
static void NET_Sleep(int ms){
    char c;
    assert(ms==0 && recv(ip_socket,&c,1,0)==1 && c=='q');
    packets++;
}
""" + wait + r"""
int main(void) {
    WSADATA data;
    struct sockaddr_in addr={0};
    int size=sizeof(addr);
    assert(!WSAStartup(MAKEWORD(1,1),&data));
    ip_socket=socket(AF_INET,SOCK_DGRAM,0);
    assert(ip_socket!=INVALID_SOCKET);
    addr.sin_family=AF_INET;
    addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    assert(!bind(ip_socket,(struct sockaddr*)&addr,size));
    assert(!getsockname(ip_socket,(struct sockaddr*)&addr,&size));
    steam=1;
    assert(!NET_WaitForPacketUs(200));
    steam=0;com_sv_running=sv_p2p=&on;
    assert(!NET_WaitForPacketUs(200));
    com_sv_running=&off;
    for(int i=0;i<2;i++){
        assert(NET_WaitForPacketUs(200));
        assert(sendto(ip_socket,"q",1,0,(struct sockaddr*)&addr,size)==1);
        assert(NET_WaitForPacketUs(100000) && packets==i+1);
        NET_ClosePacketWait();
        assert(!packetWait.count && !packetWait.handle[0]);
    }
    closesocket(ip_socket);
    WSACleanup();
    return 0;
}
""")

    def test_slot_and_pacing(self):
        source = (ROOT / "code/renderervk/vk.c").read_text()
        self.compile_and_run(r"""
#include <stdint.h>
#include <assert.h>
#define MAX(a,b) ((a)>(b)?(a):(b))
typedef int VkResult;
enum {VK_SUCCESS,VK_NOT_READY,VK_TIMEOUT,VK_FALSE=0,ERR_FATAL};
typedef struct {int waitForFence,rendering_finished_fence;} vk_tess_t;
static struct {int device,swapchain,swapchainPending,frame_count,cmd_index;
    vk_tess_t tess[2];int64_t pacingMark,presentEnd;int pacingFloor;float pacingDelay;} vk;
static struct {int smpActive;} glConfig;
static struct {int screenshotMask;} backEnd;
static int now,waits,checks,errors,result,status,minimized;
static int64_t timer(void){return now++;}
static void error(int code,const char *s,...){errors++;}
static struct {int64_t (*Microseconds)(void);void (*SleepMicroseconds)(int64_t);
    void (*Error)(int,const char*,...);} ri={timer,0,error};
static int RI_CL_IsMinimized(void){return minimized;}
static const char *vk_result_string(int n){return "error";}
static int qvkGetFenceStatus(int device,int f){assert(f==42);checks++;return status;}
static int qvkWaitForFences(int device,int count,const int *f,int all,unsigned long long timeout){
    assert(*f==42 && count==1 && timeout==300000);
    waits++;
    return result;
}
""" + extract(source, "static void vk_prepare_slot(") + "\n" + extract(source, "static void vk_pacing_wait(") + r"""
int main(void){
    vk.swapchain=1;vk.cmd_index=1;
    vk.tess[1].rendering_finished_fence=42;
    vk_prepare_slot();
    vk.tess[1].waitForFence=1;
    int *skip[]={&glConfig.smpActive,&vk.swapchainPending,&vk.frame_count,&backEnd.screenshotMask,&minimized};
    for(int i=0;i<5;i++){
        *skip[i]=1;vk_prepare_slot();*skip[i]=0;
    }
    assert(!checks);
    vk_prepare_slot();assert(checks==1 && waits==0);
    status=VK_NOT_READY;
    result=VK_TIMEOUT;vk_prepare_slot();assert(waits==1 && !errors);
    result=VK_SUCCESS;vk_prepare_slot();assert(waits==2 && !errors);
    result=-1;vk_prepare_slot();assert(errors==1 && vk.tess[1].waitForFence);
    now=1000;vk.presentEnd=500;vk.pacingDelay=300;
    vk_pacing_wait();assert(now<1010);
    now=1000;vk.presentEnd=900;vk_pacing_wait();assert(now==1201);
    now=1000;vk.pacingFloor=600;vk.pacingMark=800;
    vk_pacing_wait();assert(now==1401);
    return 0;
}
""")


    def test_fragment_deadlines(self):
        server = (ROOT / "code/server/sv_client.c").read_text()
        self.compile_and_run(r"""
#include <assert.h>
typedef struct {int state;struct {int unsentFragments;} netchan;int netchan_start_queue;} client_t;
static struct {client_t clients[4];} svs;
static struct {int integer;} slots={4},*sv_maxclients=&slots;
static struct {int maxclients;} sv={4};
static int rated,sent,delay;
static int SV_RateMsec(client_t *c){rated++;return delay;}
static int SV_Netchan_TransmitNextFragment(client_t *c){sent++;return 2;}
""" + extract(server, "int SV_SendQueuedMessages(") + r"""
int main(void){
    svs.clients[0].state=1;
    svs.clients[1].netchan.unsentFragments=1;
    assert(SV_SendQueuedMessages()==-1 && !rated && !sent);
    svs.clients[0].netchan.unsentFragments=1;
    assert(SV_SendQueuedMessages()==2 && rated==1 && sent==1);
    svs.clients[0].netchan.unsentFragments=0;
    svs.clients[2].state=1;
    svs.clients[2].netchan_start_queue=1;
    delay=4;
    assert(SV_SendQueuedMessages()==4 && rated==2 && sent==1);
    delay=0;
    assert(SV_SendQueuedMessages()==2 && rated==3 && sent==2);
    return 0;
}
""")


if __name__ == "__main__":
    unittest.main()
