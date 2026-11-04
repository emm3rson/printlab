"""Small helpers for model.py files. Import them only where they shorten a model."""
from __future__ import annotations
import trimesh


def polygons(geometry, min_area=1e-9):
    """Flatten any shapely geometry into its non-empty polygons."""
    if geometry.geom_type == 'Polygon':
        return [geometry] if geometry.area > min_area else []
    return [p for child in getattr(geometry, 'geoms', []) for p in polygons(child, min_area)]


def extrude(geometry, height, z=0):
    """Extrude every polygon of a shapely geometry upward from Z=z into one mesh."""
    meshes = []
    for polygon in polygons(geometry):
        mesh = trimesh.creation.extrude_polygon(polygon, height, engine='earcut')
        mesh.apply_translation([0, 0, z])
        meshes.append(mesh)
    return trimesh.util.concatenate(meshes)


def part(name, mesh, **fields):
    """Return a manifest part with inline geometry; fields such as color, shade, object, shells pass through."""
    return {'name': name, 'vertices': mesh.vertices.tolist(), 'faces': mesh.faces.tolist(), **fields}
