"""Build the approved offline viewer from an STL or an assembly JSON manifest.

Python standard library only. See ../references/viewer.md for the manifest.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct


def vector(value, name, size=3):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(f'{name} must contain {size} numbers')
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in value):
        raise ValueError(f'{name} must contain finite numbers')
    return list(value)


def stl_mesh(path):
    data = path.read_bytes()
    triangles = []
    if len(data) >= 84 and 84 + struct.unpack_from('<I', data, 80)[0]*50 == len(data):
        count = struct.unpack_from('<I', data, 80)[0]
        for i in range(count):
            row = struct.unpack_from('<12fH', data, 84+i*50)
            triangles.append([row[3:6], row[6:9], row[9:12]])
    else:
        try:
            text = data.decode('ascii')
        except UnicodeDecodeError as exc:
            raise ValueError(f'{path.name}: invalid binary or ASCII STL') from exc
        lines = text.strip().splitlines()
        if not lines or not lines[0].lstrip().lower().startswith('solid') or not lines[-1].lstrip().lower().startswith('endsolid'):
            raise ValueError(f'{path.name}: invalid STL structure')
        vertices = []
        for line in lines:
            words = line.split()
            if words and words[0].lower() == 'vertex':
                if len(words) != 4:
                    raise ValueError(f'{path.name}: malformed vertex')
                vertices.append(tuple(float(x) for x in words[1:]))
        if len(vertices) % 3:
            raise ValueError(f'{path.name}: incomplete triangle')
        triangles = [vertices[i:i+3] for i in range(0, len(vertices), 3)]
    if not triangles:
        raise ValueError(f'{path.name}: no triangles')
    vertices, faces, lookup = [], [], {}
    for triangle in triangles:
        face = []
        for v in triangle:
            point = tuple(vector(v, f'{path.name} vertex'))
            if point not in lookup:
                lookup[point] = len(vertices)
                vertices.append(list(point))
            face.append(lookup[point])
        faces.append(face)
    return vertices, faces


def geometry(part, folder):
    if 'stl' in part:
        if 'vertices' in part or 'faces' in part:
            raise ValueError('Specify stl OR vertices/faces, not both')
        if not isinstance(part['stl'], str):
            raise ValueError('stl must be a file path')
        vertices, faces = stl_mesh((folder/part['stl']).resolve())
    else:
        vertices, faces = part.get('vertices'), part.get('faces')
    if not isinstance(vertices, list) or not vertices or not isinstance(faces, list) or not faces:
        raise ValueError('Each part needs a nonempty mesh or an STL path')
    vertices = [vector(v, 'vertex') for v in vertices]
    for f in faces:
        if not isinstance(f, (list, tuple)) or len(f) != 3 or any(type(i) is not int or i < 0 or i >= len(vertices) for i in f):
            raise ValueError('Faces must contain three valid vertex indices')
    angles = [math.radians(x) for x in vector(part.get('rotation', [0,0,0]), 'rotation')]
    move = vector(part.get('translation', [0,0,0]), 'translation')
    cx, cy, cz = map(math.cos, angles)
    sx, sy, sz = map(math.sin, angles)
    transformed = []
    for x, y, z in vertices:
        y, z = y*cx-z*sx, y*sx+z*cx
        x, z = x*cy+z*sy, -x*sy+z*cy
        x, y = x*cz-y*sz, x*sz+y*cz
        transformed.append([x+move[0], y+move[1], z+move[2]])
    return transformed, faces


def prepare(input_path, title=None):
    if input_path.suffix.lower() == '.stl':
        manifest = {'title': input_path.stem.replace('_', ' '), 'parts':[{'stl': input_path.name}]}
    else:
        manifest = json.loads(input_path.read_text(encoding='utf-8-sig'))
    if not isinstance(manifest, dict) or not isinstance(manifest.get('parts'), list) or not manifest['parts']:
        raise ValueError('Manifest must be an object with a nonempty parts list')
    model_title = title if title is not None else manifest.get('title', 'Model')
    if not isinstance(model_title, str):
        raise ValueError('title must be text')
    parts = []
    for i, part in enumerate(manifest['parts']):
        if not isinstance(part, dict):
            raise ValueError('Each part must be an object')
        vertices, faces = geometry(part, input_path.parent)
        shade = part.get('shade', [.69,.74,.78,.71][i % 4])
        if isinstance(shade, bool) or not isinstance(shade, (int,float)) or not math.isfinite(shade) or not 0 <= shade <= 1:
            raise ValueError('shade must be between 0 and 1')
        name = part.get('name', f'Part {i+1}')
        if not isinstance(name, str):
            raise ValueError('Part name must be text')
        parts.append({'name':name, 'vertices':vertices, 'faces':faces,
                      'color':[shade]*3, 'explode':vector(part.get('explode', [0,0,0]), 'explode')})
    lo = [min(v[i] for p in parts for v in p['vertices']) for i in range(3)]
    hi = [max(v[i] for p in parts for v in p['vertices']) for i in range(3)]
    lengths = [b-a for a,b in zip(lo,hi)]
    radius = math.hypot(*lengths)/2
    if radius <= 1e-9:
        raise ValueError('Model has no usable extent')
    for part in parts:
        part['explode'] = [x/radius for x in part['explode']]
    details = manifest.get('details', {'Size':' × '.join(f'{x:g}' for x in lengths)+' mm', 'Parts':str(len(parts))})
    if not isinstance(details, dict) or any(not isinstance(k,str) or not isinstance(v,(str,int,float)) or isinstance(v,bool) for k,v in details.items()):
        raise ValueError('details must map text labels to text or numbers')
    return {'title':model_title, 'details':details, 'parts':parts}


def build(input_path, output_path, title=None):
    input_path, output_path = Path(input_path).resolve(), Path(output_path).resolve()
    if input_path == output_path:
        raise ValueError('Output must differ from input')
    model = prepare(input_path, title)
    asset = Path(__file__).resolve().parents[1]/'assets'/'viewer.html'
    template = asset.read_text(encoding='utf-8-sig')
    if template.count('__MODEL_DATA__') != 1:
        raise ValueError('Viewer asset has an invalid model-data slot')
    payload = json.dumps(model, ensure_ascii=True, allow_nan=False, separators=(',',':'))
    payload = payload.replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    html = template.replace('__MODEL_DATA__', payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding='utf-8')
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path, help='STL file or assembly JSON manifest')
    parser.add_argument('--output', required=True, type=Path, help='Self-contained output HTML')
    parser.add_argument('--title', help='Optional title override')
    args = parser.parse_args()
    try:
        model = build(args.model, args.output, args.title)
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        parser.exit(2, f'Viewer build failed: {exc}\n')
    print(f'Built {args.output} ({len(model["parts"])} parts)')


if __name__ == '__main__':
    main()
