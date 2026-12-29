#!/usr/bin/env python3
"""Run the production time strategy on the host with a clock and motor double.

No ESP32, scale, PlatformIO packages or Python dependencies are required.
"""

from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]

CONTROLLER_STUB = r"""
#pragma once
#include "grind_strategy.h"
enum class GrindPhase { TIME_GRINDING, FINAL_SETTLING, COMPLETED, IDLE, TIME_ADDITIONAL_PULSE, TIMEOUT };
struct GrindLoopData { unsigned long now = 0; };
struct Motor {
    bool running = true;
    int stops = 0;
    void stop() { running = false; ++stops; }
};
class GrindController {
public:
    GrindPhase phase = GrindPhase::TIME_GRINDING;
    unsigned long time_grind_start_ms = 100;
    unsigned long target_time_ms = 1000;
    unsigned long phase_start_time = 0;
    Motor motor;
    Motor* grinder = &motor;
    // Deliberately no scale: completing an elapsed timer cannot require one.
    void final_measurement(const GrindLoopData&) { phase = GrindPhase::COMPLETED; }
};
"""

TEST = r"""
#include "time_grind_strategy.h"
#include "grind_controller.h"
#include <cassert>
#include <climits>
#include <cstdio>

unsigned long test_now = 100;
unsigned long millis() { return test_now; }

int main() {
    TimeGrindStrategy strategy;
    GrindController controller;
    GrindStrategyContext context{&controller};
    GrindSessionDescriptor session;
    session.mode = GrindMode::TIME;
    session.target_time_ms = 1000;

    // Keep the motor running until the deadline, then complete without settling.
    assert(strategy.update(session, context, {1099}));
    assert(controller.motor.running);
    assert(controller.phase == GrindPhase::TIME_GRINDING);
    assert(strategy.update(session, context, {1100}));
    assert(!controller.motor.running);
    assert(controller.motor.stops == 1);
    assert(controller.phase == GrindPhase::COMPLETED);
    assert(!strategy.update(session, context, {1120}));
    assert(controller.motor.stops == 1);

    // A delayed control tick must stop immediately on resuming.
    controller = GrindController{};
    controller.grinder = &controller.motor;
    assert(strategy.update(session, context, {1500}));
    assert(controller.phase == GrindPhase::COMPLETED);
    assert(!controller.motor.running);

    // A zero target stops on the first update.
    controller.phase = GrindPhase::TIME_GRINDING;
    controller.target_time_ms = 0;
    controller.motor.running = true;
    strategy.update(session, context, {1600});
    assert(!controller.motor.running);
    assert(controller.phase == GrindPhase::COMPLETED);

    // Unsigned elapsed-time arithmetic must survive clock rollover.
    controller.phase = GrindPhase::TIME_GRINDING;
    controller.target_time_ms = 1000;
    controller.time_grind_start_ms = ULONG_MAX - 499;
    controller.motor.running = true;
    strategy.update(session, context, {499});
    assert(controller.motor.running);
    strategy.update(session, context, {500});
    assert(!controller.motor.running);
    assert(controller.phase == GrindPhase::COMPLETED);

    // Weight sessions and unrelated phases must not be handled by this strategy.
    session.mode = GrindMode::WEIGHT;
    controller.phase = GrindPhase::TIME_GRINDING;
    controller.motor.running = true;
    assert(!strategy.update(session, context, {5000}));
    assert(controller.motor.running);
    context.controller = nullptr;
    assert(!strategy.update(session, context, {5000}));
    context.controller = &controller;
    session.mode = GrindMode::TIME;

    // Progress is elapsed time, capped at 100%, independent of scale data.
    controller.time_grind_start_ms = 100;
    test_now = 600;
    assert(strategy.progress_percent(session, controller) == 50);
    test_now = 2000;
    assert(strategy.progress_percent(session, controller) == 100);
    strategy.on_exit(session, context);
    assert(strategy.progress_percent(session, controller) == 0);
    controller.time_grind_start_ms = 200;
    strategy.on_enter(session, context, {});
    assert(controller.time_grind_start_ms == 0);

    std::puts("PASS: time-mode deadline, zero target, motor stop, rollover and mode isolation");
}
"""


def main():
    with tempfile.TemporaryDirectory(prefix="time-grind-test-") as temp:
        tree = Path(temp)
        controllers = tree / "controllers"
        controllers.mkdir()
        for name in ("time_grind_strategy.cpp", "time_grind_strategy.h",
                     "grind_strategy.h", "grind_session.h", "grind_mode.h"):
            shutil.copy2(ROOT / "src/controllers" / name, controllers / name)
        (controllers / "grind_controller.h").write_text(CONTROLLER_STUB)
        for directory, name in (("config", "constants.h"), ("logging", "grind_logging.h")):
            (tree / directory).mkdir()
            (tree / directory / name).write_text("#pragma once\n")
        (tree / "Arduino.h").write_text("#pragma once\nunsigned long millis();\n")
        (controllers / "test.cpp").write_text(TEST)
        binary = tree / "test-time-grind"
        subprocess.run([
            "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", f"-I{tree}",
            str(controllers / "time_grind_strategy.cpp"),
            str(controllers / "test.cpp"), "-o", str(binary),
        ], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
