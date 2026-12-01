# 1. Overview

This project is a 3D Python simulation built using VPython. It features a computer-controlled fan that keeps a ball suspended at a chosen point inside a box, similar to balancing a ball above a hairdryer. If the user drags, throws, or otherwise moves the ball, the fan attempts to bring it back to its target position.

The controller knows the value of gravity but is deliberately not given the ball's mass. Both values can be changed while the simulation is running, so the controller has to estimate the ball's mass by observing how it responds to the airflow. The fan can move around, point in any direction, and adjust its airflow. It also uses predictive avoidance to stay clear of the ball while doing so.

The main purpose of the project is to understand feedback control and online parameter estimation from the physics level up. These are also problems that appear in real-world applications, such as drones carrying unknown loads and systems that handle objects without physical contact.

The project also includes a second mode: volleyball. Here, two fans are placed on opposite sides of a net and attempt to rally the ball back and forth. This mode reuses the same physics engine, jet model, and mass estimator as the main simulation.

# 2. Goals

The main goal was to create a system in which a fan could keep a ball of unknown mass hovering at a chosen position, recover it after being thrown, and continuously estimate its mass as it changes.

I also wanted automated tests to verify these behaviours, measure how closely the fan approaches the ball, and make sure the system works reliably under different conditions. On top of that, I wanted the simulation to be interactive, with graphs and statistics that make it easier to understand what is happening.

All the original goals were achieved. The interactive features eventually expanded to include an estimator on/off switch, an X-ray view showing the controller's decisions, a recovery stopwatch, a live mass graph, and the additional volleyball mode.

# 3. Architecture

The code is divided into separate layers, with each layer communicating only with the one below it. An important design choice was to keep the physics and control code independent of VPython. This means almost everything can be tested without opening the graphical interface.

```sql
App / Volleyball window   (VPython: drawing, sliders, buttons, mouse)
        │  reads state for drawing; passes user actions in
        ▼
Controller                (decides what the fan should do)
   ├── PID ×3              (one per axis)
   └── MassEstimator       (learns the ball's mass)
        │  sees only an Observation; outputs a FanCommand
        ▼
Fan                        (applies the command within its limits)
        ▼
World                      (moves the ball: gravity, jet force, walls)
   └── JetModel            (air speed and force at any point)
```

### One simulation step (1/240 s)

Each simulation step follows this sequence:

1. The app creates an `Observation` using information from the world. This includes the ball's position and velocity, whether it is being held or touching a wall, gravity, the target position, the fan's current state, and the camera direction. The ball's mass is intentionally excluded.
2. The controller uses this observation to generate a `FanCommand`, which specifies where the fan should move, which direction it should face, and how strongly it should blow.
3. The fan moves towards the requested position and direction, while respecting its speed, acceleration, and turning limits.
4. The world applies gravity and the force from the air jet, updates the ball's position and velocity, and handles any wall collisions.

Four physics steps are calculated for every displayed frame, giving a display rate of 60 frames per second.

**The separation between `Observation` and `World` is one of the most important design decisions in the project.** The controller never receives the World object, so it has no way of directly accessing the ball's actual mass. It only receives an Observation that does not contain a mass field. This ensures that the mass estimator is actually learning the mass from the ball's behaviour rather than simply reading it from the simulation.

# 4. Class Responsibilities

Each class has a specific responsibility and is only allowed to access the information it needs.

