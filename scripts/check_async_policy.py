"""Compile real C policy sections from the Apple host, without requiring a Metal GPU."""
import os,sys,subprocess,tempfile
from pathlib import Path
root = Path(sys.argv[1])
src=(root/'dm/gfx/nvn/nvn_fg.inc').read_text()
idle=(root/'dm/gfx/nvn/nvn_native30_idle.inc').read_text()
metal=(root/'dm/gfx/nvn/nvn_mtl.m').read_text()
def section(text,a,b):
 start=text.index(a)
 return text[start:text.index(b,start)]
c='''#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdatomic.h>
typedef unsigned long NSUInteger;
#define MAX(x,y) ((x)>(y)?(x):(y))
#define MIN(x,y) ((x)<(y)?(x):(y))
static int checks, failed;
#define CHECK(x) do { checks++; if (!(x)) {failed++; fprintf(stderr, "failed at line %d: %s\\n",__LINE__,#x);} } while(0)
'''
c+=section(src,'enum { FG_TICK','static _Atomic int')
c+=section(src,'static struct {\n    double last,','static void fg_queue_init')
c+=section(src,'static NSUInteger fg_limit','static float fg_source_limit')
c+=section(src,'static void fg_observe','static id<MTLTexture> fg_mfx_tex')
c+=section(src,'static int fg_frame_for_update','static int fg_can_pair')
c+='''
static _Atomic int g_native30_idle_suspended,g_present_discard,g_idle_access_revoked;
static _Atomic uint64_t g_native30_idle_until,g_native30_idle_retry_at;
static int active_fg;
static uint64_t now;
static uint64_t bp_now(void) {return now;}
static int dm_fg_enabled(void) {return active_fg;}
static void native30_idle_stop(void) {g_native30_idle_until=0;}
static int eligible_idle(unsigned *hold, double game_gpu_ms) {
'''
c+=section(idle[idle.index('static void native30_idle_frame'):],'    uint64_t until = ','    if (ws_on()) {')
c+='''
    return eligible;
}
#define S g_fg_worker_state
#define RESET() memset(&S,0,sizeof(S))
static void feed(double rate,int screen,int cap) {
    RESET();
    for (int i=0;i<50;i++) fg_observe(1+i/rate,screen,cap);
}
int main(void) {
    CHECK(fg_screen_rate(0)==0);
    CHECK(fg_screen_rate(30)==0);
    CHECK(fg_screen_rate(59)==60);
    CHECK(fg_screen_rate(60)==60);
    CHECK(fg_screen_rate(120)==120);
    NSUInteger w,h;
    fg_extent(0,1080,&w,&h); CHECK(!w&&!h);
    fg_extent(1600,900,&w,&h); CHECK(w==1280&&h==720);
    fg_extent(1080,1920,&w,&h); CHECK(w==1080&&h==1920);
    fg_extent(1920,1080,&w,&h); CHECK(w==1920&&h==1080);
    fg_extent(960,540,&w,&h); CHECK(w==960&&h==540);
    feed(30.,60,30); CHECK(S.mode==3 && S.target==60);
    feed(30.,120,30); CHECK(S.mode==3 && S.target==60);
    double stamp=S.last;
    for(int i=0;i<60;i++){stamp+=i%2?.021:.045;fg_observe(stamp,120,30);}
    CHECK(S.mode==3 && S.target==60 && S.fps>29 && S.fps<32);
    feed(60.,120,60); CHECK(S.mode==3 && S.target==120);
    feed(60.,60,60); CHECK(S.mode!=3 && S.target==60);
    feed(60.,120,0); CHECK(S.mode==3 && S.target==120);
    feed(30.,0,30); CHECK(S.mode!=3);
    double tick=1./120.,mid=10.,original=mid+tick;
    CHECK(fg_frame_for_update(mid,tick,original,mid,1,1)==FG_TICK_GENERATED);
    CHECK(fg_frame_for_update(mid,tick,original,mid,1,0)==FG_TICK_EMPTY);
    CHECK(fg_frame_for_update(original,tick,original,mid,1,0)==FG_TICK_ORIGINAL);
    CHECK(fg_frame_for_update(original,tick,original,mid,1,1)==FG_TICK_ORIGINAL);
    CHECK(fg_frame_for_update(original,tick,original,mid,0,1)==FG_TICK_EMPTY);
    CHECK(fg_frame_for_update(original+tick,tick,original,mid,1,1)==FG_TICK_ORIGINAL);
    CHECK(fg_frame_for_update(original,tick,mid+tick*3,mid,1,1)==FG_TICK_EMPTY);
    int counts[3]={0}; double last=0; int paired=0;
    for (int t=1;t<=120;t++) {
        int choice=fg_frame_for_update(t*tick,tick,last+1./60,last+1./120,1,!paired);
        counts[choice]++;
        if (choice==FG_TICK_ORIGINAL) last+=1./60,paired=0;
        if (choice==FG_TICK_GENERATED) paired=1;
    }
    CHECK(counts[FG_TICK_ORIGINAL]==60 && counts[FG_TICK_GENERATED]==60);
    unsigned hold=0; now=1;
    CHECK(!eligible_idle(&hold,19.99));
    CHECK(eligible_idle(&hold,20) && hold==30);
    g_native30_idle_until=100;
    CHECK(eligible_idle(&hold,10.) && hold==30);
    for(int n=0;n<29;n++) CHECK(eligible_idle(&hold,8.));
    CHECK(!eligible_idle(&hold,8.));
    g_native30_idle_suspended=1; CHECK(!eligible_idle(&hold,24));
    g_native30_idle_suspended=0; active_fg=1; CHECK(!eligible_idle(&hold,24));
    active_fg=0; g_present_discard=1; CHECK(!eligible_idle(&hold,24));
    g_present_discard=0; g_idle_access_revoked=1; CHECK(!eligible_idle(&hold,24));
    g_idle_access_revoked=0; g_native30_idle_retry_at=55; CHECK(!eligible_idle(&hold,24));
    now=60; CHECK(eligible_idle(&hold,24));
    now=101; CHECK(!eligible_idle(&hold,10.));
    printf("Async presentation and native-30 eligibility: %d checks, %d failed\\n", checks, failed);
    return failed>0;
}
'''
with tempfile.TemporaryDirectory() as td:
 fn=Path(td)/'policy.c'
 exe=Path(td)/'policy'
 fn.write_text(c)
 subprocess.run([os.getenv('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror','-O1','-fsanitize=address,undefined','-o',str(exe),str(fn),'-lm'],check=True)
 subprocess.run([str(exe)],check=True)
assert 'atomic_fetch_add(&g_fg_confirmed_displayed, 1)' in src
assert metal.index('static uint64_t bp_now(void)') < metal.index('#include "nvn_native30_idle.inc"')
assert src.count('slot->arguments, 1, 0)')==1 and src.count('slot->arguments, 2, 0)')==1
assert 'mtl_framegen_resume()' in (root/'dm/gfx/nvn/hle_nvn.c').read_text()
# A pending snapshot must wake the worker only through its event listener.
assert '} else native30_idle_wake();' in section(idle, 'static void native30_idle_frame', 'static void native30_idle_diag')
