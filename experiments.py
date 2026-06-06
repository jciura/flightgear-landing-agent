import csv
import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

from rules_engine import decide_with_rules


START_DISTANCE_NM = 3.0
START_ALTITUDE_FT = 900.0
START_AIRSPEED_KT = 95.0

TARGET_HEADING = 318.0

SIM_HZ = 60.0
BASE_DT = 1.0 / SIM_HZ

TIME_SCALE = 2.0

LANDING_CONTACT_DISTANCE_NM = 0.14

MAX_SIM_TIME_S = 220.0

RESULTS_DIR = "experiment_results"


@dataclass
class ExperimentConfig:
    name: str
    group: str

    decel_rollout: float = 3.0
    decel_slow_rollout: float = 4.0
    decel_stopping: float = 5.0

    landing_contact_alt_ft: float = 0.5
    touchdown_sink_rate: float = -95.0

    time_scale: float = TIME_SCALE


def clamp(value, min_value, max_value):
    return max(min_value, min(max_value, value))


def smooth_by_time(current, target, dt, time_constant):
    if time_constant <= 0:
        return target

    alpha = 1.0 - math.exp(-dt / time_constant)
    return current + (target - current) * alpha


def move_towards(current, target, max_step):
    diff = target - current
    diff = clamp(diff, -max_step, max_step)
    return current + diff


def get_action(
    altitude_ft,
    airspeed_kt,
    vertical_speed_fpm,
    pitch_deg,
    distance_nm,
    on_ground,
    config: ExperimentConfig
):
    action = decide_with_rules(
        altitude_ft=altitude_ft,
        airspeed_kt=airspeed_kt,
        vertical_speed_fpm=vertical_speed_fpm,
        pitch_deg=pitch_deg,
        roll_deg=0.0,
        heading_deg=TARGET_HEADING,
        distance_nm=distance_nm,
        on_ground=on_ground
    ).copy()

    # Eksperyment 3:
    # Wymuszamy różne target_sink_rate tylko w fazie TOUCHDOWN.
    if action.get("phase") == "TOUCHDOWN":
        action["target_sink_rate"] = config.touchdown_sink_rate
        action["reason"] = f"Touchdown sink experiment: {config.touchdown_sink_rate}"

    return action