| Class | Owns | Allowed to know | Must never know |
|---|---|---|---|
| Ball | Position, velocity, radius, mass | Nothing; it is just a data container | N/A |
| World | Ball, box corners, gravity, restitution, held flag, release-speed cap, fan, jet model | The true physical state of the simulation | Controller internals, mass estimate, VPython |
| JetModel | Air density, drag coefficient, jet decay, spread, centring strength | Positions, velocities, fan aim and airflow passed into each call | World, Fan object, ball mass or scene state |
| Fan | Position, velocity, aim direction, turning speed, airflow and movement limits | The latest command from the controller | Ball and its mass |
| PID | Gains, integral total, previous error, output limits | The error and timestep passed to it | What it is controlling |
| MassEstimator | Current mass estimate, forgetting factor, running sums | Observed acceleration minus gravity and modelled air force | True mass |
| Controller | Three PIDs, mass estimator, mode state, orbit angle, dodge state, hold time and last decision | An Observation | True mass and World object |
| RecoveryTimer | Stopwatch state, closest approach and best times for different settings | Ball and fan positions, ball velocity and target | Anything else |
| App | VPython objects, sliders, buttons, mouse handlers and drag history | All simulation state for drawing; passes user actions into the World | Physics or control logic |

# 5. Key Interfaces

### Observation: What the controller receives

The `Observation` object contains the following information at every simulation step:

| Field | Type | Units | Meaning |
|---|---|---|---|
| ball_position | 3-vector | m | Current position of the ball |
| ball_velocity | 3-vector | m/s | Current velocity of the ball |
| held | bool | N/A | Whether the user is holding the ball |
| gravity | 3-vector | m/s² | Gravity as set by the user |
| target | 3-vector | m | Desired position of the ball |
| fan_position | 3-vector | m | Current position of the fan |
| fan_direction | 3-vector | Unit vector | Direction the fan is pointing |
| fan_airflow | float | m/s | Current airflow speed |
| in_contact | bool | N/A | Whether the ball is touching a wall, floor or ceiling |
| view_direction | 3-vector | Unit vector | Camera direction, used to orbit the held ball in the screen plane |

The ball's mass is deliberately missing from this interface.

### FanCommand: What the controller outputs

The controller produces a `FanCommand` containing:

| Field | Type | Units | Meaning |
|---|---|---|---|
| target_position | 3-vector | m | Position the fan should move towards |
| tilt | float | rad | Angle from the y-axis describing the direction the fan should face |
| turn | float | rad | Angle from the x-axis to the direction's projection on the xz-plane |
| airflow | float | m/s | Required airflow speed to move the ball or keep it suspended |

These two interfaces keep the controller separate from the actual physics implementation.

# 6. Control Design

The controller converts an `Observation` into a `FanCommand` through the following steps.

### 1. Calculate the error

The controller first calculates the difference between the target position and the ball's current position:

`error = target - ball_position`

This gives a 3D error vector showing how far the ball is from where it should be.

### 2. Calculate the desired acceleration

For each axis, the controller multiplies the position error by a proportional gain of 20 and subtracts damping based on the ball's measured velocity:

`desired_acceleration = 20 × error - 10 × velocity`

The result is limited to ±15 m/s² on each axis.

Although the project originally used a PID controller, the final implementation is effectively a **PD controller with gravity feedforward**. The integral gain is set to zero because the integral term caused overshoot and a slow drift during tuning. Since gravity is already handled separately, the integral term was not necessary.

Another important decision was to use the measured velocity for damping instead of calculating the derivative of the error. Differentiating the error caused a sudden spike whenever the user moved the target, known as a derivative kick. Using the ball's actual velocity provides the braking effect without this problem.

### 3. Calculate the required air force

Once the desired acceleration is known, the controller calculates the force that the fan needs to produce:

`F = estimated_mass × (desired_acceleration - gravity)`

The gravity term acts as feedforward. Since the controller already knows gravity, it can compensate for it directly instead of relying entirely on feedback.

The only unknown in this calculation is the mass, which comes from the estimator.

### 4. Position and aim the fan

The fan is pointed in the direction of the required force and positioned 0.45 m behind the ball along that direction. This distance is called the standoff distance.

However, the fan does not aim at the ball's current position. Instead, it aims towards where the ball is expected to be 0.15 seconds later. This lead time accounts for the fact that the fan needs time to move into position.

The predicted position is calculated using the ball's current velocity and gravity.

### 5. Calculate the required airflow

