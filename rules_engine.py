from uuid import uuid4
from durable.lang import *


DEFAULT_ACTION = {
    "phase": "FINAL",
    "target_airspeed": 75.0,
    "target_sink_rate": -370.0,
    "target_pitch": -1.0,
    "reason": "Default final approach"
}


def _set_action(c, priority, action):
    current_priority = getattr(c.s, "priority", -1)

    if priority > current_priority:
        c.s.priority = priority
        c.s.action = action


with ruleset("landing"):

    @when_all(m.reset == True)
    def reset(c):
        c.s.priority = -1
        c.s.action = DEFAULT_ACTION.copy()

    @when_all(
        (m.on_ground == False) &
        (m.airspeed_kt < 55) &
        (m.altitude_ft > 120) &
        (m.distance_nm > 0.5)
    )
    def low_speed(c):
        _set_action(c, 100, {
            "phase": "LOW_SPEED",
            "target_airspeed": 80.0,
            "target_sink_rate": -120.0,
            "target_pitch": 1.0,
            "reason": "Too slow - recover speed"
        })

    @when_all(
        (m.on_ground == True) &
        (m.airspeed_kt <= 8)
    )
    def stopping(c):
        _set_action(c, 98, {
            "phase": "STOPPING",
            "target_airspeed": 0.0,
            "target_sink_rate": 0.0,
            "target_pitch": 3.0,
            "reason": "Stopping - final stop"
        })

    @when_all(m.on_ground == True)
    def rollout(c):
        _set_action(c, 95, {
            "phase": "ROLLOUT",
            "target_airspeed": 0.0,
            "target_sink_rate": 0.0,
            "target_pitch": 3.2,
            "reason": "Rollout - braking on runway"
        })

    @when_all(
        (m.on_ground == False) &
        (m.altitude_ft <= 8) &
        (m.distance_nm <= 0.10)
    )
    def touchdown(c):
        _set_action(c, 90, {
            "phase": "TOUCHDOWN",
            "target_airspeed": 40.0,
            "target_sink_rate": -95.0,
            "target_pitch": 2.2,
            "reason": "Touchdown - settle onto runway"
        })

    @when_all(
        (m.on_ground == False) &
        (m.altitude_ft <= 24) &
        (m.distance_nm <= 0.13)
    )
    def settle(c):
        _set_action(c, 80, {
            "phase": "SETTLE",
            "target_airspeed": 48.0,
            "target_sink_rate": -160.0,
            "target_pitch": 1.5,
            "reason": "Settle - continue descending"
        })

    @when_all(
        (m.on_ground == False) &
        (m.altitude_ft <= 50) &
        (m.distance_nm <= 0.17)
    )
    def flare(c):
        _set_action(c, 70, {
            "phase": "FLARE",
            "target_airspeed": 58.0,
            "target_sink_rate": -240.0,
            "target_pitch": 1.3,
            "reason": "Flare - reduce sink rate"
        })

    @when_all(
        (m.on_ground == False) &
        (m.distance_nm <= 3.0)
    )
    def final(c):
        _set_action(c, 50, {
            "phase": "FINAL",
            "target_airspeed": 75.0,
            "target_sink_rate": -370.0,
            "target_pitch": -1.0,
            "reason": "Final approach"
        })


def decide_with_rules(
    altitude_ft,
    airspeed_kt,
    vertical_speed_fpm,
    pitch_deg=0.0,
    roll_deg=0.0,
    heading_deg=0.0,
    distance_nm=999.0,
    on_ground=False
):
    sid = str(uuid4())

    post("landing", {
        "sid": sid,
        "reset": True
    })

    post("landing", {
        "sid": sid,
        "altitude_ft": float(altitude_ft),
        "airspeed_kt": float(airspeed_kt),
        "vertical_speed_fpm": float(vertical_speed_fpm),
        "pitch_deg": float(pitch_deg),
        "roll_deg": float(roll_deg),
        "heading_deg": float(heading_deg),
        "distance_nm": float(distance_nm),
        "on_ground": bool(on_ground)
    })

    state = get_state("landing", sid)
    action = state.get("action", DEFAULT_ACTION.copy())

    try:
        delete_state("landing", sid)
    except Exception:
        pass

    return action.copy()