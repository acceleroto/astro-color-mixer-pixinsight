"""Lasso geometry, cleanup, rasterization, and feathering."""

from __future__ import annotations

import math
from collections.abc import Iterable

import numpy as np
from numpy.typing import NDArray

from ..models import LassoGeometry, LassoPoint
from .filters import clamp01, smooth_step
from .resampling import upsample_bilinear

Float32Map = NDArray[np.float32]

EPSILON = 1.0e-6
MIN_POINT_SPACING = 24.0
MAX_POINTS = 80
MIN_AREA = 144.0
MIN_SPAN = 10.0


def point_in_polygon(x: float, y: float, points: tuple[LassoPoint, ...]) -> bool:
    inside = False
    for index, current in enumerate(points):
        previous = points[index - 1]
        dy = previous.y - current.y
        intersects = (
            abs(dy) > EPSILON
            and ((current.y > y) != (previous.y > y))
            and x < (previous.x - current.x) * (y - current.y) / dy + current.x
        )
        if intersects:
            inside = not inside
    return inside


def distance_to_segment_squared(
    point: LassoPoint, start: LassoPoint, end: LassoPoint
) -> float:
    vx = end.x - start.x
    vy = end.y - start.y
    wx = point.x - start.x
    wy = point.y - start.y
    length_squared = vx * vx + vy * vy
    t = (
        min(1.0, max(0.0, (wx * vx + wy * vy) / length_squared))
        if length_squared > EPSILON
        else 0.0
    )
    dx = point.x - (start.x + t * vx)
    dy = point.y - (start.y + t * vy)
    return dx * dx + dy * dy


def lasso_bounds(
    points: tuple[LassoPoint, ...], width: int, height: int, margin: float = 0
) -> tuple[int, int, int, int]:
    if len(points) < 3:
        return 0, 0, width, height
    margin = max(0.0, float(margin))
    return (
        max(0, math.floor(min(point.x for point in points) - margin)),
        max(0, math.floor(min(point.y for point in points) - margin)),
        min(width, math.ceil(max(point.x for point in points) + margin)),
        min(height, math.ceil(max(point.y for point in points) + margin)),
    )


def build_lasso_weight_map(
    width: int,
    height: int,
    geometry: LassoGeometry,
    *,
    source_x0: float = 0,
    source_y0: float = 0,
    source_step_x: float = 1,
    source_step_y: float = 1,
) -> Float32Map:
    """Rasterize a lasso using source pixel-center and feather semantics."""

    if width < 1 or height < 1:
        raise ValueError("lasso map dimensions must be positive")
    mask = np.zeros((height, width), dtype=np.float32)
    points = geometry.points
    if len(points) < 3:
        return mask
    local = tuple(
        LassoPoint(
            (point.x - source_x0) / max(EPSILON, source_step_x),
            (point.y - source_y0) / max(EPSILON, source_step_y),
        )
        for point in points
    )
    minimum_x = min(point.x for point in local)
    minimum_y = min(point.y for point in local)
    maximum_x = max(point.x for point in local)
    maximum_y = max(point.y for point in local)
    average_step = max(EPSILON, (abs(source_step_x) + abs(source_step_y)) * 0.5)
    feather_radius = max(0, round(geometry.feather / average_step))
    x0 = max(0, math.floor(minimum_x - feather_radius - 2))
    y0 = max(0, math.floor(minimum_y - feather_radius - 2))
    x1 = min(width - 1, math.ceil(maximum_x + feather_radius + 2))
    y1 = min(height - 1, math.ceil(maximum_y + feather_radius + 2))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            sample = LassoPoint(x + 0.5, y + 0.5)
            inside = point_in_polygon(sample.x, sample.y, local)
            if feather_radius <= 0:
                value = 1.0 if inside else 0.0
            else:
                minimum_distance_squared = min(
                    distance_to_segment_squared(sample, local[index - 1], local[index])
                    for index in range(len(local))
                )
                distance = math.sqrt(minimum_distance_squared)
                falloff = float(smooth_step(0, feather_radius, distance))
                if distance >= feather_radius:
                    value = 1.0 if inside else 0.0
                elif inside:
                    value = 0.5 + 0.5 * falloff
                else:
                    value = 0.5 - 0.5 * falloff
            mask[y, x] = value
    if geometry.inverted:
        mask = 1.0 - mask
    return np.asarray(clamp01(mask), dtype=np.float32)


