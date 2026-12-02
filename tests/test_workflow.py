import json,sys,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np,pytest,trimesh
from printlab.geometry import validate,digest,source_hash,write,snapshot
from printlab.exporting import export_3mf,export_stl
from printlab.rendering import render
from printlab.cli import main

def part(name,body,group='Object',shells=1,color='#BFBFBF'):
    return {'name':name,'vertices':body.vertices.tolist(),'faces':body.faces.tolist(),'local_vertices':body.vertices.tolist(),'local_faces':body.faces.tolist(),'object':group,'color':color,'shells':shells,'shade':.75,'explode':[0,0,0]}
def box(size=(10,10,5),move=(0,0,2.5)):
    m=trimesh.creation.box(extents=size);m.apply_translation(move);return m

def test_dimensioned_part_and_stl_readback(tmp_path):
    data={'title':'Bracket','parts':[part('Body',box())],'checks':{'expected_size_mm':[10,10,5]}}
    assert validate(data)['ok']
    files=export_stl(data,tmp_path)
    m=trimesh.load_mesh(files[0]['file'])
    assert m.is_volume and np.allclose(m.extents,[10,10,5])

def test_independent_assembly_and_quantities(tmp_path):
    data={'title':'Assembly','parts':[part('Left',box(),group='Left'),part('Right',box(move=(25,0,2.5)),group='Right')],'checks':{'intersections':True}}
    assert validate(data)['ok']
    files=export_stl(data,tmp_path)
    assert len(files)==1 and files[0]['quantity']==2
    path=tmp_path/'assembly.3mf';export_3mf(data,path)
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('3D/3dmodel.model'))
        assert len(root.findall('.//{*}build/{*}item'))==2

def test_print_plates_export_separately_at_local_coordinates(tmp_path):
    data = {
        'title': 'Color plates',
        'parts': [
            part('First', box(move=(15, 15, 2.5)), group='First', color='#FFFFFF'),
            part('Second', box(move=(215, 15, 2.5)), group='Second', color='#000000'),
            part('Third', box(move=(240, 20, 2.5)), group='Third', color='#000000'),
        ],
        'plates': [
            {'name': 'white', 'origin': [0, 0], 'objects': ['First']},
            {'name': 'black', 'origin': [200, 0], 'objects': ['Second', 'Third']},
        ],
    }
    assert validate(data)['ok']
    rows = export_3mf(data, tmp_path / 'model.3mf')
    assert [(Path(row['file']).name, row['objects']) for row in rows] == [
        ('model-white.3mf', 1), ('model-black.3mf', 2),
    ]
    with zipfile.ZipFile(rows[1]['file']) as archive:
        model = ET.fromstring(archive.read('3D/3dmodel.model'))
        assert model.find('.//{*}base').get('displaycolor') == '#000000FF'
        vertices = model.findall('.//{*}vertex')
        x = [float(vertex.get('x')) for vertex in vertices]
        assert (min(x), max(x)) == (10, 45)
    data['plates'][1]['origin'] = [220, 0]
    assert not validate(data)['ok']
    data['plates'][1]['objects'].append('First')
    with pytest.raises(ValueError, match='multiple print plates'):
        validate(data)


def test_embedded_regions_and_named_materials(tmp_path):
    black=box((4,4,.8),(0,0,.4));white=trimesh.boolean.difference([box((12,12,2.2),(0,0,1.1)),black],engine='manifold')
    data={'title':'Inlay','parts':[part('Inlay',black,color='#000000'),part('Backing',white,color='#FFFFFF')],'checks':{'intersections':True,'union_shells':1}}
    assert validate(data)['ok']
    path=tmp_path/'inlay.3mf';export_3mf(data,path)
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('Metadata/model_settings.config'))
        assert [p.find('metadata[@key="extruder"]').get('value') for p in root.findall('./object/part')]==['1','2']
        model=ET.fromstring(z.read('3D/3dmodel.model'))
        assert len(model.findall('.//{*}build/{*}item'))==1

def test_organic_mesh_and_occluded_render(tmp_path):
    sphere=trimesh.creation.icosphere(subdivisions=2,radius=8);sphere.apply_translation([0,0,8])
    data={'title':'Organic','parts':[part('Sphere',sphere)]}
    assert validate(data)['ok']
    export_3mf(data,tmp_path/'sphere.3mf')
    render(data,tmp_path/'sphere.png')
    from PIL import Image
    arr=np.array(Image.open(tmp_path/'sphere.png'))
    assert np.any(arr!=242) and len(np.unique(arr[:,:,0]))>3

