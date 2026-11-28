import numpy as np
from vpython import vector, curve, color, cylinder, box


def to_vec(arr):
    return vector(arr[0], arr[1], arr[2])


def draw_box_wireframe(box_min, box_max, colour=color.gray(0.5)):
    xs, ys, zs = (box_min[0], box_max[0]), (box_min[1], box_max[1]), (box_min[2], box_max[2])
    corners = [np.array([x, y, z]) for x in xs for y in ys for z in zs]
    for i, a in enumerate(corners):
        for b in corners[i + 1:]:
            if np.count_nonzero(a != b) == 1:
                curve(pos=[to_vec(a), to_vec(b)], radius=0.006, color=colour)


def draw_floor_grid(box_min, box_max, spacing=0.5, colour=color.gray(0.25)):
    y = box_min[1] + 0.001
    for x in np.arange(box_min[0], box_max[0] + 1e-9, spacing):
        curve(pos=[vector(x, y, box_min[2]), vector(x, y, box_max[2])], radius=0.003, color=colour)
    for z in np.arange(box_min[2], box_max[2] + 1e-9, spacing):
        curve(pos=[vector(box_min[0], y, z), vector(box_max[0], y, z)], radius=0.003, color=colour)

def make_shadow(base_radius):
    return cylinder(pos=vector(0, 0, 0), axis=vector(0, 0.001, 0), radius=base_radius,
                    color=color.black, opacity=0.5, pickable=False)


def update_shadow(shadow, position, box_min, box_max, base_radius):
    height = position[1] - box_min[1]
    over_floor = (box_min[0] <= position[0] <= box_max[0]
                  and box_min[2] <= position[2] <= box_max[2] and height >= 0)
    shadow.visible = over_floor
    if not over_floor:
        return
    shadow.pos = vector(position[0], box_min[1] + 0.002, position[2])
    shadow.radius = base_radius * (1 + 0.25 * height)
    shadow.opacity = max(0.08, 0.5 - 0.12 * height)

def draw_floor(box_min, box_max, colour=color.gray(0.15)):
    centre = vector((box_min[0] + box_max[0]) / 2, box_min[1] - 0.005, (box_min[2] + box_max[2]) / 2)
    size = vector(box_max[0] - box_min[0], 0.01, box_max[2] - box_min[2])
    box(pos=centre, size=size, color=colour, pickable=False)

class FloorTiles:

    def __init__(self, box_min, box_max, tile=0.25, colour=color.gray(0.15),
                 hole_radius=0.45, near_distance=0.4, min_opacity=0.1):
        self.floor_y = box_min[1]
        self.hole_radius = hole_radius
        self.near_distance = near_distance
        self.min_opacity = min_opacity
        self.tiles, centres = [], []
        for x in np.arange(box_min[0] + tile / 2, box_max[0], tile):
            for z in np.arange(box_min[2] + tile / 2, box_max[2], tile):
                self.tiles.append(box(pos=vector(x, self.floor_y - 0.005, z),
                                      size=vector(tile, 0.01, tile),
                                      color=colour, opacity=1.0, pickable=False))
                centres.append((x, z))
        self.centres = np.array(centres)
        self.current = np.ones(len(self.tiles))

    def update(self, fan_pos):
        nearness = np.clip(1 - abs(fan_pos[1] - self.floor_y) / self.near_distance, 0, 1)
        d = np.linalg.norm(self.centres - np.array([fan_pos[0], fan_pos[2]]), axis=1)
        local = nearness * np.clip(1 - d / self.hole_radius, 0, 1)
        target = 1.0 - (1.0 - self.min_opacity) * local
        changed = np.abs(target - self.current) > 0.02
        for i in np.nonzero(changed)[0]:
            self.tiles[i].opacity = float(target[i])
            self.current[i] = target[i]