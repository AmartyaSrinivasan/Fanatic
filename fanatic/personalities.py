"""
Define the volleyball roster's base stats, traits, and colours.
Players use the stats and traits to play, and the interface displays them.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Personality:
    """Store a fan's immutable base stats, trait, and display details."""

    name: str
    colour: tuple
    spd: int
    read: int
    calm: int
    pow: int
    aim: int
    trait: str
    description: str


PERSONALITIES = [
    Personality("The Wall", (0.30, 0.55, 0.95), 100, 92, 93, 40, 35, "Steady",
                "Big misreads put it half as far out of position."),
    Personality("Hothead", (0.90, 0.30, 0.30), 100, 50, 50, 95, 60, "Tilt",
                "Loses 10 CALM per consecutive point lost. Winning a point restores it."),
    Personality("Sleepy", (0.60, 0.40, 0.85), 20, 75, 71, 50, 50, "Slow starter",
                "Starts at 60% of its usual speed and warms up over the first five points."),
    Personality("Sniper", (0.30, 0.80, 0.40), 80, 100, 86, 45, 100, "Pinpoint",
                "Chooses the furthest of five aim spots from the opposing fan."),
    Personality("Showoff", (0.95, 0.75, 0.20), 100, 67, 61, 80, 85, "Crowd pleaser",
                "Gains 2 POW per crossing after five, up to 100. Big misreads are 50% more likely while ahead."),
    Personality("Rookie", (0.20, 0.80, 0.75), 60, 33, 36, 55, 40, "Nerves",
                "Big misreads double when scores differ by at most one and either side is within three of winning."),
    Personality("Veteran", (0.70, 0.70, 0.75), 50, 92, 89, 60, 70, "Clutch",
                "Big misreads are half as likely when either side is at game point."),
    Personality("Wildcard", (0.95, 0.45, 0.70), 100, 17, 14, 100, 90, "Chaos",
                "Rerolls each stat by up to 20 at the start of every point, within 0–100."),
]
