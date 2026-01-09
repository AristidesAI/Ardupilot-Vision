"""Geographic utility functions for ArduPilot Vision.

Provides calculations for distance, polygon operations, and waypoint generation.
"""

import math
from dataclasses import dataclass
from typing import Optional


# Earth's radius in meters
EARTH_RADIUS_M = 6371000


@dataclass
class GeoPoint:
    """Represents a geographic point with latitude and longitude."""

    lat: float  # Latitude in degrees
    lon: float  # Longitude in degrees
    alt: Optional[float] = None  # Altitude in meters (optional)

    def to_tuple(self) -> tuple[float, float]:
        """Return as (lat, lon) tuple."""
        return (self.lat, self.lon)

    def to_tuple_with_alt(self) -> tuple[float, float, float]:
        """Return as (lat, lon, alt) tuple."""
        return (self.lat, self.lon, self.alt or 0.0)


def haversine_distance(point1: GeoPoint, point2: GeoPoint) -> float:
    """Calculate the great-circle distance between two points.

    Uses the Haversine formula to calculate the shortest distance
    between two points on the Earth's surface.

    Args:
        point1: First geographic point
        point2: Second geographic point

    Returns:
        Distance in meters
    """
    lat1 = math.radians(point1.lat)
    lat2 = math.radians(point2.lat)
    delta_lat = math.radians(point2.lat - point1.lat)
    delta_lon = math.radians(point2.lon - point1.lon)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_M * c


def bearing(point1: GeoPoint, point2: GeoPoint) -> float:
    """Calculate the initial bearing from point1 to point2.

    Args:
        point1: Starting point
        point2: Destination point

    Returns:
        Bearing in degrees (0-360)
    """
    lat1 = math.radians(point1.lat)
    lat2 = math.radians(point2.lat)
    delta_lon = math.radians(point2.lon - point1.lon)

    x = math.sin(delta_lon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(
        delta_lon
    )

    initial_bearing = math.atan2(x, y)
    return (math.degrees(initial_bearing) + 360) % 360


def destination_point(start: GeoPoint, bearing_deg: float, distance_m: float) -> GeoPoint:
    """Calculate destination point given start, bearing, and distance.

    Args:
        start: Starting point
        bearing_deg: Bearing in degrees
        distance_m: Distance in meters

    Returns:
        Destination point
    """
    lat1 = math.radians(start.lat)
    lon1 = math.radians(start.lon)
    bearing_rad = math.radians(bearing_deg)
    angular_distance = distance_m / EARTH_RADIUS_M

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_distance)
        + math.cos(lat1) * math.sin(angular_distance) * math.cos(bearing_rad)
    )

    lon2 = lon1 + math.atan2(
        math.sin(bearing_rad) * math.sin(angular_distance) * math.cos(lat1),
        math.cos(angular_distance) - math.sin(lat1) * math.sin(lat2),
    )

    return GeoPoint(
        lat=math.degrees(lat2),
        lon=math.degrees(lon2),
        alt=start.alt,
    )


def point_in_polygon(point: GeoPoint, polygon: list[GeoPoint]) -> bool:
    """Check if a point is inside a polygon using ray casting algorithm.

    Args:
        point: Point to check
        polygon: List of points defining the polygon vertices

    Returns:
        True if point is inside the polygon
    """
    if len(polygon) < 3:
        return False

    n = len(polygon)
    inside = False

    j = n - 1
    for i in range(n):
        if (polygon[i].lat > point.lat) != (polygon[j].lat > point.lat):
            slope = (point.lat - polygon[i].lat) / (polygon[j].lat - polygon[i].lat)
            x_intersect = polygon[i].lon + slope * (polygon[j].lon - polygon[i].lon)
            if point.lon < x_intersect:
                inside = not inside
        j = i

    return inside


def polygon_centroid(polygon: list[GeoPoint]) -> GeoPoint:
    """Calculate the centroid of a polygon.

    Args:
        polygon: List of points defining the polygon vertices

    Returns:
        Centroid point
    """
    if not polygon:
        raise ValueError("Polygon cannot be empty")

    lat_sum = sum(p.lat for p in polygon)
    lon_sum = sum(p.lon for p in polygon)
    n = len(polygon)

    return GeoPoint(lat=lat_sum / n, lon=lon_sum / n)


def polygon_bounds(polygon: list[GeoPoint]) -> tuple[GeoPoint, GeoPoint]:
    """Get the bounding box of a polygon.

    Args:
        polygon: List of points defining the polygon vertices

    Returns:
        Tuple of (min_point, max_point) representing SW and NE corners
    """
    if not polygon:
        raise ValueError("Polygon cannot be empty")

    min_lat = min(p.lat for p in polygon)
    max_lat = max(p.lat for p in polygon)
    min_lon = min(p.lon for p in polygon)
    max_lon = max(p.lon for p in polygon)

    return (
        GeoPoint(lat=min_lat, lon=min_lon),
        GeoPoint(lat=max_lat, lon=max_lon),
    )


def generate_grid_waypoints(
    polygon: list[GeoPoint],
    spacing_m: float,
    altitude_m: float,
    overlap_percent: float = 20.0,
) -> list[GeoPoint]:
    """Generate a grid of waypoints covering a polygon area.

    Creates a lawnmower pattern of waypoints for systematic area coverage.

    Args:
        polygon: List of points defining the survey area
        spacing_m: Spacing between grid lines in meters
        altitude_m: Altitude for waypoints
        overlap_percent: Overlap between adjacent images (affects spacing)

    Returns:
        List of waypoints in optimal traversal order
    """
    if len(polygon) < 3:
        raise ValueError("Polygon must have at least 3 vertices")

    # Adjust spacing for overlap
    effective_spacing = spacing_m * (1 - overlap_percent / 100)

    # Get bounding box
    sw, ne = polygon_bounds(polygon)

    # Calculate grid dimensions
    width_m = haversine_distance(
        GeoPoint(sw.lat, sw.lon), GeoPoint(sw.lat, ne.lon)
    )
    height_m = haversine_distance(
        GeoPoint(sw.lat, sw.lon), GeoPoint(ne.lat, sw.lon)
    )

    # Generate grid points
    waypoints = []
    num_rows = int(height_m / effective_spacing) + 1
    num_cols = int(width_m / effective_spacing) + 1

    for row in range(num_rows):
        # Calculate latitude for this row
        lat_offset = (row / max(num_rows - 1, 1)) * (ne.lat - sw.lat)
        current_lat = sw.lat + lat_offset

        # Alternate direction for efficiency (lawnmower pattern)
        col_range = range(num_cols) if row % 2 == 0 else range(num_cols - 1, -1, -1)

        for col in col_range:
            # Calculate longitude for this column
            lon_offset = (col / max(num_cols - 1, 1)) * (ne.lon - sw.lon)
            current_lon = sw.lon + lon_offset

            point = GeoPoint(lat=current_lat, lon=current_lon, alt=altitude_m)

            # Only include points inside the polygon
            if point_in_polygon(point, polygon):
                waypoints.append(point)

    return waypoints


def meters_to_degrees_lat(meters: float) -> float:
    """Convert meters to approximate degrees latitude.

    Args:
        meters: Distance in meters

    Returns:
        Approximate degrees latitude
    """
    return meters / 111320


def meters_to_degrees_lon(meters: float, latitude: float) -> float:
    """Convert meters to approximate degrees longitude at a given latitude.

    Args:
        meters: Distance in meters
        latitude: Reference latitude in degrees

    Returns:
        Approximate degrees longitude
    """
    return meters / (111320 * math.cos(math.radians(latitude)))
