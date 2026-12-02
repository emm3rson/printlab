import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from printlab.cli import STARTER
from printlab.geometry import read, snapshot, write
from printlab.motion import run as run_motion, validate_cases
from printlab.preview_server import PreviewServer, dev, health, request, signature


@pytest.fixture
def server(tmp_path):
    instance = PreviewServer(tmp_path, 0)
    def run():
        try:
            instance.serve_forever(poll_interval=.05)
        finally:
            instance.server_close()
    worker = threading.Thread(target=run, daemon=True)
    instance.watcher.start()
    worker.start()
    try:
        yield instance
    finally:
        instance.shutdown()
        instance.server_close()
        worker.join(timeout=5)


def model(root, slug):
    p = root / 'projects' / slug
    p.mkdir(parents=True)
    write(p / 'spec.json', {'title': slug, 'size_mm': [12, 10, 4]})
    (p / 'model.py').write_text(STARTER)
    return p


def wait_state(server, slug, expected, revision=None):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        state = request(server.server_port, f'/projects/{slug}/status')
        if state['status'] == expected and (revision is None or state['revision'] != revision):
            return state
        time.sleep(.1)
    pytest.fail(f'Timed out waiting for {expected}: {state}')


def test_two_projects_reconnect_and_watch_error_recovery(server):
    a = model(server.root, 'bracket')
    b = model(server.root, 'enclosure')
    first = dev(a, server.server_port, root=server.root)
    second = dev(b, server.server_port, root=server.root)
    assert first['ready'] and second['ready']
    assert first['summary'] == {'size_mm': [12, 10, 4], 'parts': 1, 'profile': 'Bambu Lab A1 mini / 0.4 mm'}
    assert first['url'] != second['url']
    assert len(health(server.server_port, server.root)['projects']) == 2
    with urlopen(first['url']) as response:
        assert response.headers['Cache-Control'] == 'no-store'
        body = response.read().decode()
        assert 'fetch(\'status\'' in body and 'Preview outdated' in body
    assert 'fetch(\'status\'' not in (a / 'outputs/viewer.html').read_text()

    # The test harness stands in for user consent. Reconnecting must preserve it.
    approval = a / 'work/approval.json'
    write(approval, snapshot(a)[1])
    before = (a / 'work/state.json').stat().st_mtime_ns
    assert dev(a, server.server_port, root=server.root)['ready']
    assert approval.is_file() and (a / 'work/state.json').stat().st_mtime_ns == before

    write(a / 'spec.json', {'title': 'Revised', 'size_mm': [20, 10, 4]})
    changed = wait_state(server, 'bracket', 'ready', first['revision'])
    assert changed['revision'] != first['revision']
    assert not approval.exists()
    assert snapshot(a)[0]['checks']['expected_size_mm'] == [20, 10, 4]
    assert not list((a / 'outputs').glob('*.stl'))
    assert not list((a / 'outputs').glob('*.3mf'))

    # Failure keeps the last good artifact, reports the error, then recovers.
    original = (a / 'model.py').read_text()
    (a / 'model.py').write_text('raise ValueError("deliberate model failure")')
    failed = wait_state(server, 'bracket', 'error')
    assert not failed['ready'] and 'deliberate model failure' in failed['error']
    assert failed['revision'] == changed['revision']
    assert request(server.server_port, '/projects/enclosure/status')['ready']
    (a / 'model.py').write_text(original)
    assert wait_state(server, 'bracket', 'ready')['ready']


def test_routes_restrict_files_projects_and_cross_origin_posts(server):
    p = model(server.root, 'part')
    (p / 'private.txt').write_text('private')
    request(server.server_port, '/register', {'project': 'part'})
    for path in ('/', '/projects/part/model.py', '/projects/part/../spec.json',
                 '/projects/part/%2e%2e/spec.json', '/projects/missing/', '/private.txt'):
        with pytest.raises(HTTPError) as err:
            urlopen(f'http://127.0.0.1:{server.server_port}{path}')
        assert err.value.code == 404
    for slug in ('../other', '/absolute', None, ['part']):
        with pytest.raises(HTTPError) as err:
            request(server.server_port, '/register', {'project': slug})
        assert err.value.code == 400
    req = Request(f'http://127.0.0.1:{server.server_port}/stop', data=b'{}',
                  headers={'Content-Type': 'application/json', 'Origin': 'https://example.com'})
    with pytest.raises(HTTPError) as err:
        urlopen(req)
    assert err.value.code == 403
    with pytest.raises(ValueError, match='another service'):
        health(server.server_port, server.root / 'another-workspace')
    with pytest.raises(OSError):
        PreviewServer(server.root, server.server_port)


