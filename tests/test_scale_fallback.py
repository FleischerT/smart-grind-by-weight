"""Compile actual start guards and final measurement against null/faulting sensors."""
from pathlib import Path
import subprocess,tempfile,re
ROOT=Path(__file__).resolve().parents[1]
s=(ROOT/'src/controllers/grind_controller.cpp').read_text()
a=s.index('void GrindController::start_grind(');a=s.index('{',a)+1;b=s.index('    start_time = millis();',a);start=s[a:b]
a=s.index('void GrindController::final_measurement(');b=s.index('\nvoid GrindController::',a+5);final=s[a:b]
header=(ROOT/'src/controllers/grind_controller.h').read_text();phases=re.search(r'enum class GrindPhase \{.*?\};',header,re.S).group()
code=r'''
#include <cassert>
#include <algorithm>
#include <cstdio>
#include <cstdint>
#define LOG_BLE(...) ((void)0)
#define GRIND_PURGE_MODE_DEFAULT 0
#define GRIND_PURGE_AMOUNT_DEFAULT_G 1.f
#define GRIND_PURGE_AMOUNT_MIN_G .1f
#define GRIND_PURGE_AMOUNT_MAX_G 10.f
#define PREF_KEY_GRINDER_MODE "mode"
#define PREF_KEY_GRINDER_AMOUNT_G "amount"
#define NO_WEIGHT_DELIVERED_THRESHOLD_G .2f
uint32_t millis(){return 100;}
enum class GrindMode{TIME,WEIGHT};enum class GrinderPurgeMode{PRIME,PURGE};enum class GrindSessionResult{ERROR};
'''+phases+r'''
struct Sensor{bool fault=false;float weight=18;bool has_hardware_fault(){return fault;}float get_weight_high_latency(){assert(!fault);return weight;}};
struct Prefs{int getInt(const char*,int fallback){return fallback;}float getFloat(const char*,float fallback){return fallback;}};
struct GrindLoopData{};
struct GrindController{Sensor* weight_sensor=nullptr;void* grinder=nullptr;Prefs* preferences=nullptr;bool active=false;int accepted=0;float target_weight=9;uint32_t target_time_ms=5;GrindMode mode=GrindMode::TIME;GrinderPurgeMode grinder_purge_mode_for_session{};float grinder_purge_amount_g_for_session=0;float final_weight=0;GrindPhase phase=GrindPhase::IDLE,timeout_phase=GrindPhase::IDLE;GrindSessionResult last_session_result_{};
 bool is_active(){return active;}void set_error_message(const char*){}void switch_phase(GrindPhase p,const GrindLoopData&){phase=p;}
 void prepare(float target,uint32_t time_ms,GrindMode grind_mode){
'''+start+r'''
 ++accepted;}
 void final_measurement(const GrindLoopData&);
};
'''+final+r'''
int main(){GrindController c;int motor;c.grinder=&motor;
 c.prepare(18,9000,GrindMode::TIME);assert(c.accepted==1&&c.mode==GrindMode::TIME&&c.target_time_ms==9000);c.final_measurement({});assert(c.phase==GrindPhase::COMPLETED&&c.final_weight==0);
 c.prepare(30,100,GrindMode::WEIGHT);assert(c.accepted==1&&c.target_weight==18); // rejected start must not mutate previous session
 Sensor sensor;sensor.fault=true;c.weight_sensor=&sensor;c.prepare(30,100,GrindMode::WEIGHT);assert(c.accepted==1);c.prepare(18,9000,GrindMode::TIME);assert(c.accepted==2);c.final_measurement({});assert(c.phase==GrindPhase::COMPLETED&&c.final_weight==0);
 sensor.fault=false;c.prepare(18,0,GrindMode::WEIGHT);assert(c.accepted==3&&c.mode==GrindMode::WEIGHT);c.final_measurement({});assert(c.final_weight==18&&c.phase==GrindPhase::COMPLETED);
 c.active=true;c.prepare(9,100,GrindMode::TIME);assert(c.accepted==3&&c.mode==GrindMode::WEIGHT&&c.target_weight==18);
 puts("PASS: actual null/fault/healthy start guards,latched session on rejected/repeated starts,and scale-independent time completion");}
'''
with tempfile.TemporaryDirectory() as name:
 d=Path(name);(d/'test.cpp').write_text(code);subprocess.run(['c++','-std=c++17','-fsanitize=undefined',str(d/'test.cpp'),'-o',str(d/'test')],check=True);subprocess.run([str(d/'test')],check=True)
