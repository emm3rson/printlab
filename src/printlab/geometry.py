"""Geometry snapshots and validation independent of the modeling engine."""
from __future__ import annotations
import hashlib,json,importlib.util,os,re
from pathlib import Path
import numpy as np
import trimesh
REPO=Path(__file__).resolve().parents[2]
SKILL=REPO/'.agents/skills/3d-print'
_spec=importlib.util.spec_from_file_location('approved_viewer',SKILL/'scripts/build_viewer.py')
viewer=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(viewer)
def read(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
def project(path):
    p=Path(path).resolve()
    if not p.is_dir() or not (p/'spec.json').is_file(): raise ValueError('Expected a project directory containing spec.json')
    return p
def source_files(p):
    # Prune generated folders before walking, rather than scanning every mesh.
    for folder, dirs, files in os.walk(p):
        dirs[:] = sorted(d for d in dirs if d not in {'work','outputs','__pycache__','.git','.venv','.cache','.runtime'})
        for name in sorted(files):
            yield Path(folder)/name

def source_hash(p):
    h=hashlib.sha256()
    for f in sorted(source_files(p)):
        rel=f.relative_to(p)
        h.update(str(rel).encode());h.update(f.read_bytes())
    return h.hexdigest()
def digest(data): return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()
def snapshot(p):
    data=read(p/'work/assembly.json');state=read(p/'work/state.json')
    if state['source']!=source_hash(p) or state['geometry']!=digest(data): raise ValueError('Project changed since build. Rebuild, inspect, and approve the new snapshot.')
    return data,state

def materialize(manifest,folder):
    # Reuse the viewer parser, including transforms, finite coordinates and indices.
    parsed=viewer.prepare(folder/'manifest-input.json')
    parts=[];names=set()
    for original,part in zip(manifest['parts'],parsed['parts']):
        name=part['name']
        if name in names: raise ValueError('Part names must be unique')
        names.add(name)
        # Store local geometry as well for unique STL parts/quantities.
        local=dict(original);local.pop('rotation',None);local.pop('translation',None)
        verts,faces=viewer.geometry(local,folder)
        color=original.get('color','#'+format(round(float(original.get('shade',.7))*255),'02X')*3)
        if not isinstance(color,str) or len(color)!=7 or color[0]!='#': raise ValueError('Colors must use #RRGGBB')
        int(color[1:],16)
        parts.append({'name':name,'vertices':part['vertices'],'faces':part['faces'],'local_vertices':verts,'local_faces':faces,'object':original.get('object',manifest.get('title','Model')),'shade':original.get('shade',.7),'color':color.upper(),'shells':original.get('shells',1),'explode':original.get('explode',[0,0,0])})
    result={k:v for k,v in manifest.items() if k!='parts'};result['parts']=parts
    return result

def mesh(part,local=False):
    pre='local_' if local else ''
    return trimesh.Trimesh(np.array(part[pre+'vertices']),np.array(part[pre+'faces']),process=True)

def printer_profile(reference=None):
    if reference is None:reference=read(REPO/'profiles/settings.json')['default_profile']
    profile=read(REPO/reference) if isinstance(reference,str) else reference
    bed=np.array(profile['bed_mm'],float);margin=float(profile.get('brim_allowance_mm',0))
    if bed.shape!=(3,) or not np.isfinite(bed).all() or np.any(bed<=0):
        raise ValueError('Printer bed_mm must contain three finite positive XYZ dimensions')
    if not np.isfinite(margin) or margin<0:
        raise ValueError('Printer brim_allowance_mm must be finite and nonnegative')
    return profile

def print_plates(data):
    plates = data.get('plates')
    if plates is None:
        return []
    if not isinstance(plates, list) or not plates:
        raise ValueError('plates must be a nonempty list')
    names, objects = set(), set()
    for plate in plates:
        name = plate['name']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or name in names:
            raise ValueError('Print plate names must be unique lowercase slugs')
        names.add(name)
        viewer.vector(plate['origin'], 'plate origin', size=2)
        members = plate['objects']
        if not isinstance(members, list) or not members:
            raise ValueError(f'{name}: plate must contain at least one object')
        for member in members:
            if member in objects:
                raise ValueError(f'{member}: object assigned to multiple print plates')
            objects.add(member)
    if objects != {part['object'] for part in data['parts']}:
        raise ValueError('Assign every printable object to exactly one print plate')
    return plates

def validate(data):
    errors=[];rows=[];meshes=[];groups={}
    profile=printer_profile(data.get('profile'))
    bed=np.array(profile['bed_mm'],float);margin=float(profile.get('brim_allowance_mm',0))
    for part in data['parts']:
        m=mesh(part);meshes.append(m)
        groups.setdefault(part['object'],[]).append(m)
        shells=len(m.split(only_watertight=False))
        ok=bool(m.is_watertight and m.is_winding_consistent and m.is_volume and np.isfinite(m.vertices).all() and np.all(m.area_faces>1e-12))
        if not ok: errors.append(part['name']+': invalid, open, degenerate, or inverted mesh')
        if shells!=part.get('shells',1): errors.append(f"{part['name']}: expected {part.get('shells',1)} shells, got {shells}")
        rows.append({'name':part['name'],'size_mm':m.extents.round(5).tolist(),'shells':shells,'watertight':bool(m.is_watertight),'volume_mm3':round(float(m.volume),5)})
    sizes=np.vstack([m.bounds for m in meshes]);size=sizes.max(axis=0)-sizes.min(axis=0)
    for name,items in groups.items():
        bounds=np.vstack([m.bounds for m in items]);extents=bounds.max(axis=0)-bounds.min(axis=0)
        extents[:2]+=2*margin
        if np.any(extents>bed+1e-5): errors.append(name+': exceeds printer dimensions with brim allowance')
        if bounds[:,2].min() < -1e-5: errors.append(name+': geometry extends below Z=0')
    for plate in print_plates(data):
        origin = np.array(plate['origin'])
        bounds = np.vstack([m.bounds[:, :2] for name in plate['objects'] for m in groups[name]])
        if np.any(bounds.min(0) - origin < margin - 1e-5) or np.any(bounds.max(0) - origin > bed[:2] - margin + 1e-5):
            errors.append(plate['name'] + ': plate layout exceeds bed with brim allowance')
    checks=data.get('checks',{})
    if 'expected_size_mm' in checks and not np.allclose(size,checks['expected_size_mm'],rtol=0,atol=.01): errors.append('Overall dimensions differ from expected_size_mm')
    overlaps=[]
    if checks.get('intersections') and not errors:
        for i,a in enumerate(meshes):
            for j in range(i):
                b=meshes[j]
                if np.any(np.minimum(a.bounds[1],b.bounds[1])-np.maximum(a.bounds[0],b.bounds[0])<=1e-7): continue
                intersection=trimesh.boolean.intersection([a,b],engine='manifold')
                v=abs(intersection.volume) if len(intersection.faces) else 0.0
                if v>1e-5:
                    overlaps.append({'parts':[data['parts'][j]['name'],data['parts'][i]['name']],'mm3':float(v)})
        if overlaps: errors.append('Positive-volume intersections found')
    if 'union_shells' in checks and not errors:
        count=len(trimesh.boolean.union(meshes,engine='manifold').split())
        if count!=checks['union_shells']: errors.append(f'Union has {count} shells; expected {checks["union_shells"]}')
    return {'ok':not errors,'size_mm':size.round(5).tolist(),'parts':rows,'overlaps':overlaps,'errors':errors,'profile':profile['name']}