def test_open_outputs_requires_current_approval_and_same_origin(server, monkeypatch):
    p = model(server.root, 'part')
    state = dev(p, server.server_port, root=server.root)
    url = state['url'] + 'open-outputs'
    origin = f'http://127.0.0.1:{server.server_port}'
    def post(origin_header=None):
        headers = {'Content-Type': 'application/json'}
        if origin_header is not None:
            headers['Origin'] = origin_header
        return urlopen(Request(url, data=b'{}', headers=headers))
    for bad_origin in (None, 'https://example.com'):
        with pytest.raises(HTTPError) as err:
            post(bad_origin)
        assert err.value.code == 403
    with pytest.raises(HTTPError) as err:
        post(origin)
    assert err.value.code == 409
    request(server.server_port, '/projects/part/approve-export', {'revision': state['revision'], 'format': 'stl'})
    if __import__('os').name == 'nt':
        opened = []
        monkeypatch.setattr('printlab.preview_server.os.startfile', opened.append)
        with post(origin) as response:
            assert response.status == 200
        assert opened == [str((p / 'outputs').resolve())]
        (p / 'model.py').write_text(STARTER + '\n# changed')
        with pytest.raises(HTTPError) as err:
            post(origin)
        assert err.value.code == 409
        assert len(opened) == 1


def test_preview_missing_metadata_reuses_valid_snapshot_and_approval(server):
    p = model(server.root, 'part')
    assert dev(p, server.server_port, root=server.root)['ready']
    approval = p / 'work/approval.json'
    write(approval, snapshot(p)[1])
    before = (p / 'work/state.json').stat().st_mtime_ns
    (p / 'work/preview-state.json').unlink()
    wait_state(server, 'part', 'queued')
    assert wait_state(server, 'part', 'ready')['ready']
    assert approval.exists()
    assert (p / 'work/state.json').stat().st_mtime_ns == before


def test_watcher_ignores_generated_files(tmp_path):
    p = model(tmp_path, 'part')
    before = signature(p)
    write(p / 'work/assembly.json', {'generated': True})
    write(p / 'outputs/viewer.html', {'generated': True})
    write(p / '__pycache__/cache.pyc', {'generated': True})
    assert signature(p) == before
    write(p / 'inputs/reference.json', {'editable': True})
    assert signature(p) != before


def test_motion_is_on_demand_advisory_and_bound_to_current_snapshot(server):
    p = model(server.root, 'mechanism')
    (p / 'mechanism.py').write_text('''
def check(assembly):
    name = assembly['parts'][0]['name']
    return [{'label': 'Travel', 'driver': 'Input', 'unit': 'mm',
             'poses': [{'input': 0, 'parts': {}},
                       {'input': 1, 'parts': {name: [1, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0]}}],
             'checks': [{'label': 'Clearance', 'passed': False, 'detail': 'Hits stop', 'sample': 1}]}]
''')
    prefix = '/projects/mechanism/'
    initial = dev(p, server.server_port, root=server.root)
    assert initial['ready'] and 'motion' not in initial
    assert not (p / 'work/motion.json').exists()
    revision = initial['revision']
    approved = request(server.server_port, prefix + 'approve-export', {'revision': revision, 'format': 'stl'})
    assert approved['approved']

    report = run_motion(p)
    assert report['passed'] is False and report['cases'][0]['samples'] == 2
    state = request(server.server_port, prefix + 'status')
    result = request(server.server_port, prefix + 'motion')
    assert state['ready'] and state['approved'] and state['revision'] == revision
    assert result['version'] == state['motion'] and result['revision'] == revision
    assert result['cases'][0]['checks'][0]['sample'] == 1
    assert result['state'] == snapshot(p)[1]
    assert run_motion(p) == report

    write(p / 'spec.json', {'title': 'Revised', 'size_mm': [20, 10, 4]})
    assert 'motion' not in wait_state(server, 'mechanism', 'ready', revision)
    with pytest.raises(HTTPError) as err:
        request(server.server_port, prefix + 'motion')
    assert err.value.code == 404
    assert run_motion(p)['passed'] is False
    assert request(server.server_port, prefix + 'motion')['revision'] != revision


@pytest.mark.parametrize(('part', 'xx', 'message'), [
    ('Missing', 1, 'part names'),
    ('Body', -1, 'proper rotations'),
    ('Body', 2, 'proper rotations'),
])
def test_motion_rejects_invalid_pose(part, xx, message):
    cases = [{'label': 'Travel', 'driver': 'Input', 'unit': 'mm',
              'poses': [{'input': 0, 'parts': {}},
                        {'input': 1, 'parts': {part: [xx, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0]}}],
              'checks': [{'label': 'Clearance', 'passed': True, 'detail': 'Clear'}]}]
    with pytest.raises(ValueError, match=message):
        validate_cases(cases, {'Body'})


def test_stop_then_restart_on_same_port(server):
    p = model(server.root, 'part')
    assert dev(p, server.server_port, root=server.root)['ready']
    assert dev(port=server.server_port, stop=True, root=server.root)['stopped']
    # The old listener is gone; the stable origin is immediately reusable.
    with PreviewServer(server.root, server.server_port) as restarted:
        assert restarted.projects == {}