The fan cannot directly control the force applied to the ball. It can only control the speed of the air leaving its nozzle.

The controller therefore works backwards through the jet model to find the nozzle speed required to produce the desired force.

Since the fan is aimed directly at the ball, the ball is assumed to be on the jet's centre line. This simplifies the calculation into two equations.

First, the air speed required at the ball is calculated using the drag equation:

`u = √(2F / (ρ × C_d × A))`

Next, the required nozzle speed is calculated using the jet's decay model:

`U₀ = u / min(1, k × D / z)`

For example, holding a 0.05 kg ball requires approximately 7.4 m/s of air at the ball. If the fan is 0.3 m away, this translates to a nozzle speed of roughly 7.6 m/s.

The final result is restricted to the fan's airflow range of 0–40 m/s.

Since drag depends on the velocity of the air relative to the ball, the ball's own velocity along the jet direction is also added to the required air speed.

This calculation uses a **centreline approximation**. It assumes the ball is directly in the middle of the jet and ignores the reduction in air speed when the ball moves away from the centre. The feedback controller corrects for the difference.

### 6. Movement limits and collision avoidance

The box restricts where the ball can move. The controller also tries to keep the fan at least 0.32 m away from the ball.

It predicts whether an incoming throw is likely to pass inside this clearance radius. If a dodge is required, the controller temporarily calculates a waypoint 3 m away from the fan's current position.

The larger waypoint gives the fan enough room to accelerate instead of immediately slowing down as it approaches a nearby target. However, the current single-waypoint avoidance system is not perfect. During recovery, the fan can still come within the 0.25 m contact threshold.

A simple estimate can be used to understand how much distance the fan needs to dodge a throw.

Assume:
- The ball travels in a straight line at a constant speed `v`.
- The fan starts at rest.
- The contact distance is `r`.
- The fan accelerates sideways at `a`.

Moving sideways by a distance `r` takes:

`t = √(2r/a)`

Allowing this amount of time before the ball reaches the original contact boundary gives the required starting distance:

`d = r + v × √(2r/a)`

Using `r = 0.25 m` and `a = 80 m/s²`, the required distances are approximately:

- 0.72 m for a 6 m/s throw.
- 1.04 m for a 10 m/s throw.

This calculation only describes the basic sidestep geometry. In the actual simulation, the separation also depends on the ball's direction, gravity, drag and the fan's initial velocity.

### 7. Mass estimation

The estimator updates its mass estimate whenever the ball is free, meaning it is not being held and has not touched a wall in either the current or previous step.

It receives two values:

- `x`: The measured acceleration minus gravity.
- `F`: The air force predicted by the jet model.

It then fits the relationship:

`F = m × x`

using a least-squares approach.

Two running sums are maintained:

- `Σ(x × x)`
- `Σ(x × F)`

Before adding each new sample, both sums are multiplied by a forgetting factor of 0.99. The mass estimate is then calculated as their ratio:

`estimated_mass = Σ(x × F) / Σ(x × x)`

The forgetting factor gradually reduces the influence of older measurements, allowing the estimator to respond to changes in mass within roughly a second.

Measurements involving acceleration above 50 m/s² are rejected. This acts as a simple filter against unusually large values. The estimator also rejects any result that is negative, infinite or otherwise invalid.

Wall collisions are excluded because the estimator cannot distinguish the force from a bounce from the force produced by the fan. Including those measurements caused sudden jumps in the estimated mass.

The **estimator switch** allows the user to turn mass estimation off. When disabled, the controller assumes a fixed mass of 0.05 kg.

If the actual ball is heavier, the controller underestimates the force required to support it. The ball consequently settles below the target. Since the integral term has been removed, there is no mechanism to gradually compensate for this missing force.

This makes it easy to see what the mass estimator contributes to the system.

# 7. Operating Modes

The fan has four main operating modes.

- **Hover:** The fan keeps the ball at the target position using the control system described above and the current mass estimate.

