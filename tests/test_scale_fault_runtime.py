"""Run actual missing-conversion worker and active-session fault guard on the host."""
from pathlib import Path
import subprocess,tempfile
ROOT=Path(__file__).resolve().parents[1]
s=(ROOT/'src/tasks/weight_sampling_task.cpp').read_text();worker=s[s.index('void WeightSamplingTask::task_impl()'):s.index('bool WeightSamplingTask::initialize_hx711_hardware()')]
s=(ROOT/'src/controllers/grind_controller.cpp').read_text();a=s.index('    if (mode == GrindMode::WEIGHT && (!weight_sensor');b=s.index('    if (control_loop_paused_)',a);guard=s[a:b]
code=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#define LOG_BLE(...) ((void)0)
#define SYS_TASK_WEIGHT_SAMPLING_INTERVAL_MS 5
#define pdMS_TO_TICKS(x) (x)
using TickType_t=uint32_t;uint32_t now=0;uint32_t millis(){return now;}TickType_t xTaskGetTickCount(){return 0;}int xPortGetCoreID(){return 0;}
void esp_task_wdt_add(void*){}void esp_task_wdt_reset(){}void esp_task_wdt_delete(void*){}
struct WeightSensor{enum class HardwareFault{NONE,NO_DATA};HardwareFault fault=HardwareFault::NONE;bool has_hardware_fault(){return fault!=HardwareFault::NONE;}void set_hardware_fault(HardwareFault f){fault=f;}void update(){}};
struct WeightSamplingTask{WeightSensor* weight_sensor;bool task_running=false,hardware_initialized=false,hardware_validation_passed=false,produce=false;int cycles=0;bool initialize_hx711_hardware(){return true;}void reset_performance_metrics(){}void record_timing(uint32_t,uint32_t){}bool sample_and_feed_weight_sensor(){return produce;}void task_impl();};WeightSamplingTask* active;
void vTaskDelayUntil(TickType_t*,TickType_t){now+=1000;if(++active->cycles==4)active->task_running=false;}
enum class GrindMode{WEIGHT,TIME};enum class GrindPhase{PREDICTIVE,COMPLETED,TIMEOUT};enum class GrindSessionResult{ERROR};struct GrindLoopData{};
struct Motor{int stops=0;void stop(){++stops;}};
struct Controller{WeightSensor* weight_sensor;Motor* grinder;GrindMode mode=GrindMode::WEIGHT;GrindPhase phase=GrindPhase::PREDICTIVE,timeout_phase=phase;GrindSessionResult last_session_result_{};void set_error_message(const char*){}void switch_phase(GrindPhase p,const GrindLoopData&){phase=p;}void check(){GrindLoopData loop_data;
'''+guard+r'''
}};
'''+worker+r'''
int main(){WeightSensor s;WeightSamplingTask task{&s};active=&task;task.task_impl();assert(s.has_hardware_fault());
Motor motor;Controller c{&s,&motor};c.check();assert(motor.stops==1&&c.phase==GrindPhase::TIMEOUT);c.check();assert(motor.stops==1);
c.phase=GrindPhase::PREDICTIVE;c.mode=GrindMode::TIME;c.check();assert(motor.stops==1&&c.phase==GrindPhase::PREDICTIVE);
s={};task=WeightSamplingTask{&s};task.produce=true;now=0;task.task_impl();assert(!s.has_hardware_fault());
puts("PASS: actual worker latches missing conversions,healthy sampling stays healthy,weight fault stops once,and time mode is not converted/aborted by scale fault");}
'''
with tempfile.TemporaryDirectory() as name:
 d=Path(name);(d/'test.cpp').write_text(code);subprocess.run(['c++','-std=c++17','-fsanitize=undefined',str(d/'test.cpp'),'-o',str(d/'test')],check=True);subprocess.run([str(d/'test')],check=True)
