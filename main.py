import csv
import time
import math

from flightgear_client import FlightGearClient
from rules_engine import decide_with_rules


RUNWAY_LAT = 37.509187
RUNWAY_LON = -122.246506
TARGET_HEADING = 318.0

RUNWAY_SURFACE_ALT_FT = 9.5
LANDING_CONTACT_ALT_FT = 0.5
LANDING_CONTACT_DISTANCE_NM = 0.14

START_DISTANCE_NM = 3.0
START_ALTITUDE_FT = 900.0
START_AIRSPEED_KT = 95.0

SIM_HZ = 60.0
LOOP_DT = 1.0 / SIM_HZ

FG_UPDATE_HZ = 60.0
FG_UPDATE_DT = 1.0 / FG_UPDATE_HZ

TIME_SCALE = 2.0
LOG_FILE = "landing_log.csv"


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


def destination_point(lat_deg, lon_deg, bearing_deg, distance_nm):
    radius_nm = 3440.065

    lat1 = math.radians(lat_deg)
    lon1 = math.radians(lon_deg)
    bearing = math.radians(bearing_deg)
    distance_ratio = distance_nm / radius_nm

    lat2 = math.asin(
        math.sin(lat1) * math.cos(distance_ratio)
        + math.cos(lat1) * math.sin(distance_ratio) * math.cos(bearing)
    )

    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(distance_ratio) * math.cos(lat1),
        math.cos(distance_ratio) - math.sin(lat1) * math.sin(lat2)
    )

    return math.degrees(lat2), math.degrees(lon2)


def compute_aircraft_position(distance_nm):
    if distance_nm >= 0:
        return destination_point(
            RUNWAY_LAT,
            RUNWAY_LON,
            (TARGET_HEADING + 180.0) % 360.0,
            distance_nm
        )

    return destination_point(
        RUNWAY_LAT,
        RUNWAY_LON,
        TARGET_HEADING,
        abs(distance_nm)
    )


def altitude_to_flightgear(altitude_agl_ft):
    return RUNWAY_SURFACE_ALT_FT + max(0.0, altitude_agl_ft)