def test_stop_cancels_active_modeling_process(server):
    p = model(server.root, 'slow')
    (p / 'model.py').write_text('''import time
def build(spec, project_dir):
    (project_dir / 'work/started').write_text('started')
    time.sleep(3)
    (project_dir / 'work/finished').write_text('should be cancelled')
    raise ValueError('finished')
''')
    request(server.server_port, '/register', {'project': 'slow'})
    deadline = time.monotonic() + 10
    while not (p / 'work/started').exists() and time.monotonic() < deadline:
        time.sleep(.1)
    assert (p / 'work/started').exists()
    assert dev(port=server.server_port, stop=True, root=server.root)['stopped']
    time.sleep(3.2)
    assert not (p / 'work/finished').exists()


@pytest.mark.parametrize('format', ['stl', '3mf'])
def test_viewer_approval_exports_exact_snapshot_and_downloads(server, format):
    p = model(server.root, 'part')
    state = dev(p, server.server_port, root=server.root)
    assert not state['approved'] and 'export' not in state
    # Only synthetic test geometry is approved by the test harness.
    approved = request(server.server_port, '/projects/part/approve-export',
                       {'revision':state['revision'], 'format':format})
    assert approved['approved'] and approved['export']['format'] == format
    assert read(p/'work/approval.json') == snapshot(p)[1]
    file = approved['export']['files'][0]
    assert file['name'] == ('part-body.stl' if format == 'stl' else 'part.3mf')
    with urlopen(state['url']+file['url']) as response:
        assert response.read() == (p/'outputs'/file['name']).read_bytes()
        assert 'attachment;' in response.headers['Content-Disposition']
    before = (p/'outputs'/file['name']).stat().st_mtime_ns
    request(server.server_port, '/projects/part/approve-export', {'revision':state['revision'], 'format':format})
    assert (p/'outputs'/file['name']).stat().st_mtime_ns == before
    assert dev(p, server.server_port, root=server.root)['approved']
    (p/'model.py').write_text((p/'model.py').read_text()+'\n# stale download\n')
    with pytest.raises(HTTPError) as err:urlopen(state['url']+file['url'])
    assert err.value.code == 409
    assert not request(server.server_port,'/projects/part/status')['approved']
    # Restore and wait for the same exact source/geometry snapshot.
    (p/'model.py').write_text(STARTER)
    wait_state(server,'part','ready')
    (p/'outputs'/file['name']).write_bytes(b'tampered')
    with pytest.raises(HTTPError) as err:urlopen(state['url']+file['url'])
    assert err.value.code == 409


def test_reject_stale_preview_and_invalid_format_before_recording_approval(server):
    p = model(server.root, 'part')
    state = dev(p, server.server_port, root=server.root)
    for payload in ({'revision':'older-tab','format':'stl'},
                    {'revision':state['revision'],'format':'invalid'}, []):
        with pytest.raises(HTTPError) as err:
            request(server.server_port, '/projects/part/approve-export', payload)
        assert err.value.code == 409
        assert not (p/'work/approval.json').exists()
    # Same-looking geometry after a source change still needs fresh consent.
    with (p/'model.py').open('a') as source:source.write('\n# revised source\n')
    with pytest.raises(HTTPError):
        request(server.server_port, '/projects/part/approve-export', {'revision':state['revision'],'format':'stl'})
    updated = wait_state(server, 'part', 'ready', state['revision'])
    assert not updated['approved'] and not list((p/'outputs').glob('*.stl'))
    with pytest.raises(HTTPError):
        request(server.server_port, '/projects/part/approve-export', {'revision':state['revision'],'format':'stl'})
    (p/'outputs/viewer.html').write_text('<body>unreviewed preview</body>')
    with pytest.raises(HTTPError):
        request(server.server_port, '/projects/part/approve-export', {'revision':updated['revision'],'format':'stl'})
    assert not (p/'work/approval.json').exists()


def test_source_change_during_export_does_not_publish_files(server, monkeypatch):
    import printlab.exporting as exporting
    p = model(server.root, 'part')
    state = dev(p, server.server_port, root=server.root)
    original = exporting.export_stl
    def changing_export(data, folder, project_name=None):
        rows = original(data, folder, project_name)
        with (p/'model.py').open('a') as source:source.write('\n# edited during export\n')
        return rows
    monkeypatch.setattr(exporting,'export_stl',changing_export)
    with pytest.raises(HTTPError) as err:
        request(server.server_port, '/projects/part/approve-export', {'revision':state['revision'],'format':'stl'})
    assert err.value.code == 409
    assert not list((p/'outputs').glob('*.stl'))
    assert not (p/'work/export.json').exists()
    assert not request(server.server_port, '/projects/part/status')['approved']