- **Recover:** When the user releases or throws the ball, the fan attempts to bring it back to the target while avoiding contact. This uses the same control system as hovering, but with the clearance detour and predictive dodge enabled.

- **Orbit:** While the user holds the ball, the fan moves around it at a distance of 0.6 m, following a circular path in the plane facing the camera. The jet is switched off, and the fan occasionally makes random sidesteps before returning to its orbit. The PID controllers are reset when the ball is released so they can start fresh.

- **Impatient:** If the user holds the ball for more than 30 seconds, the fan turns towards the viewer and displays a "Put the ball down." message.

# 8. Physics Model and Assumptions

The simulation uses several simplified physics models to keep the system manageable while still producing realistic behaviour.

### Integration

Physics advances in fixed steps of 1/240 seconds. Four steps are calculated per frame while the display runs at 60 frames per second.

The simulation uses semi-implicit Euler integration. Velocity is updated using acceleration first, and position is then updated using the new velocity. This requires very little additional computation compared to basic Euler integration but provides better numerical stability.

### Gravity

Gravity is modelled as a constant acceleration. The user can change its value through a slider, and the controller is given the updated value.

### Walls

The ball can bounce off all six walls of the box.

When it hits a wall, its position is corrected so that it sits exactly on the boundary. The velocity component pointing into the wall is reversed and multiplied by a restitution coefficient of 0.8.

This means the ball retains 64% of its kinetic energy in the direction perpendicular to the wall. Its velocity parallel to the wall remains unchanged.

Very slow bounces, below 5 cm/s, are treated as coming to rest. This prevents endless tiny bounces when the ball settles on the floor.

### Air drag

Air resistance and the force produced by the fan use the same drag equation:

`F = ½ × ρ × C_d × A × |u| × u`

Where:

- `ρ = 1.2 kg/m³` is the air density.
- `C_d = 0.47` is the drag coefficient for a sphere.
- `A` is the ball's cross-sectional area.
- `u` is the velocity of the air relative to the ball.

The same equation also slows the ball down when it moves through still air.

**Simplification:** The model uses a constant drag coefficient and does not account for spin or wake effects.

### The air jet

The jet model assumes that air travels at the nozzle speed along the centre line for a short distance, called the potential core. Its length is approximately `k × D`, or about 5.8 nozzle diameters.

After this point, the air speed gradually decreases, approximately in proportion to the inverse of the distance.

Across the width of the jet, the air speed follows a bell-shaped profile. The width of this profile increases linearly with distance from the nozzle.

**Simplification:** This is an empirical round-jet model based on published fluid mechanics research, not a full fluid simulation. It does not model the surrounding air being drawn into the jet.

### Centring force

The simulation includes an additional force that pulls the ball towards the centre line of the air jet.

This force is proportional to the local air speed and the ball's distance from the centre line. Its strength is controlled by a tunable parameter called `K_CENTER`.

This allows the fan to hold the ball even when the jet is tilted.

**Simplification:** This is the least certain part of the physics model. Results that depend heavily on it, such as the maximum angle at which the fan can hold the ball, should be treated as qualitative rather than exact.

### Holding and releasing the ball

While the user holds the ball, its physics is paused and its position follows the mouse along a plane facing the camera. Its position is also restricted to remain inside the box.

When released, the ball receives a velocity calculated from the mouse movement over the previous 0.1 seconds. This release velocity is capped at 10 m/s.

### The fan

The fan has the following movement limits:

- Maximum speed: 40 m/s.
- Maximum acceleration: 80 m/s².
- Maximum turning speed: 12 rad/s.
- Maximum turning acceleration: 60 rad/s².
- Airflow range: 0–40 m/s.

It slows down as it approaches its target so that it can stop without overshooting.

The drawn propeller extends approximately 0.15 m from the fan's centre. The physics model does not include an actual collision response between the fan and ball. Instead, tests use a centre-to-centre distance of 0.25 m as the contact threshold. This accounts for the blade reach and the ball's 0.1 m radius.

