# FlightGear Landing Agent

## Project Overview

This project implements a rule-based autonomous landing agent for an aircraft in the FlightGear flight simulator.

The agent monitors the aircraft state and makes landing decisions using a set of expert rules. The landing process is divided into several phases, each with different target flight parameters such as airspeed, sink rate, pitch angle, and braking behavior.

The project was created as an Artificial Intelligence assignment demonstrating the application of rule-based reasoning in a simulation environment.

---

## Objectives

The main objective was to develop an autonomous agent capable of:

* Performing a stable approach.
* Executing a flare maneuver before touchdown.
* Touching down safely on the runway.
* Rolling out along the runway.
* Bringing the aircraft to a complete stop.

The system uses a rule engine instead of machine learning, making all decisions explainable and deterministic.

---

## Technologies

* Python 3
* FlightGear Flight Simulator
* durable-rules
* Matplotlib
* Pandas

---

## System Architecture

The project consists of the following components:

### FlightGear Client

Responsible for communication with FlightGear through the Telnet interface.

Functions:

* Reading aircraft state.
* Sending control commands.
* Updating aircraft parameters.

### Rule-Based Agent

The agent evaluates the current aircraft state and selects the appropriate flight phase.

Input variables:

* Altitude above ground level (AGL)
* Airspeed
* Vertical speed
* Distance from runway threshold
* Ground contact state

Output variables:

* Target airspeed
* Target sink rate
* Target pitch
* Braking level
* Flight phase

### Experiments Module

Used to generate experimental results and plots without running FlightGear.

---

## Landing Phases

The landing process is divided into several phases:

### FINAL

Stable descent toward the runway.

### FLARE

Reduction of sink rate before touchdown.

### SETTLE

Final stabilization close to the runway.

### TOUCHDOWN

Aircraft contacts the runway.

### ROLLOUT

Aircraft rolls on the runway and decelerates.

### STOPPING

Aircraft comes to a complete stop.

### LOW_SPEED

Recovery phase activated when airspeed becomes dangerously low.

---

## Rule-Based Reasoning

The agent uses a priority-based rule system.

Example rule:

```yaml
- name: TOUCHDOWN
  priority: 90
  conditions:
    altitude_lte: 8
    distance_lte: 0.10
    on_ground: false
```

When the rule conditions are satisfied, the corresponding action becomes active.

Higher-priority rules override lower-priority rules.

---

## Running FlightGear

Example startup command:

```bash
fgfs --fdm=null --telnet=socket,in,60,,5500,tcp
```

The simulator is configured with a disabled internal flight dynamics model so that the external controller has full authority over aircraft movement.

---

## Running the Agent

```bash
python main.py
```

The aircraft will automatically execute the landing procedure.

---

## Running Experiments

Experiments can be executed without launching FlightGear:

```bash
python experiments.py
```

Plots can be generated using:

```bash
python plot_results_better.py
```

Generated results are stored in:

```text
results/
```

---

## Experiments

### Experiment 1 – Braking Strength

Objective:

Evaluate the influence of braking intensity on rollout distance and stopping time.

Compared variants:

* Soft braking
* Normal braking
* Strong braking

Measured metrics:

* Rollout distance
* Time to stop

Result:

Stronger braking reduced both rollout distance and stopping time.

---

### Experiment 2 – Landing Contact Altitude

Objective:

Evaluate the influence of touchdown detection altitude.

Compared variants:

* 0.3 ft
* 0.5 ft
* 0.8 ft

Measured metric:

* Touchdown point

Result:

Higher touchdown detection altitude caused slightly earlier touchdown recognition.

---

### Experiment 3 – Touchdown Sink Rate

Objective:

Evaluate the influence of sink rate during the touchdown phase.

Compared variants:

* -70 fpm
* -95 fpm
* -120 fpm

Measured metric:

* Touchdown point

Result:

Different sink rates produced measurable differences in touchdown location.

---

## Results

The agent successfully:

* Followed a stable glide path.
* Transitioned between all flight phases.
* Performed automatic touchdown.
* Completed runway rollout.
* Stopped the aircraft autonomously.

The experimental results confirmed that landing behavior can be modified through rule parameters without changing the overall system architecture.
