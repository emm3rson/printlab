"""Shared local preview hosting, source watching, and automatic CLI startup.

Uses the standard library; each rebuild runs in a fresh modeling subprocess.
"""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from .geometry import REPO, digest, project, read, snapshot, source_files
from .motion import current_result
from .review import approve_export, download_file, export_receipt, reviewed_snapshot


def signature(p):
    return tuple((str(f.relative_to(p)), f.stat().st_mtime_ns, f.stat().st_size)
                 for f in source_files(p))


def artifacts(p):
    return tuple(f.stat().st_mtime_ns if f.is_file() else None for f in
                 (p / 'outputs/viewer.html', p / 'outputs/review.png', p / 'work/preview-state.json'))


def summary(p):
    # Compact build facts so agents need not open work/validation.json.
    try:
        report = read(p / 'work/validation.json')
        return {'size_mm': report['size_mm'], 'parts': len(report['parts']), 'profile': report['profile']}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def project_path(root, slug):
    if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError('Expected a project slug, such as bracket.')
    p = project(root / 'projects' / slug)
    if p.parent != (root / 'projects').resolve():
        raise ValueError('Dev projects must be directly inside this workspace projects folder.')
    return p


def live_script(revision):
    # Inject only into HTTP responses. Saved viewers stay self-contained.
    script = (REPO / '.agents/skills/3d-print/assets/review.js').read_text(encoding='utf-8')
    return '<script>' + script.replace('__REVIEW_REVISION__', json.dumps(revision)) + '</script>'



class PreviewServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, root, port):
        self.root = Path(root).resolve()
        self.projects = {}
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.build_process = None
        self.watcher = threading.Thread(target=self.watch, daemon=True)
        super().__init__(('127.0.0.1', port), PreviewHandler)

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def identity(self):
        return {'service': 'printlab-dev', 'protocol': 1, 'workspace': str(self.root)}

    def state(self, slug):
        with self.lock:
            entry = self.projects[slug]
            ready = entry['ready'] and signature(entry['path']) == entry['signature'] and artifacts(entry['path']) == entry['artifacts']
            receipt = export_receipt(entry['path'], entry.get('snapshot'), entry['revision']) if ready else None
            result = {k: entry[k] for k in ('status', 'error', 'revision')} | {
                'ready': ready, 'approved': bool(receipt),
                'project': slug,
                'url': f'http://127.0.0.1:{self.server_port}/projects/{slug}/',
            }
            if ready:
                result['summary'] = summary(entry['path'])
                motion, _ = current_result(entry['path'], entry['snapshot'])
                if motion:
                    result['motion'] = motion
            if receipt:
                result['export'] = {'format': receipt['format'], 'files': [
                    {k: v for k, v in f.items() if k != 'sha256'} | {'url': f"exports/{f['name']}"}
                    for f in receipt['files']]}
            return result

    def register(self, slug):
        p = project_path(self.root, slug)
        current = signature(p)
        with self.lock:
            if slug not in self.projects:
                self.projects[slug] = {'path': p, 'signature': current, 'artifacts': None, 'changed': time.monotonic(),
                                       'operation': threading.Lock(), 'ready': False, 'status': 'queued',
                                       'error': None, 'revision': None}
            elif current != self.projects[slug]['signature']:
                self.projects[slug].update(signature=current, changed=time.monotonic(),
                                           ready=False, status='queued', error=None)
                (p / 'work/approval.json').unlink(missing_ok=True)
        return self.state(slug)

    def watch(self):
        while not self.stopping.wait(.5):
            with self.lock:
                entries = list(self.projects.values())
            for entry in entries:
                if self.stopping.is_set():
                    return
                try:
                    current = signature(entry['path'])
                    with self.lock:
                        if current != entry['signature']:
                            entry.update(signature=current, changed=time.monotonic(),
                                         ready=False, status='queued', error=None)
                            (entry['path'] / 'work/approval.json').unlink(missing_ok=True)
                            continue
                        if entry['status'] in {'ready', 'error'} and artifacts(entry['path']) != entry['artifacts']:
                            entry.update(status='queued', ready=False, changed=time.monotonic())
                        if entry['status'] != 'queued' or time.monotonic() - entry['changed'] < .4:
                            continue
                        if not entry['operation'].acquire(blocking=False):
                            continue
                        entry.update(status='building', ready=False)
                    try:
                        self.rebuild(entry)
                    finally:
                        entry['operation'].release()
                except Exception as exc:
                    # A bad model must not take down the server or other projects.
                    with self.lock:
                        entry.update(ready=False, status='error', error=str(exc)[-3000:],
                                     artifacts=artifacts(entry['path']))

    def rebuild(self, entry):
        p = entry['path']
        try:
            _, state = snapshot(p)
        except (OSError, ValueError, KeyError, TypeError):
            if not (p / 'model.py').is_file():
                raise ValueError('Rebuild external CAD/Blender geometry with build --manifest PATH, then preview.')
            commands = [['build'], ['preview']]
        else:
            fresh = (p / 'outputs/viewer.html').is_file() and (p / 'outputs/review.png').is_file()
            try:
                fresh = fresh and reviewed_snapshot(p)[1] == state
            except (OSError, ValueError):
                fresh = False
            commands = [] if fresh else [['preview']]
        for command in commands:
            flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
            with self.lock:
                if self.stopping.is_set():
                    return
                child = subprocess.Popen([sys.executable, '-m', 'printlab.cli', *command, str(p)],
                                         cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, encoding='utf-8', errors='replace', **flags)
                self.build_process = child
            try:
                output, _ = child.communicate()
            finally:
                with self.lock:
                    self.build_process = None
            if child.returncode:
                raise ValueError(output.strip()[-3000:] or f'{command[0]} exited {child.returncode}')
        # A change during a long build must not become a ready review.
        if signature(p) != entry['signature']:
            with self.lock:
                entry.update(status='queued', changed=time.monotonic())
            return
        _, state, revision = reviewed_snapshot(p)
        with self.lock:
            entry.update(ready=True, status='ready', error=None, revision=revision, snapshot=state, artifacts=artifacts(p))

    def approve_export(self, slug, revision, format):
        entry = self.projects[slug]
        if not entry['operation'].acquire(blocking=False):
            raise ValueError('Project is busy. Wait for the current operation to finish.')
        try:
            with self.lock:
                if not self.state(slug)['ready'] or entry['revision'] != revision:
                    raise ValueError('Preview changed or is rebuilding. Review the updated model.')
                entry.update(ready=False, status='exporting')
            approve_export(entry['path'], revision, format)
        finally:
            with self.lock:
                if entry['status'] == 'exporting':entry.update(ready=True, status='ready')
            entry['operation'].release()
        return self.state(slug)

    def server_close(self):
        self.stopping.set()
        with self.lock:
            if self.build_process is not None:
                if os.name == 'nt':
                    # Windows venv launchers and CAD tools can have child processes.
                    subprocess.run(['taskkill', '/PID', str(self.build_process.pid), '/T', '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                else:
                    self.build_process.terminate()
        super().server_close()
        if self.watcher.is_alive():
            self.watcher.join(timeout=5)


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Polls are routine; build errors are exposed in project status.

    def send(self, body, content_type='application/json', code=200, download=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if download:self.send_header('Content-Disposition', f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/health':
            with self.server.lock:
                projects = [self.server.state(slug) for slug in self.server.projects]
            self.send(self.server.identity() | {'projects': projects})
            return
        match = re.fullmatch(r'/projects/([a-z0-9]+(?:-[a-z0-9]+)*)/(|viewer.html|review.png|status|motion|exports/[a-z0-9][a-z0-9.-]*)', path)
        if not match or match[1] not in self.server.projects:
            self.send_error(404)
            return
        slug, artifact = match.groups()
        state = self.server.state(slug)
        if artifact == 'status':
            self.send(state)
            return
        if artifact == 'motion':
            with self.server.lock:
                entry = self.server.projects[slug]
                version, result = current_result(entry['path'], entry['snapshot']) if state.get('motion') else (None, None)
                if version is None or version != state['motion']:
                    self.send({'error': 'No motion result for the current preview.'}, code=404)
                    return
            self.send(result | {'version': version, 'revision': state['revision']})
            return
        if artifact.startswith('exports/'):
            try:
                p = self.server.projects[slug]['path']
                _, current, revision = reviewed_snapshot(p)
                receipt = export_receipt(p, current, revision)
                if not state['ready'] or receipt is None:raise ValueError('Review and export the current model first.')
                file = download_file(p, receipt, artifact.removeprefix('exports/'))
                self.send(file.read_bytes(), 'application/octet-stream', download=file.name)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.send({'error': str(exc)}, code=409)
            return
        file = self.server.projects[slug]['path'] / 'outputs' / (artifact or 'viewer.html')
        try:
            body = file.read_bytes()
        except OSError:
            if artifact == 'review.png':
                self.send_error(404)
                return
            body = b'<!doctype html><title>Preparing preview</title><body><p>Preparing model preview.</p></body>'
        if artifact != 'review.png':
            try:
                record = read(self.server.projects[slug]['path'] / 'work/preview-state.json')
                revision = digest(record) if record.get('viewer_sha256') == sha256(body).hexdigest() else None
            except (OSError, ValueError, TypeError):
                revision = None
            body = body.replace(b'</body>', live_script(revision).encode() + b'</body>')
        self.send(body, 'image/png' if artifact == 'review.png' else 'text/html; charset=utf-8')

    def do_POST(self):
        # Prevent browser cross-origin/simple form posts to the local build endpoint.
        origin = self.headers.get('Origin')
        if self.headers.get('Content-Type') != 'application/json' or (
            origin and origin != f'http://127.0.0.1:{self.server.server_port}'
        ):
            self.send_error(403)
            return
        if self.path == '/stop':
            self.send({'stopped': True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        folder_action = re.fullmatch(r'/projects/([a-z0-9]+(?:-[a-z0-9]+)*)/open-outputs', self.path)
        if folder_action:
            if origin != f'http://127.0.0.1:{self.server.server_port}':
                self.send_error(403)
                return
            try:
                slug = folder_action[1]
                if slug not in self.server.projects or not self.server.state(slug).get('approved'):
                    raise ValueError('Review and export the current model first.')
                if os.name != 'nt':
                    raise ValueError('Opening the output folder is supported on Windows only.')
                folder = (self.server.projects[slug]['path'] / 'outputs').resolve()
                if folder.parent != self.server.projects[slug]['path'].resolve() or not folder.is_dir():
                    raise ValueError('Output folder is unavailable.')
                os.startfile(str(folder))
                self.send({'opened': True})
            except (OSError, ValueError, KeyError) as exc:
                self.send({'error': str(exc)}, code=409)
            return
        action = re.fullmatch(r'/projects/([a-z0-9]+(?:-[a-z0-9]+)*)/approve-export', self.path)
        if self.path == '/register' or action:
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    raise ValueError('Invalid request length')
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):raise ValueError('Expected a JSON object.')
                if action:
                    if action[1] not in self.server.projects:raise ValueError('Project is not registered.')
                    self.send(self.server.approve_export(action[1], payload.get('revision'), payload.get('format')))
                else:
                    self.send(self.server.register(payload['project']))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.send({'error': str(exc)}, code=409 if action else 400)
            return
        self.send_error(404)


def request(port, path='/health', data=None):
    req = Request(f'http://127.0.0.1:{port}{path}',
                  data=json.dumps(data).encode() if data is not None else None,
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=3) as response:
        return json.load(response)


def health(port, root):
    result = request(port)
    expected = {'service': 'printlab-dev', 'protocol': 1, 'workspace': str(root.resolve())}
    if not isinstance(result, dict) or any(result.get(k) != v for k, v in expected.items()):
        raise ValueError(f'Port {port} belongs to another service. '
                         'Stop that process explicitly or pass --port, then run dev again.')
    return result


def dev(path=None, port=8766, *, status=False, stop=False, root=REPO):
    root = Path(root).resolve()
    if not 1 <= port <= 65535:
        raise ValueError('Port must be between 1 and 65535.')
    slug = None
    if path is not None:
        p = project(path)
        slug = p.name
        if project_path(root, slug) != p:
            raise ValueError('Dev projects must be inside this workspace projects folder.')
    if not (status or stop) and slug is None:
        raise ValueError('Use dev projects/<slug>, dev --status, or dev --stop.')
    try:
        result = health(port, root)
    except URLError as exc:
        if not isinstance(exc.reason, ConnectionRefusedError):
            raise ValueError(f'Cannot check preview port {port}: {exc}') from exc
        if status or stop:
            return {'running': False, 'port': port}
        runtime = root / '.runtime'
        runtime.mkdir(exist_ok=True)
        options = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
        with (runtime / 'dev.log').open('a', encoding='utf-8') as log:
            subprocess.Popen([sys.executable, '-m', 'printlab.preview_server', '--port', str(port)],
                             cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options)
        deadline = time.monotonic() + 10
        while True:
            try:
                result = health(port, root)
                break
            except URLError:
                if time.monotonic() >= deadline:
                    raise ValueError(f'Preview server did not start. See {runtime / "dev.log"}.')
                time.sleep(.2)
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f'Port {port} is not a compatible preview server: {exc}') from exc
    if stop:
        request(port, '/stop', {})
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                request(port)
            except (URLError, OSError):
                return {'stopped': True, 'port': port}
            time.sleep(.1)
        raise ValueError('Server is still stopping. Run dev --status before restarting.')
    if status:
        if slug:
            matches = [s for s in result['projects'] if s['project'] == slug]
            return matches[0] if matches else {'registered': False, 'project': slug}
        return {'running': True, 'port': port, 'projects': result['projects']}
    request(port, '/register', {'project': slug})
    deadline = time.monotonic() + 30
    while True:
        result = request(port, f'/projects/{slug}/status')
        if result['status'] in {'ready', 'error'} or time.monotonic() >= deadline:
            break
        time.sleep(.2)
    if result['ready']:
        with urlopen(result['url'], timeout=3) as response:
            body = response.read()
        original = (p / 'outputs/viewer.html').read_bytes()
        if reviewed_snapshot(p)[2] != result['revision'] or original.replace(
            b'</body>', live_script(result['revision']).encode() + b'</body>'
        ) != body:
            raise ValueError('Preview changed during readiness check. Run dev again.')
        result['next'] = 'Open the URL and inspect the model. Changes rebuild automatically.'
    elif result['status'] == 'error':
        result['next'] = 'Fix the reported build error; the watcher retries after source changes.'
    else:
        result['next'] = 'Build still running. Use dev --status to check readiness.'
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    with PreviewServer(REPO, args.port) as server:
        server.watcher.start()
        try:
            server.serve_forever(poll_interval=.2)
        except KeyboardInterrupt:
            pass