def main():
    fg = FlightGearClient()
    fg.connect()

    print("Start demo-agenta.")
    print("FlightGear powinien być uruchomiony z --fdm=null.")
    print("CTRL+C kończy.")

    distance_nm = START_DISTANCE_NM
    altitude_ft = START_ALTITUDE_FT
    airspeed_kt = START_AIRSPEED_KT
    vertical_speed_fpm = -100.0
    pitch_deg = 0.0
    on_ground = False

    visual_airspeed_kt = airspeed_kt
    visual_vspeed_fps = vertical_speed_fpm / 60.0

    last_time = time.perf_counter()
    last_fg_update = 0.0
    sim_time = 0.0
    loop_counter = 0

    log_file = open(LOG_FILE, "w", newline="", encoding="utf-8")
    logger = csv.DictWriter(log_file, fieldnames=[
        "time_s",
        "phase",
        "distance_nm",
        "altitude_ft",
        "fg_altitude_ft",
        "airspeed_kt",
        "target_airspeed_kt",
        "vertical_speed_fpm",
        "target_sink_rate_fpm",
        "pitch_deg",
        "target_pitch_deg",
        "on_ground"
    ])
    logger.writeheader()

    try:
        while True:
            now = time.perf_counter()
            dt = clamp(now - last_time, 0.001, 0.05)
            last_time = now

            sim_dt = dt * TIME_SCALE
            sim_time += sim_dt

            action = decide_with_rules(
                altitude_ft=altitude_ft,
                airspeed_kt=airspeed_kt,
                vertical_speed_fpm=vertical_speed_fpm,
                pitch_deg=pitch_deg,
                roll_deg=0.0,
                heading_deg=TARGET_HEADING,
                distance_nm=distance_nm,
                on_ground=on_ground
            )

            phase = action["phase"]
            target_airspeed = action["target_airspeed"]
            target_sink_rate = action["target_sink_rate"]
            target_pitch = action["target_pitch"]
            reason = action["reason"]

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

                next_altitude = altitude_ft + vertical_speed_fpm / 60.0 * sim_dt

                if (
                    distance_nm <= LANDING_CONTACT_DISTANCE_NM
                    and (
                        altitude_ft <= LANDING_CONTACT_ALT_FT
                        or next_altitude <= 0.0
                    )
                ):
                    altitude_ft = 0.0
                    vertical_speed_fpm = 0.0
                    on_ground = True
                else:
                    altitude_ft = max(0.0, next_altitude)

            if on_ground:
                if phase == "STOPPING":
                    decel_kt_per_sec = 5.0
                else:
                    decel_kt_per_sec = 3.5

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

            distance_nm -= max(airspeed_kt, 0.0) / 3600.0 * sim_dt
            aircraft_lat, aircraft_lon = compute_aircraft_position(distance_nm)

            if on_ground:
                fg_altitude_ft = RUNWAY_SURFACE_ALT_FT
                visual_vspeed_fps = 0.0
            else:
                fg_altitude_ft = altitude_to_flightgear(altitude_ft)
                visual_vspeed_fps = smooth_by_time(
                    visual_vspeed_fps,
                    vertical_speed_fpm / 60.0,
                    sim_dt,
                    time_constant=0.25
                )

            pitch_deg = smooth_by_time(
                pitch_deg,
                target_pitch,
                sim_dt,
                time_constant=0.35
            )

            visual_airspeed_kt = smooth_by_time(
                visual_airspeed_kt,
                airspeed_kt,
                dt,
                time_constant=0.50
            )

            last_fg_update += dt

            if last_fg_update >= FG_UPDATE_DT:
                last_fg_update = 0.0

                fg.set_many({
                    "/position/latitude-deg": aircraft_lat,
                    "/position/longitude-deg": aircraft_lon,
                    "/position/altitude-ft": fg_altitude_ft,

                    "/orientation/heading-deg": TARGET_HEADING,
                    "/orientation/roll-deg": 0.0,
                    "/orientation/pitch-deg": pitch_deg,

                    "/velocities/airspeed-kt": visual_airspeed_kt,
                    "/velocities/vertical-speed-fps": visual_vspeed_fps,
                })

                logger.writerow({
                    "time_s": round(sim_time, 3),
                    "phase": phase,
                    "distance_nm": round(distance_nm, 4),
                    "altitude_ft": round(altitude_ft, 2),
                    "fg_altitude_ft": round(fg_altitude_ft, 2),
                    "airspeed_kt": round(airspeed_kt, 2),
                    "target_airspeed_kt": round(target_airspeed, 2),
                    "vertical_speed_fpm": round(vertical_speed_fpm, 2),
                    "target_sink_rate_fpm": round(target_sink_rate, 2),
                    "pitch_deg": round(pitch_deg, 2),
                    "target_pitch_deg": round(target_pitch, 2),
                    "on_ground": on_ground
                })

            loop_counter += 1

            if loop_counter % 30 == 0:
                print(
                    f"DIST:{distance_nm:6.2f} NM | "
                    f"ALT:{altitude_ft:6.1f} ft | "
                    f"SPD:{airspeed_kt:5.1f}/{target_airspeed:5.1f} kt | "
                    f"VS:{vertical_speed_fpm:7.1f}/{target_sink_rate:7.1f} fpm | "
                    f"PITCH:{pitch_deg:4.1f}/{target_pitch:4.1f} | "
                    f"{phase:10s} | "
                    f"GND:{on_ground} | "
                    f"{reason}"
                )

            if on_ground and airspeed_kt <= 2.5:
                print("Demo zakończone: samolot przyziemił i wyhamował.")
                break

            if distance_nm < -1.20:
                print("Demo przerwane: samolot minął bezpieczną strefę pasa.")
                break

            elapsed = time.perf_counter() - now
            time.sleep(max(0.0, LOOP_DT - elapsed))

    except KeyboardInterrupt:
        print("Zatrzymano demo-agenta.")

    finally:
        log_file.close()

        try:
            fg.set_many({
                "/velocities/vertical-speed-fps": 0.0,
            })
        except Exception:
            pass

        fg.close()
        print(f"Zapisano log do: {LOG_FILE}")


if __name__ == "__main__":
    main()