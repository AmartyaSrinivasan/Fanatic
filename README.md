# Fanatic
 
A 3D simulation where a computer-controlled fan keeps a ball floating at a target point,
and recovers it when you drag, fling or move it. The controller doesn't know the ball's
mass and has to work it out from how the ball moves.

![The fan holding the ball at the target, with X-ray on](docs/main.png)

| Fling recovery | Volleyball mode |
| --- | --- |
| ![The fan chasing a flung ball](docs/fling.png) | ![Two fan personalities rallying over the net](docs/volleyball.png) |

## Setup
Requires Python 3.12.
 
    py -3.12 -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt

## Run
    python main.py

Left-drag the ball to grab and fling it. Right-drag to rotate the camera; scroll to zoom.

## Controls

| Control | What it does |
| --- | --- |
| Ball mass slider | Changes the ball's true mass (0.02–0.15 kg). The controller is not told; watch it work it out on the graph. |
| Gravity slider | Changes gravity (2–15 m/s²). The controller *is* told this one. |
| Estimator: on / off | Switches mass estimation off. The controller then assumes 0.05 kg, so a heavier ball sags below the target and stays there. |
| X-ray: on / off | Shows what the controller is thinking: the predicted ball path, the force it wants, its safety bubble around the ball (red if breached) and where it is sending the fan. |
| Fling test | Throws the ball the same way every time, for fair comparisons. |
| Move target: on / off | While on, clicks pick up the target instead of the ball. You can also drag the target directly when the ball isn't on it. |
| Volleyball | Opens the volleyball mode in a separate window. |

Below the buttons are the true and estimated mass, a **recovery stopwatch**, and a live
graph of real against estimated mass. The stopwatch times how long the ball takes to settle
after a throw (within 5 cm of the target and below 0.2 m/s for half a second), and also shows
the throw speed and the fan's closest approach to the ball.

## Volleyball

Click **Volleyball** in the simulator to open a match in a separate window, or run
`python -m fanatic.volleyball` from the project folder to start a match directly.
Matches are first to 11. Use **New match** to draw two new fan personalities, and
use the mass slider to change the ball's mass while they play.

## Test
    python -m pytest

Expected result: **54 passed, 4 xfailed**. The four expected failures are a documented
limitation (see Known limitations); they are marked so that pytest reports it if they ever
start passing.

See `docs/design.md` for the architecture and design decisions.

## Project structure

| File | Contents |
| --- | --- |
| `main.py` | Entry point |
| `fanatic/physics.py` | Ball and world: gravity, wall bounces, grabbing and releasing |
| `fanatic/jet.py` | The air-jet model: speed decay, spreading, drag and centring force |
| `fanatic/fan.py` | The fan: position, aim and airflow, with speed, acceleration and turning limits |
| `fanatic/pid.py` | PID controller |
| `fanatic/estimator.py` | Online mass estimation (least squares with forgetting) |
| `fanatic/controller.py` | The fan's brain: hover control, airflow inversion, avoidance, orbiting |
| `fanatic/interfaces.py` | What the controller is allowed to see (`Observation`) and command (`FanCommand`) |
| `fanatic/stats.py` | Recovery stopwatch |
| `fanatic/visuals.py` | Scene drawing: fan model, air streaks, comet tail, floor, shadows, X-ray |
| `fanatic/app.py` | The main simulation window |
| `fanatic/volley_*.py`, `personalities.py`, `volleyball.py` | Volleyball mode |
| `tests/` | The test suite |
| `docs/design.md` | Design document |

## Known limitations

- **Perfect model and sensing.** The controller's jet model matches the simulation exactly
  and it sees the ball's position and velocity without noise, so the mass estimate converges
  almost perfectly. Real hardware would add model error and sensor noise.
- **Predictive avoidance, not a guarantee.** The fan dodges any throw that is physically
  dodgeable on its first pass. A throw released too close and too fast can't be dodged by any
  controller with the fan's acceleration limit: it needs to start at least
  0.25 + v × √(2 × 0.25 ÷ 80) metres away (0.72 m at 6 m/s, 1.04 m at 10 m/s). After a hard
  throw, the fan's return path can still clip the ball; these are the expected test failures.
- **A capable fan.** Its limits (40 m/s, 80 m/s²) are well beyond a real device, chosen so the
  control behaviour is visible.
- **The centring force** in the jet model is an approximation, the least certain part of the
  physics.

## Use of AI

AI assistance (Claude) was used during development for guidance, debugging and review, and to
write parts of the code, including much of the visual polish, the volleyball mode and some of
the tests. The core design, physics and control code were built step by step, myself, with AI guidance for learning certain parts of the code.
Chatgpt was also used to give external feedback on the app. 

## Credits

- Built for FM102 Coding Café (Explorer Track), Plaksha University.
- [VPython](https://vpython.org) for the 3D scene, controls and graphs.
- [NumPy](https://numpy.org) for vector maths; [pytest](https://pytest.org) for testing.
- The jet model uses standard results for a turbulent round jet (centreline speed falling as
  1/distance, Gaussian profile) and quadratic drag.