# 9. Technology Choices

### Python 3.12

The project uses Python 3.12 because newer versions, particularly 3.14, caused compatibility issues with VPython's dependencies.

The project runs inside a virtual environment with Python 3.12. Setuptools is also pinned below version 81 because VPython still depends on a feature removed in later versions.

### NumPy

All positions, velocities and forces are represented using NumPy arrays. This allows the same physics and control code to work in different numbers of dimensions, making a 2D fallback possible without rewriting the mathematics.

One issue encountered on this machine was that Windows blocked `numpy.random`, so the tests use Python's built-in `random` module instead.

### VPython

VPython was chosen over Pygame when the project moved to 3D. It makes it easy to draw spheres, boxes and other objects, and includes camera rotation, zoom and slider widgets.

Its built-in object-picking system did not return the expected results in this setup, so a custom hit test was implemented for grabbing the ball.

The simulation window opens as a Microsoft Edge app window, and custom CSS is used to give the page a dark theme.

### Pytest

Pytest is used for automated unit and scenario testing. Tests can be run using:

`python -m pytest`

### Git and GitHub

Git is used for version control, with small and frequent commits throughout development.

The volleyball mode was developed on a separate branch and merged into the main branch once it was working. This kept the main simulation stable while the additional mode was being developed.

# 10. Testing Strategy

Testing was built into the project from the beginning. Since the physics, PID, jet model, estimator and controller do not depend on VPython, they can all be tested without opening the graphical interface.

### Unit tests

Each module is tested independently to make sure its individual rules work correctly.

The tests cover:

- Free fall matching the expected `½gt²` displacement.
- Energy loss during wall collisions.
- Keeping the ball inside the box.
- Preventing a held ball from moving under physics.
- Applying the release-speed limit correctly.
- Stable hovering above a fixed fan.
- Correct PID behaviour, including gains and output limits.
- The jet producing force in the correct direction and weakening with distance.
- The fan respecting its speed, acceleration and turning limits.
- The fan stopping at its target without overshooting.
- The mass estimator converging to the correct value and tracking changes.
- Accurate recovery stopwatch measurements.

### Scenario tests

The scenario tests run the controller, fan and world together without a graphical interface.

For collision avoidance, the tests simulate 15 throws across five directions and three speeds. Each throw starts beyond the calculated physical dodge limit. The tests measure the minimum distance between the fan and ball from release until recovery, comparing it against the 0.25 m contact threshold.

Strict expected failures are used to record cases where the fan successfully avoids the initial throw but comes too close to the ball while returning to its target. A separate test measures the physical dodge limit itself.

Volleyball tests check the net, landing detection and a 30-second error-free rally. During this rally, neither fan is allowed to cross the net.

### Testing the tests

I also made sure that the tests themselves were reliable. New tests are first run against a known bug to confirm that they actually fail when they should.

The number of collected tests is also checked to make sure none are silently skipped.

**Current test result: 54 passed, 4 expected failures.**

# 11. Risks and Fallbacks

| Risk | Planned fallback | What actually happened |
|---|---|---|
| Inverting the jet model becomes unstable near the edge of the jet | Keep the fan aimed directly at the ball or solve numerically | Direct aiming was sufficient, and centreline inversion worked with feedback |
| PID tuning in 3D takes longer than expected | Use more feedforward and tune one axis at a time | PD control with feedforward worked well, so the integral term was removed |
| Mass estimates become too noisy | Smooth acceleration measurements or adjust the forgetting factor | The simulation produced clean measurements because its model and sensing are ideal. The forgetting factor was set to 0.99 |
| Mass and jet strength cannot be distinguished | Accept a small bias and explain it in the presentation | This was not a problem in simulation because the jet model matches the physics exactly. It would become an issue on real hardware |
| The 3D display or interaction becomes too expensive to develop | Use a 2D display with the same physics code | This fallback was not needed |
| The project falls behind schedule | Remove lower-priority features at the November 15 review while protecting mass estimation | Several features were removed, but mass estimation was retained |