def simulate_landing(config: ExperimentConfig):
    sim_dt = BASE_DT * config.time_scale

    time_s = 0.0
    distance_nm = START_DISTANCE_NM
    altitude_ft = START_ALTITUDE_FT
    airspeed_kt = START_AIRSPEED_KT
    vertical_speed_fpm = -100.0
    pitch_deg = 0.0
    on_ground = False

    touchdown = None
    stopped = None
    rows: List[Dict] = []

    while time_s <= MAX_SIM_TIME_S:
        action = get_action(
            altitude_ft=altitude_ft,
            airspeed_kt=airspeed_kt,
            vertical_speed_fpm=vertical_speed_fpm,
            pitch_deg=pitch_deg,
            distance_nm=distance_nm,
            on_ground=on_ground,
            config=config
        )

        phase = action["phase"]
        target_airspeed = float(action["target_airspeed"])
        target_sink_rate = float(action["target_sink_rate"])
        target_pitch = float(action["target_pitch"])

        if not on_ground and phase in ["ROLLOUT", "SLOW_ROLLOUT", "STOPPING"]:
            phase = "TOUCHDOWN"
            target_airspeed = min(airspeed_kt, 40.0)
            target_sink_rate = config.touchdown_sink_rate
            target_pitch = 2.2

        if on_ground:
            altitude_ft = 0.0
            vertical_speed_fpm = 0.0
        else:
            vertical_speed_fpm = smooth_by_time(
                vertical_speed_fpm,
                target_sink_rate,
                sim_dt,
                time_constant=0.45
            )

            if altitude_ft <= 5.0 and distance_nm <= 0.18:
                vertical_speed_fpm = max(vertical_speed_fpm, -95.0)

            if altitude_ft <= 1.5 and distance_nm <= 0.18:
                vertical_speed_fpm = max(vertical_speed_fpm, -55.0)

            vertical_speed_fpm = clamp(vertical_speed_fpm, -900.0, 100.0)

            next_altitude_ft = altitude_ft + vertical_speed_fpm / 60.0 * sim_dt

            if (
                distance_nm <= LANDING_CONTACT_DISTANCE_NM
                and (
                    altitude_ft <= config.landing_contact_alt_ft
                    or next_altitude_ft <= 0.0
                )
            ):
                altitude_ft = 0.0
                vertical_speed_fpm = 0.0
                on_ground = True

                if touchdown is None:
                    touchdown = {
                        "time_s": time_s,
                        "distance_nm": distance_nm,
                        "airspeed_kt": airspeed_kt,
                        "vertical_speed_fpm": vertical_speed_fpm,
                    }

                action = get_action(
                    altitude_ft=altitude_ft,
                    airspeed_kt=airspeed_kt,
                    vertical_speed_fpm=vertical_speed_fpm,
                    pitch_deg=pitch_deg,
                    distance_nm=distance_nm,
                    on_ground=on_ground,
                    config=config
                )

                phase = action["phase"]
                target_airspeed = float(action["target_airspeed"])
                target_sink_rate = float(action["target_sink_rate"])
                target_pitch = float(action["target_pitch"])
            else:
                altitude_ft = max(0.0, next_altitude_ft)

        if on_ground:
            if phase == "STOPPING":
                decel_kt_per_sec = config.decel_stopping
            elif phase == "SLOW_ROLLOUT":
                decel_kt_per_sec = config.decel_slow_rollout
            else:
                decel_kt_per_sec = config.decel_rollout

            airspeed_kt = move_towards(
                airspeed_kt,
                target_airspeed,
                decel_kt_per_sec * sim_dt
            )
        else:
            airspeed_kt = smooth_by_time(
                airspeed_kt,
                target_airspeed,
                sim_dt,
                time_constant=1.2
            )

        airspeed_kt = clamp(airspeed_kt, 0.0, 140.0)

        pitch_deg = smooth_by_time(
            pitch_deg,
            target_pitch,
            sim_dt,
            time_constant=0.35
        )

        distance_nm -= max(airspeed_kt, 0.0) / 3600.0 * sim_dt

        rows.append({
            "experiment": config.name,
            "group": config.group,
            "time_s": round(time_s, 3),
            "phase": phase,
            "distance_nm": round(distance_nm, 5),
            "altitude_ft": round(altitude_ft, 3),
            "airspeed_kt": round(airspeed_kt, 3),
            "target_airspeed_kt": round(target_airspeed, 3),
            "vertical_speed_fpm": round(vertical_speed_fpm, 3),
            "target_sink_rate_fpm": round(target_sink_rate, 3),
            "pitch_deg": round(pitch_deg, 3),
            "target_pitch_deg": round(target_pitch, 3),
            "on_ground": on_ground,
            "landing_contact_alt_ft": config.landing_contact_alt_ft,
            "touchdown_sink_rate": config.touchdown_sink_rate,
            "decel_rollout": config.decel_rollout,
            "decel_slow_rollout": config.decel_slow_rollout,
            "decel_stopping": config.decel_stopping,
        })

        if on_ground and airspeed_kt <= 2.5:
            stopped = {
                "time_s": time_s,
                "distance_nm": distance_nm,
                "airspeed_kt": airspeed_kt,
            }
            break

        if distance_nm < -1.25:
            break

        time_s += sim_dt

    summary = build_summary(config, rows, touchdown, stopped)
    return rows, summary


