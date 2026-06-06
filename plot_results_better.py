import os
import pandas as pd
import matplotlib.pyplot as plt


RESULTS_DIR = "experiment_results"
PLOTS_DIR = os.path.join(RESULTS_DIR, "plots_better")

os.makedirs(PLOTS_DIR, exist_ok=True)

runs = pd.read_csv(os.path.join(RESULTS_DIR, "all_runs.csv"))
summary = pd.read_csv(os.path.join(RESULTS_DIR, "summary.csv"))


def save_plot(name):
    path = os.path.join(PLOTS_DIR, name)
    plt.tight_layout()
    plt.savefig(path, dpi=180)
    plt.close()
    print(f"Saved: {path}")


# 1. Baseline profile: pełny profil podejścia
baseline = runs[runs["experiment"] == "braking_normal"]

plt.figure(figsize=(9, 5))
plt.plot(baseline["distance_nm"], baseline["altitude_ft"])
plt.xlabel("Distance from runway threshold [NM]")
plt.ylabel("Altitude AGL [ft]")
plt.title("Baseline approach profile")
plt.gca().invert_xaxis()
plt.grid(True)
save_plot("01_baseline_altitude_profile.png")


# 2. Baseline profile: zoom końcówki lądowania
zoom = baseline[(baseline["distance_nm"] <= 0.25) & (baseline["distance_nm"] >= -0.25)]

plt.figure(figsize=(9, 5))
plt.plot(zoom["distance_nm"], zoom["altitude_ft"])
plt.xlabel("Distance from runway threshold [NM]")
plt.ylabel("Altitude AGL [ft]")
plt.title("Final landing phase - altitude zoom")
plt.gca().invert_xaxis()
plt.grid(True)
save_plot("02_final_altitude_zoom.png")


# 3. Eksperyment hamowania: prędkość od czasu po touchdown
braking_summary = summary[summary["group"] == "braking"]

plt.figure(figsize=(9, 5))

for _, row in braking_summary.iterrows():
    name = row["experiment"]
    touchdown_time = row["touchdown_time_s"]

    data = runs[runs["experiment"] == name].copy()
    data = data[data["time_s"] >= touchdown_time]
    data["time_after_touchdown_s"] = data["time_s"] - touchdown_time

    plt.plot(
        data["time_after_touchdown_s"],
        data["airspeed_kt"],
        label=name
    )

plt.xlabel("Time after touchdown [s]")
plt.ylabel("Airspeed [kt]")
plt.title("Experiment 1: braking strength")
plt.legend()
plt.grid(True)
save_plot("03_braking_after_touchdown.png")


# 4. Eksperyment hamowania: długość dobiegu
braking = summary[summary["group"] == "braking"].copy()

plt.figure(figsize=(8, 5))
plt.bar(braking["experiment"], braking["rollout_distance_nm"])
plt.xlabel("Experiment")
plt.ylabel("Rollout distance [NM]")
plt.title("Experiment 1: rollout distance")
plt.xticks(rotation=15)
plt.grid(axis="y")
save_plot("04_braking_rollout_distance.png")


# 5. Eksperyment wysokości kontaktu: miejsce touchdown
contact = summary[summary["group"] == "contact_altitude"].copy()

plt.figure(figsize=(8, 5))
plt.bar(
    contact["landing_contact_alt_ft"].astype(str),
    contact["touchdown_distance_nm"]
)
plt.xlabel("Landing contact altitude [ft]")
plt.ylabel("Touchdown distance [NM]")
plt.title("Experiment 2: contact altitude vs touchdown point")
plt.grid(axis="y")
save_plot("05_contact_altitude_touchdown_distance.png")


# 6. Eksperyment sink rate: miejsce touchdown
sink = summary[summary["group"] == "touchdown_sink"].copy()

plt.figure(figsize=(8, 5))
plt.bar(
    sink["touchdown_sink_rate"].astype(str),
    sink["touchdown_distance_nm"]
)
plt.xlabel("Touchdown target sink rate [fpm]")
plt.ylabel("Touchdown distance [NM]")
plt.title("Experiment 3: touchdown sink rate vs touchdown point")
plt.grid(axis="y")
save_plot("06_sink_rate_touchdown_distance.png")


# 7. Fazy lotu dla wariantu bazowego
phase_order = {
    phase: i
    for i, phase in enumerate(baseline["phase"].drop_duplicates())
}

phase_data = baseline.copy()
phase_data["phase_id"] = phase_data["phase"].map(phase_order)

plt.figure(figsize=(9, 5))
plt.step(phase_data["time_s"], phase_data["phase_id"], where="post")
plt.xlabel("Time [s]")
plt.ylabel("Flight phase")
plt.title("Rule-based phase changes")
plt.yticks(list(phase_order.values()), list(phase_order.keys()))
plt.grid(True)
save_plot("07_phase_changes.png")


print()
print("Gotowe. Lepsze wykresy są w folderze:")
print(PLOTS_DIR)