# 12. Interactive Features

Several features were added to make the simulation easier to understand and more interesting to experiment with.

### X-ray view

The X-ray view shows what the controller is doing behind the scenes. It includes:

- The ball's predicted path over the next 0.6 seconds, considering gravity only.
- An arrow showing the force requested by the controller.
- A clearance bubble around the ball, which turns red when the fan enters it.
- A marker showing where the controller wants to move the fan.

The controller stores its latest decision so that the app can display it. This feature is purely visual and does not affect the controller's behaviour.

### Recovery stopwatch

The stopwatch measures how long the fan takes to recover the ball after it is released.

Recovery is considered complete when the ball is within 5 cm of the target and moving slower than 0.2 m/s continuously for half a second. The recorded time is the start of this stable period.

The stopwatch also displays the initial throw speed and the fan's closest approach to the ball. It stores the best recovery time for each combination of mass, gravity and estimator setting, and stops tracking after 10 seconds.

The target changes colour depending on the ball's state: teal when the ball has settled and amber otherwise.

### Fling test

This feature throws the ball from the target with a fixed initial velocity. It makes it easier to compare recovery performance under different settings because the starting conditions remain the same.

### Move-target mode

Normally, clicking when the ball is resting on the target would pick up the ball. Move-target mode changes this behaviour so that clicking selects the target instead.

### Live mass graph

A scrolling graph displays the actual mass alongside the estimated mass, or the assumed mass when estimation is switched off. It covers the previous 20 seconds of simulation time.

### Visual design

The simulation also includes several visual details:

- A dark theme.
- A tiled floor that becomes transparent around the fan when it moves below floor level.
- Simulated shadows.
- A comet-like motion trail behind the ball.
- A spinning three-bladed propeller and fan body.
- Animated airflow streaks that only appear when the air actually reaches the ball.

# 13. Volleyball Mode

The volleyball mode places two fans on opposite sides of a net. They attempt to rally the ball back and forth, with the first player to reach 11 points winning.

It runs in its own files and window, launched from the main application. It reuses the existing physics, jet model and mass estimator without modifying them.

### World

The court measures 6 × 3.5 × 3 m, with a net 1.2 m high at the centre.

Both fans can apply force to the ball simultaneously. The net behaves like a thin wall: the ball bounces back if it hits the net below its height, but passes over it if it is high enough.

A point ends when the ball first touches the floor. The player on the side where it lands loses the point.

### Wider jets

The volleyball fans use 30 cm nozzles.

This change was important because the original simulation used 5 cm nozzles. At a distance of half a metre, the resulting jet was only about 7 cm wide, making it extremely difficult to catch a moving ball. This was the main reason the first catching attempts failed.

### One-touch system

Each fan operates only on its own side of the court and cannot move closer than 0.35 m to the net.

Its behaviour is divided into three stages:

1. **WAIT:** The fan does nothing while the ball is on the opponent's side.
2. **READ:** When the ball approaches, the fan simulates its flight, including drag, to predict where it will cross the 1.3 m height on its way down. It then moves towards that position.
3. **HIT:** When the ball drops into the predicted hitting zone, the fan performs a single burst of airflow to send it back across the net.

### Calculating the launch

The required launch velocity is calculated using a shooting method.

First, an upward velocity is selected so that the ball reaches a peak approximately 0.6 m above the net. The ball's flight is then simulated with drag, and the sideways velocity is adjusted until it lands near the desired target.

If the predicted shot clears the net by less than 20 cm, the shot is raised slightly.

During the actual hit, the launch calculation is repeated every 0.05 seconds because the ball continues moving while the fan pushes it.

The burst ends when the ball reaches 95% of the calculated launch speed or after 0.4 seconds, whichever comes first.

### Rules

A fan cannot touch the ball again until it has crossed the net. This prevents a fan from repeatedly catching its own failed shot. If a hit does not send the ball across the net, the player loses the point.

