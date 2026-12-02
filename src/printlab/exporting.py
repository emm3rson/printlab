"""Portable multi-object 3MF and minimal STL exports."""
from __future__ import annotations
import hashlib,re,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np,trimesh,lib3mf
from .geometry import mesh, print_plates
NS='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
ET.register_namespace('',NS)
def tag(parent,name,attrs=None,text=None):
    e=ET.SubElement(parent,f'{{{NS}}}{name}',attrs or {});e.text=text;return e
def strict_read(path, expected_bounds=None):
    model=lib3mf.get_wrapper().CreateModel();reader=model.QueryReader('3mf');reader.SetStrictModeActive(True);reader.ReadFromFile(str(path))
    if reader.GetWarningCount(): raise ValueError('3MF reader warnings: '+str([reader.GetWarning(i) for i in range(reader.GetWarningCount())]))
    it=model.GetMeshObjects();count=0
    while it.MoveNext():
        if not it.GetCurrentMeshObject().IsManifoldAndOriented(): raise ValueError('Exported 3MF contains a nonmanifold mesh')
        count+=1
    if expected_bounds is not None:
        bounds=model.GetOutbox()
        if not np.allclose([list(bounds.MinCoordinate),list(bounds.MaxCoordinate)],expected_bounds,atol=1e-5):raise ValueError('3MF bounds changed on export')
    return count

def plate_paths(data, path):
    path = Path(path)
    return [
        (plate, path.with_stem(f"{path.stem}-{plate['name']}"))
        for plate in print_plates(data)
    ] or [(None, path)]


def export_3mf(data, path):
    rows = []
    for plate, output in plate_paths(data, path):
        if plate is None:
            rows.extend(_export_3mf(data, output))
        else:
            objects = set(plate['objects'])
            parts = [part for part in data['parts'] if part['object'] in objects]
            title = f"{data['title']} ({plate['name']})"
            rows.extend(_export_3mf({'title': title, 'parts': parts}, output, (*plate['origin'], 0)))
    return rows


def _export_3mf(data, path, origin=(0, 0, 0)):
    model=ET.Element(f'{{{NS}}}model',{'unit':'millimeter','{http://www.w3.org/XML/1998/namespace}lang':'en-US'})
    tag(model,'metadata',{'name':'Application'},'Printlab')
    tag(model,'metadata',{'name':'Title'},data.get('title','Model'))
    tag(model,'metadata',{'name':'Description'},'Named mesh parts with material assignments. Select printer/material and check slicing before printing.')
    resources=tag(model,'resources');colors=list(dict.fromkeys(p['color'] for p in data['parts']))
    mats=tag(resources,'basematerials',{'id':'1'})
    for i,c in enumerate(colors):tag(mats,'base',{'name':f'Material {i+1} {c}','displaycolor':c+'FF'})
    groups={};config=ET.Element('config')
    for oid,part in enumerate(data['parts'],2):
        groups.setdefault(part['object'],[]).append((oid,part))
        obj=tag(resources,'object',{'id':str(oid),'type':'model','name':part['name'],'pid':'1','pindex':str(colors.index(part['color']))})
        geo=tag(obj,'mesh');vertices=tag(geo,'vertices');faces=tag(geo,'triangles')
        # Serialize at float32 precision as used by STL and common slicers.
        m=mesh(part)
        for v in m.vertices - origin:tag(vertices,'vertex',dict(zip(('x','y','z'),map(lambda n:format(float(n),'.12g'),v))))
        for a,b,c in m.faces:tag(faces,'triangle',{'v1':str(a),'v2':str(b),'v3':str(c)})
    build=tag(model,'build');first_group_id=len(data['parts'])+2
    def metadata(parent,k,v):ET.SubElement(parent,'metadata',{'key':k,'value':str(v)})
    for group_id,(name,parts) in enumerate(groups.items(),first_group_id):
        group=tag(resources,'object',{'id':str(group_id),'type':'model','name':name});components=tag(group,'components')
        obj=ET.SubElement(config,'object',{'id':str(group_id)});metadata(obj,'name',name)
        for oid,part in parts:
            tag(components,'component',{'objectid':str(oid)})
            child=ET.SubElement(obj,'part',{'id':str(oid),'subtype':'normal_part'})
            metadata(child,'name',part['name']);metadata(child,'extruder',colors.index(part['color'])+1)
        tag(build,'item',{'objectid':str(group_id)})
    types='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="application/octet-stream"/></Types>'
    rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
    path=Path(path)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',types);z.writestr('_rels/.rels',rels)
        z.writestr('3D/3dmodel.model',ET.tostring(model,encoding='utf-8',xml_declaration=True))
        z.writestr('Metadata/model_settings.config',ET.tostring(config,encoding='utf-8',xml_declaration=True))
    expected=np.vstack([mesh(p).bounds for p in data['parts']])
    bounds=np.array([expected.min(0),expected.max(0)]) - origin
    if strict_read(path,bounds)!=len(data['parts']):raise ValueError('3MF mesh count changed on export')
    return [{'file':str(path),'objects':len(groups),'parts':len(data['parts'])}]

def export_stl(data,folder,project_name=None):
    unique={}
    for part in data['parts']:
        m=mesh(part)
        # Remove only placement, retaining the reviewed rotation/print orientation.
        m.apply_translation([-m.bounds[:,0].mean(),-m.bounds[:,1].mean(),-m.bounds[0,2]])
        payload=m.export(file_type='stl');key=hashlib.sha256(payload).hexdigest()
        if key in unique:unique[key]['quantity']+=1;continue
        slug=re.sub('[^a-z0-9]+','-',part['name'].lower()).strip('-') or 'part'
        stem=(project_name+'-' if project_name else '')+slug
        path=Path(folder)/(stem+'.stl')
        if any(r['file']==str(path) for r in unique.values()):path=path.with_stem(stem+'-'+key[:8])
        path.write_bytes(payload)
        reread=trimesh.load_mesh(path)
        if not reread.is_volume or not np.allclose(reread.extents,m.extents,atol=1e-5):raise ValueError('Invalid STL read-back')
        unique[key]={'file':str(path),'quantity':1}
    return list(unique.values())
