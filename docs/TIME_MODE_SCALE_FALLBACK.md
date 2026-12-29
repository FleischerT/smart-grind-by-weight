# Time-mode completion without a scale

This follow-up to upstream PR #135 keeps its manually selected time-mode startup
path and closes the remaining scale dependencies after the motor deadline.
TimeGrindStrategy now stops the motor and completes directly, without waiting
for FINAL_SETTLING from a missing/unresponsive sensor. Final measurement is
null/fault safe; it reports 0 when there is no usable weight, rather than reading
stale data as a valid final measurement.

Weight-driven auto actions and mechanical/noise failsafes do not gate manual
time operation. The universal grind timeout and user stop remain active. A weight
run stops on a reported scale fault; it never silently becomes a time run.
The sample worker latches NO_DATA after 2 s without conversions, so stale data is
not treated as a healthy sensor. Fault recovery still requires restart/checks.
A rejected or repeated start does not mutate an existing session's mode/targets.

Run `python 3 tests/test_time_grind_strategy.py` and
`python 3 tests/test_scale_fallback.py`. They compile actual strategy/start/final
measurement code against a motor/sensor double and check deadlines,zero targets,
clock wrap,null/fault/healthy sensors and unchanged session state after rejection.
Production firmware is also compiled. These checks do not drive a physical motor.