Serves are always clean, and the winner of each point serves next.

### Introducing errors

The players are not perfectly accurate.

Whenever the ball approaches a fan, it has to predict where the ball will land. Sometimes it misjudges the landing position and moves to the wrong place.

Most errors are relatively small, but occasional larger mistakes of 15–60 cm result in weak, sideways or completely missed hits.

### Player personalities

Each match randomly selects two personalities from a set of eight.

Each personality has five stats, rated out of 100:

- Speed.
- Reading.
- Calm.
- Power.
- Aim.

These stats influence the fan's agility, the size and frequency of its prediction errors, how flat its shots are and how accurately it aims.

Each personality also has a special ability that changes its stats depending on the situation in the match. These abilities and stats are displayed in the player panel.

### Shared mass estimation

Both fans share a single mass estimator.

Since either fan can apply force to the ball, the estimator receives the combined modelled force from both jets. It also skips any timestep involving a bounce.

The ball's mass can be changed during a match, just as it can in the main simulation.

### Measured results

Across six headless matches, rallies lasted a median of five net crossings per point. Matches to 11 took approximately three minutes.

With error-free players, a rally lasted 44 crossings over 55 seconds without the ball being dropped.

# 14. Measured Results

### Hovering

A fixed fan blowing air at 9 m/s can hold the ball stationary approximately 35 cm above it.

Inside the jet's potential core, which extends about 29 cm from the nozzle, the air speed does not decrease with height. This means there is no restoring force to correct small vertical movements.

As a result, stable hovering is only possible above the core, where the air speed begins to decrease with distance.

At an airflow speed of 7.4 m/s, the upward force is slightly less than the ball's weight: 0.485 N compared to 0.491 N. The ball therefore slowly sinks.

### One-sided control

A one-dimensional tube experiment showed that a proportional-only controller oscillated with a period of approximately 1.6 seconds, compared to the predicted 1.4 seconds.

This difference occurs because the fan can only push the ball and cannot pull it back.

### Collision avoidance

Of the 15 test throws starting beyond the calculated physical dodge limit, 11 kept the fan outside the contact distance throughout the entire test.

The remaining four avoided the initial throw but came within contact distance during the fan's return journey.

### Mass estimation

With estimation disabled, a ball with twice the assumed mass settles approximately half a metre below the target.

With estimation enabled, the controller learns the correct mass and brings the ball back to the target within a couple of seconds.

# 15. Decisions and Features Removed

A few features from the original plan were changed or removed during development to keep the project manageable.

- **Removed user-editable fan limits, a "can't hold" indicator, a separate safety filter and reachable-region shading.** These were cut to leave more time for mass estimation and testing.

- **Added angular limits to the fan.** Originally, the fan could change its direction instantly. Angular limits were introduced to make its turning behaviour more realistic.

- **Removed the agility slider.** It scaled the fan's movement limits, but even at 15% agility the difference was barely noticeable. The controller's own settling time was the main limitation.

- **Kept mass and gravity as separate sliders.** I considered replacing them with a single weight slider, but keeping them separate makes an important distinction visible: gravity is something the controller is told, while mass is something it has to estimate.

- **Removed football and basketball modes.** Volleyball was developed instead.

- **Removed the mass-change marker from the graph.**

- **Reverted the idea of switching off the jet during avoidance detours.** This was originally done to hide the airflow animation, but it caused the fan to drop the ball during normal recoveries. Instead, the display code was changed so that airflow is only drawn when it actually reaches the ball.

# 16. Bugs Encountered and Lessons Learned

Several problems came up during development. Most of them led to changes in either the physics model or the controller.

### Integral windup

The integral term caused overshoot and a slow drift during tuning. Since gravity was already handled through feedforward, removing the integral term gave better results.

### No restoring force inside the jet core

The first hovering experiment failed because the ball was positioned inside the jet's potential core. Since the air speed remained constant with height in this region, there was no restoring force to stabilise the ball.