def build_full_resolution_lasso_weight_map(
    width: int, height: int, geometry: LassoGeometry
) -> Float32Map:
    """Build the exact full-resolution map; large smooth lassos may downsample."""

    factor = 2
    use_fast = (
        factor > 1
        and geometry.feather >= factor * 8
        and width * height > 750_000
        and max(width, height) > 900
    )
    if not use_fast:
        return build_lasso_weight_map(width, height, geometry)
    small = build_lasso_weight_map(
        math.ceil(width / factor),
        math.ceil(height / factor),
        geometry,
        source_step_x=factor,
        source_step_y=factor,
    )
    return upsample_bilinear(small, width, height)


def decimate_points(
    points: Iterable[LassoPoint],
    min_spacing: float = MIN_POINT_SPACING,
    max_points: int = MAX_POINTS,
) -> tuple[LassoPoint, ...]:
    source = tuple(points)
    if len(source) < 3:
        return source
    output = [source[0]]
    spacing_squared = max(1.0, min_spacing) ** 2
    for point in source[1:]:
        previous = output[-1]
        if (point.x - previous.x) ** 2 + (point.y - previous.y) ** 2 >= spacing_squared:
            output.append(point)
    if len(output) < 3:
        output = list(source[:3])
    while len(output) > max_points:
        output = output[::2]
    return tuple(output)


def polygon_area(points: Iterable[LassoPoint]) -> float:
    source = tuple(points)
    if len(source) < 3:
        return 0.0
    return (
        abs(
            sum(
                source[index - 1].x * point.y - point.x * source[index - 1].y
                for index, point in enumerate(source)
            )
        )
        * 0.5
    )


def perimeter(points: Iterable[LassoPoint]) -> float:
    source = tuple(points)
    if len(source) < 2:
        return 0.0
    return sum(
        math.hypot(
            source[(index + 1) % len(source)].x - point.x,
            source[(index + 1) % len(source)].y - point.y,
        )
        for index, point in enumerate(source)
    )


def convex_hull(points: Iterable[LassoPoint]) -> tuple[LassoPoint, ...]:
    source = sorted(set(points), key=lambda point: (point.x, point.y))
    if len(source) < 3:
        return tuple(source)

    def cross(origin: LassoPoint, a: LassoPoint, b: LassoPoint) -> float:
        return (a.x - origin.x) * (b.y - origin.y) - (a.y - origin.y) * (b.x - origin.x)

    lower: list[LassoPoint] = []
    for point in source:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper: list[LassoPoint] = []
    for point in reversed(source):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    hull = lower[:-1] + upper[:-1]
    return tuple(hull) if len(hull) >= 3 else tuple(source)


def densify_edges(
    points: Iterable[LassoPoint], max_segment_length: float = 32
) -> tuple[LassoPoint, ...]:
    source = tuple(points)
    if len(source) < 3:
        return source
    maximum = max(8.0, float(max_segment_length))
    output: list[LassoPoint] = []
    for index, start in enumerate(source):
        end = source[(index + 1) % len(source)]
        output.append(start)
        steps = min(
            24, math.floor(math.hypot(end.x - start.x, end.y - start.y) / maximum)
        )
        for step in range(1, steps + 1):
            fraction = step / (steps + 1)
            output.append(
                LassoPoint(
                    start.x + (end.x - start.x) * fraction,
                    start.y + (end.y - start.y) * fraction,
                )
            )
    return tuple(output)


def smooth_points(points: Iterable[LassoPoint]) -> tuple[LassoPoint, ...]:
    source = tuple(points)
    if len(source) < 4:
        return source
    return tuple(
        LassoPoint(
            (source[index - 1].x + 2 * point.x + source[(index + 1) % len(source)].x)
            * 0.25,
            (source[index - 1].y + 2 * point.y + source[(index + 1) % len(source)].y)
            * 0.25,
        )
        for index, point in enumerate(source)
    )


def finalize_points(points: Iterable[LassoPoint]) -> tuple[LassoPoint, ...]:
    source = tuple(points)
    adaptive_spacing = max(3.0, min(MIN_POINT_SPACING, perimeter(source) / 16.0))
    clean = decimate_points(source, adaptive_spacing)
    clean = convex_hull(clean)
    clean = densify_edges(clean, max(18.0, adaptive_spacing * 3.0))
    clean = smooth_points(smooth_points(clean))
    return decimate_points(clean, max(3.0, min(10.0, adaptive_spacing * 0.75)))


__all__ = [
    "build_full_resolution_lasso_weight_map",
    "build_lasso_weight_map",
    "convex_hull",
    "decimate_points",
    "densify_edges",
    "distance_to_segment_squared",
    "finalize_points",
    "lasso_bounds",
    "perimeter",
    "point_in_polygon",
    "polygon_area",
    "smooth_points",
]