def test_invalid_and_interfering_geometry():
    a=box();a.update_faces(np.arange(len(a.faces)-1))
    assert not validate({'parts':[part('Open',a)]})['ok']
    inverted=box();inverted.invert()
    assert not validate({'parts':[part('Inverted',inverted)]})['ok']
    data={'parts':[part('A',box()),part('B',box(move=(2,0,2.5)))],'checks':{'intersections':True}}
    assert not validate(data)['ok']
    assert not validate({'parts':[part('Huge',box((300,10,5)))]})['ok']
    assert not validate({'parts':[part('Wrong size',box())],'checks':{'expected_size_mm':[1,1,1]}})['ok']

def test_islands_must_be_declared():
    islands=trimesh.util.concatenate([box(),box(move=(25,0,2.5))])
    assert not validate({'parts':[part('Islands',islands)]})['ok']
    assert validate({'parts':[part('Islands',islands,shells=2)]})['ok']


def test_default_mini_bounds_and_explicit_full_size_a1():
    data={'parts':[part('Body',box((180,180,180),(0,0,90)))]}
    assert validate(data)['ok']
    assert validate(data)['profile']=='Bambu Lab A1 mini / 0.4 mm'
    for size in ((181,10,5),(10,181,5),(10,10,181)):
        data={'parts':[part('Body',box(size,(0,0,size[2]/2)))]}
        assert not validate(data)['ok']
        assert validate(data|{'profile':'profiles/bambu-a1-0.4.json'})['ok']


def test_editable_default_profile_and_brim(monkeypatch,tmp_path):
    import printlab.geometry as geometry
    write(tmp_path/'profiles/settings.json',{'default_profile':'profiles/custom.json'})
    custom={'name':'Custom','bed_mm':[100,100,100],'brim_allowance_mm':2}
    write(tmp_path/'profiles/custom.json',custom)
    monkeypatch.setattr(geometry,'REPO',tmp_path)
    data={'parts':[part('Body',box((96,96,5)))]}
    assert validate(data)['ok'] and validate(data)['profile']=='Custom'
    assert not validate({'parts':[part('Body',box((97,96,5)))]})['ok']
    for invalid in ({'bed_mm':[0,100,100]},{'bed_mm':[100,100]},
                    {'bed_mm':[float('nan'),100,100]},{'brim_allowance_mm':-1}):
        with pytest.raises(ValueError):geometry.printer_profile(custom|invalid)

def test_source_and_geometry_changes_invalidate_snapshot(tmp_path):
    write(tmp_path/'spec.json',{'size':10});(tmp_path/'model.py').write_text('# editable')
    data={'parts':[part('Body',box())]};write(tmp_path/'work/assembly.json',data)
    write(tmp_path/'work/state.json',{'source':source_hash(tmp_path),'geometry':digest(data)})
    assert snapshot(tmp_path)[0]==data
    (tmp_path/'model.py').write_text('# changed')
    with pytest.raises(ValueError,match='changed'):snapshot(tmp_path)

def test_cli_export_requires_approval_and_rebuild_invalidates(tmp_path,monkeypatch,capsys):
    p=tmp_path/'demo';p.mkdir();write(p/'spec.json',{})
    (p/'model.py').write_text('from printlab.cli import STARTER\n'+__import__('printlab.cli',fromlist=['STARTER']).STARTER)
    write(p/'spec.json',{'title':'Demo','size_mm':[12,10,4]})
    def call(*args):
        monkeypatch.setattr(sys,'argv',['printlab',*map(str,args)]);main()
    call('build',p)
    with pytest.raises(SystemExit) as err:call('export',p)
    assert err.value.code==2
    call('preview',p);assert (p/'outputs/viewer.html').is_file()
    from PIL import Image
    assert len(np.unique(np.array(Image.open(p/'outputs/review.png'))[:,:,0]))>=4
    # Test harness represents explicit user consent, not automatic agent approval.
    call('approve',p);call('export',p,'--format','3mf')
    assert (p/'outputs/demo.3mf').is_file()
    call('export',p,'--format','stl')
    assert (p/'outputs/demo-body.stl').is_file()
    call('build',p)
    assert not (p/'work/approval.json').exists()

def test_modeling_helpers_extrude_flattened_regions():
    from shapely.geometry import MultiPolygon, box as rect
    from printlab.modeling import extrude, part, polygons
    shape=MultiPolygon([rect(0,0,4,4),rect(10,0,12,2)])
    assert len(polygons(shape))==2
    m=extrude(shape,2,z=1)
    assert np.allclose(m.bounds,[[0,0,1],[12,4,3]]) and abs(m.volume-40)<1e-6
    p=part('Body',m,shells=2)
    assert p['shells']==2 and len(p['faces'])==len(m.faces)