Moving the ball above the core allowed stable hovering.

### Floor contact affecting the estimator

When the ball rested on the floor, its lack of upward acceleration made the estimator behave as though the fan could not lift it.

This caused the estimated mass to drift. The solution was to ignore measurements from any timestep involving wall contact.

### Choosing the forgetting factor

The original forgetting factor was 0.995. However, after 500 samples, approximately 8% of the old data still contributed to the estimate, and a test involving a mass change failed.

Changing the factor to 0.99 made the estimator respond faster. Since the simulated measurements are already very clean, additional smoothing was unnecessary.

### Release-speed cap breaking a test

A new release-speed limit of 10 m/s caused an existing test to fail because it released the ball at 11 m/s.

The problem was with the test rather than the code. The test was updated to respect the new limit, but the failure was useful because it showed that the change in behaviour had been detected.

### Derivative kick

Calculating damping from the change in error caused a sudden spike whenever the user moved the target.

Changing the damping calculation to use the ball's measured velocity removed this issue.

### Slow collision avoidance

The collision-avoidance tests revealed that the fan was sometimes getting hit by throws it should have been able to avoid.

The problem was that the fan slowed down as it approached its dodge target. Since the original dodge waypoint was only 0.5 m away, the fan escaped at just 2 m/s instead of reaching its possible speed of 8 m/s.

Moving the dodge waypoint to 3 m fixed most of these cases without affecting normal recovery behaviour.

### Volleyball catching failures

The first version of the volleyball mode failed to catch the ball consistently.

Headless testing helped identify four separate problems:

- The jet was too narrow to catch the moving ball.
- The fan lagged behind the ball by approximately a quarter of a second.
- The catching movement also caused the fan to brake sideways, moving it away from the ball.
- The serving fan continued pushing against its own serve.

These issues were fixed by widening the jets and changing the catching and serving logic.

### Endless volleyball rallies

Some volleyball rallies never ended because a fan could catch its own failed shot.

Later, the opposing fan could also rescue a ball that was heading towards the net from the other side of the court.

The one-touch rule and the restriction that fans only read balls predicted to land on their own side fixed these problems.

# 17. Limitations and Future Work

Although the simulation works well, there are several limitations worth considering.

### Perfect physics model and sensing

The controller's jet model matches the simulation's physics model exactly. It also receives perfectly accurate measurements of the ball's position and velocity.

This is why the mass estimator converges so accurately.

A real system would have sensor noise and differences between the predicted and actual airflow. These errors would introduce bias and make the mass estimate less reliable.

### Collision avoidance is not guaranteed

The current avoidance system is predictive, but it cannot guarantee that the fan will never collide with the ball.

Throws that start too close and move too quickly cannot be avoided within the fan's acceleration limits.

Even after a successful dodge, the fan's return path can still bring it too close to the ball because the current system only plans a single waypoint.

### Unrealistic fan capabilities

The fan's maximum speed and acceleration are much higher than those of a realistic physical device. These values were chosen to make the control behaviour visible and responsive in the simulation.

### Uncertain centring force

The centring force is the least reliable part of the physics model. Since it is an approximation, results that depend heavily on it may not match real-world behaviour.

### Future work

There are several directions in which the project could be developed further:

- **Physical implementation:** Build a real version using a ping-pong ball, a tube, a PC fan, a distance sensor and an Arduino.
- **Noisy sensing:** Introduce sensor noise and use a Kalman filter to estimate the ball's position and velocity.
- **Improved collision avoidance:** Explore model predictive control or control barrier functions to provide stronger safety guarantees.
- **Better path planning:** Replace the current single-waypoint avoidance system with proper path planning, especially for the fan's return journey after dodging a fast throw.

Overall, the project provides a working environment for experimenting with feedback control, online mass estimation and predictive movement. More importantly, it makes the limitations of these techniques visible and provides a foundation for eventually testing them on a physical system.