def build_summary(config, rows, touchdown, stopped):
    if touchdown is None:
        touchdown_time = None
        touchdown_distance = None
        touchdown_speed = None
    else:
        touchdown_time = touchdown["time_s"]
        touchdown_distance = touchdown["distance_nm"]
        touchdown_speed = touchdown["airspeed_kt"]

    if stopped is None:
        stop_time = None
        stop_distance = None
    else:
        stop_time = stopped["time_s"]
        stop_distance = stopped["distance_nm"]

    max_sink_rate = min(row["vertical_speed_fpm"] for row in rows)

    if touchdown_distance is not None and stop_distance is not None:
        rollout_distance_nm = abs(stop_distance - touchdown_distance)
    else:
        rollout_distance_nm = None

    return {
        "experiment": config.name,
        "group": config.group,

        "landing_contact_alt_ft": config.landing_contact_alt_ft,
        "touchdown_sink_rate": config.touchdown_sink_rate,
        "decel_rollout": config.decel_rollout,
        "decel_slow_rollout": config.decel_slow_rollout,
        "decel_stopping": config.decel_stopping,

        "touchdown_time_s": round(touchdown_time, 3) if touchdown_time is not None else "",
        "touchdown_distance_nm": round(touchdown_distance, 5) if touchdown_distance is not None else "",
        "touchdown_speed_kt": round(touchdown_speed, 3) if touchdown_speed is not None else "",

        "stop_time_s": round(stop_time, 3) if stop_time is not None else "",
        "stop_distance_nm": round(stop_distance, 5) if stop_distance is not None else "",
        "rollout_distance_nm": round(rollout_distance_nm, 5) if rollout_distance_nm is not None else "",

        "max_sink_rate_fpm": round(max_sink_rate, 3),
        "stopped": stopped is not None,
    }


def save_csv(path, rows):
    if not rows:
        return

    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def run_all_experiments():
    os.makedirs(RESULTS_DIR, exist_ok=True)

    experiments = [
        # Eksperyment 1: hamowanie
        ExperimentConfig(
            name="braking_soft",
            group="braking",
            decel_rollout=2.0,
            decel_slow_rollout=2.5,
            decel_stopping=3.0,
        ),
        ExperimentConfig(
            name="braking_normal",
            group="braking",
            decel_rollout=3.0,
            decel_slow_rollout=4.0,
            decel_stopping=5.0,
        ),
        ExperimentConfig(
            name="braking_strong",
            group="braking",
            decel_rollout=4.0,
            decel_slow_rollout=5.0,
            decel_stopping=7.0,
        ),

        # Eksperyment 2: wysokość wykrycia kontaktu z pasem
        ExperimentConfig(
            name="contact_low_03",
            group="contact_altitude",
            landing_contact_alt_ft=0.3,
        ),
        ExperimentConfig(
            name="contact_normal_05",
            group="contact_altitude",
            landing_contact_alt_ft=0.5,
        ),
        ExperimentConfig(
            name="contact_high_08",
            group="contact_altitude",
            landing_contact_alt_ft=0.8,
        ),

        # Eksperyment 3: prędkość opadania w TOUCHDOWN
        ExperimentConfig(
            name="touchdown_soft_m70",
            group="touchdown_sink",
            touchdown_sink_rate=-70.0,
        ),
        ExperimentConfig(
            name="touchdown_normal_m95",
            group="touchdown_sink",
            touchdown_sink_rate=-95.0,
        ),
        ExperimentConfig(
            name="touchdown_hard_m120",
            group="touchdown_sink",
            touchdown_sink_rate=-120.0,
        ),
    ]

    all_rows = []
    summaries = []

    for config in experiments:
        rows, summary = simulate_landing(config)

        save_csv(
            os.path.join(RESULTS_DIR, f"{config.name}.csv"),
            rows
        )

        all_rows.extend(rows)
        summaries.append(summary)

        print(
            f"{config.name:24s} | "
            f"touchdown={summary['touchdown_distance_nm']} NM | "
            f"stop={summary['stop_distance_nm']} NM | "
            f"stopped={summary['stopped']}"
        )

    save_csv(os.path.join(RESULTS_DIR, "all_runs.csv"), all_rows)
    save_csv(os.path.join(RESULTS_DIR, "summary.csv"), summaries)

    print()
    print("Zapisano wyniki do folderu:")
    print(f"  {RESULTS_DIR}")
    print()
    print("Najważniejsze pliki:")
    print(f"  {os.path.join(RESULTS_DIR, 'summary.csv')}")
    print(f"  {os.path.join(RESULTS_DIR, 'all_runs.csv')}")


def filter_rows(rows, group):
    return [row for row in rows if row["group"] == group]


def group_by_experiment(rows):
    grouped = {}

    for row in rows:
        grouped.setdefault(row["experiment"], []).append(row)

    return grouped


if __name__ == "__main__":
    run_all_experiments()