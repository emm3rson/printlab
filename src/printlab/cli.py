"""Shared commands. Run --help for the available workflow."""
from __future__ import annotations
import argparse,importlib.util,json,re,runpy,shutil,sys
from hashlib import sha256
from pathlib import Path
from .geometry import REPO,viewer,read,write,project,source_hash,digest,snapshot,materialize,validate,printer_profile

VIEWER_VERSION=2

STARTER='''import trimesh
from printlab.modeling import part

def build(spec, project_dir):
    # Replace this example with the geometry needed by the task.
    size = spec["size_mm"]
    body = trimesh.creation.box(extents=size)
    body.apply_translation([0, 0, size[2] / 2])
    return {
        "title": spec["title"],
        "checks": {"expected_size_mm": size},
        "parts": [part("Body", body, shade=0.75)],
    }
'''

def doctor():
    names=['numpy','trimesh','manifold3d','mapbox_earcut','shapely','PIL','lib3mf','cadquery','svgpathtools']
    report={'python':sys.executable,'dependencies':{n:bool(importlib.util.find_spec(n)) for n in names},'profile':printer_profile()['name']}
    blender=shutil.which('blender')
    if not blender:
        candidates=sorted(Path('C:/Program Files/Blender Foundation').glob('Blender */blender.exe'))
        blender=str(candidates[-1]) if candidates else None
    report['blender']=blender
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor')
    p=sub.add_parser('test',help='Run the workspace test suite');p.add_argument('paths',nargs='*')
    p=sub.add_parser('new');p.add_argument('slug')
    p=sub.add_parser('dev',help='Start or reuse the workspace viewer and watch a project')
    p.add_argument('project',type=Path,nargs='?')
    p.add_argument('--port',type=int,default=8766)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--status',action='store_true')
    group.add_argument('--stop',action='store_true')
    for name in ['build','preview','motion','approve','export','clean']:
        p=sub.add_parser(name);p.add_argument('project',type=Path)
        if name=='build':p.add_argument('--manifest',type=Path)
        if name=='preview':p.add_argument('--view',choices=['top','underside','front','right','perspective'],default='perspective')
        if name=='export':p.add_argument('--format',choices=['stl','3mf'],default='stl')
        if name=='clean':p.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    try:
        if args.command=='test':
            import pytest
            return pytest.main(args.paths or ['tests'])
        if args.command=='doctor':result=doctor()
        elif args.command=='dev':
            from .preview_server import dev
            result=dev(args.project,args.port,status=args.status,stop=args.stop)
            for item in result.get('projects',[result]):
                item.pop('revision',None)
                if item.get('error') is None:item.pop('error',None)
        elif args.command=='new':
            if not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*',args.slug):raise ValueError('Use a lowercase project slug with letters, digits and hyphens')
            p=REPO/'projects'/args.slug
            if p.exists():raise ValueError('Project already exists')
            p.mkdir(parents=True)
            for folder in ['inputs','work','outputs']:(p/folder).mkdir()
            write(p/'spec.json',{'title':args.slug.replace('-',' ').title(),'size_mm':[20,20,5]})
            (p/'model.py').write_text(STARTER,encoding='utf-8');result={'project':str(p),'next':f'Edit spec.json and model.py, then run dev projects/{args.slug}.'}
        else:
            p=project(args.project)
            if args.command=='clean':
                target=(p/'work').resolve()
                if target.parent!=p or target==p or (p/'work').is_symlink() or (p/'work').is_junction():raise ValueError('Unsafe cleanup target')
                result={'target':str(target),'files':len(list(target.rglob('*'))) if target.exists() else 0,'deleted':False}
                if args.apply and target.exists():shutil.rmtree(target);result['deleted']=True
            elif args.command=='build':
                work=p/'work';work.mkdir(exist_ok=True)
                # Existing approval is invalidated even if a build later fails.
                (work/'approval.json').unlink(missing_ok=True)
                before=source_hash(p)
                if args.manifest:
                    original=args.manifest.resolve();manifest=read(original)
                    for part in manifest.get('parts',[]):
                        if 'stl' in part:part['stl']=str((original.parent/part['stl']).resolve())
                else:
                    ns=runpy.run_path(str(p/'model.py'))
                    manifest=ns['build'](read(p/'spec.json'),p)
                if before!=source_hash(p):raise ValueError('Build changed its own source/inputs; rerun after stabilizing the source')
                write(work/'manifest-input.json',manifest)
                data=materialize(manifest,work)
                report=validate(data);write(work/'validation.json',report)
                if not report['ok']:raise ValueError('; '.join(report['errors']))
                write(work/'assembly.json',data)
                write(work/'state.json',{'source':before,'geometry':digest(data)})
                result={'built':str(p),'parts':len(data['parts']),'size_mm':report['size_mm']}
            elif args.command=='motion':
                from .motion import run
                result=run(p)
                record=p/'work/preview-state.json'
                # Upgrade a saved viewer only when this project requests motion.
                if record.is_file() and read(record).get('viewer_version', 0) < VIEWER_VERSION:
                    preview(p,snapshot(p)[0])
            else:
                data,state=snapshot(p)
                if args.command=='preview':
                    result=preview(p,data,args.view)
                elif args.command=='approve':
                    # The calling agent is responsible for explicit human consent.
                    write(p/'work/approval.json',state);result={'recorded':True,'geometry':state['geometry'],'note':'Record only after explicit user approval or waiver'}
                elif args.command=='export':
                    approval=p/'work/approval.json'
                    if not approval.exists() or read(approval)!=state:raise ValueError('This snapshot needs user approval before final export')
                    report=validate(data)
                    if not report['ok']:raise ValueError('; '.join(report['errors']))
                    from .exporting import export_stl,export_3mf
                    out=p/'outputs';out.mkdir(exist_ok=True)
                    result=export_stl(data,out,p.name) if args.format=='stl' else export_3mf(data,out/(p.name+'.3mf'))
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(2,f'printlab: {exc}\n')
def preview(p,data,view='perspective'):
    from .rendering import render
    out=p/'outputs';out.mkdir(exist_ok=True)
    # Publish complete artifacts so HTTP never reads a half-written viewer.
    viewer.build(p/'work/assembly.json',out/'viewer.tmp.html')
    render(data,out/'review.tmp.png',view)
    (out/'review.tmp.png').replace(out/'review.png')
    (out/'viewer.tmp.html').replace(out/'viewer.html')
    _,state=snapshot(p)
    write(p/'work/preview-state.json',{'state':state,'viewer_version':VIEWER_VERSION,
                                    'viewer_sha256':sha256((out/'viewer.html').read_bytes()).hexdigest()})
    return {'viewer':str(out/'viewer.html'),'fallback':str(out/'review.png'),'view':view}

if __name__=='__main__':sys.exit(main())
