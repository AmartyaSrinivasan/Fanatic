# Fanatic

A 3D simulation where a computer-controlled fan keeps a ball floating at a target point,
and recovers it when you drag, fling or move it. The controller doesn't know the ball's
mass and has to work it out from how the ball moves.

## Setup
Requires Python 3.12.

    py -3.12 -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt

## Run
    python main.py

Left-drag the ball to grab and fling it. Right-drag to rotate the camera; scroll to zoom.

## Volleyball

Click **Volleyball** in the simulator to open a match in a separate window, or run
`python -m fanatic.volleyball` from the project folder to start a match directly.
Matches are first to 11. Use **New match** to draw two new fan personalities, and
use the mass slider to change the ball's mass while they play.

## Test
    python -m pytest

See `docs/design.md` for the architecture and design decisions.
