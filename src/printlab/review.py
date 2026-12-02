"""Bind viewer consent and downloadable exports to the inspected snapshot."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .geometry import digest, read, snapshot, validate, write


def reviewed_snapshot(p):
    data, state = snapshot(p)
    record = read(p / 'work/preview-state.json')
    if record.get('state') != state or record.get('viewer_sha256') != sha256(
        (p / 'outputs/viewer.html').read_bytes()
    ).hexdigest():
        raise ValueError('Preview is outdated. Regenerate it and review the updated model.')
    return data, state, digest(record)


def export_receipt(p, state, revision):
    try:
        receipt = read(p / 'work/export.json')
        if read(p / 'work/approval.json') == state and receipt['state'] == state and receipt['revision'] == revision:
            return receipt
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def download_file(p, receipt, name):
    row = next((f for f in receipt['files'] if f['name'] == name), None)
    file = p / 'outputs' / name
    if row is None or file.resolve().parent != (p / 'outputs').resolve():
        raise ValueError('Export file is unavailable.')
    if sha256(file.read_bytes()).hexdigest() != row['sha256']:
        raise ValueError('Export file changed. Export the approved model again.')
    return file


def approve_export(p, revision, format):
    if format not in {'stl', '3mf'}:
        raise ValueError('Choose STL or 3MF.')
    data, state, current = reviewed_snapshot(p)
    if not revision or revision != current:
        raise ValueError('Model changed. Review the updated preview before approving.')
    report = validate(data)
    if not report['ok']:
        raise ValueError('; '.join(report['errors']))
    from .exporting import export_stl, export_3mf, plate_paths
    previous = export_receipt(p, state, revision)
    named_currently = False
    if previous and previous['format'] == format:
        names = {row['name'] for row in previous['files']}
        if format == '3mf':
            named_currently = names == {path.name for _, path in plate_paths(data, p.name + '.3mf')}
        else:
            named_currently = all(name.startswith(p.name + '-') for name in names)
    if previous and previous['format'] == format and named_currently:
        try:
            for row in previous['files']:download_file(p, previous, row['name'])
            return previous
        except (OSError, ValueError):
            pass
    # This function is called only for the user's explicit approval action.
    write(p / 'work/approval.json', state)
    with TemporaryDirectory(prefix='export-', dir=p / 'work') as folder:
        folder = Path(folder)
        rows = export_stl(data, folder, p.name) if format == 'stl' else export_3mf(data, folder / (p.name + '.3mf'))
        if reviewed_snapshot(p)[1:] != (state, revision):
            raise ValueError('Model changed during export. Review the updated preview.')
        files = []
        for row in rows:
            file = Path(row['file'])
            files.append({k: v for k, v in row.items() if k != 'file'} | {
                'name': file.name, 'sha256': sha256(file.read_bytes()).hexdigest(),
            })
            file.replace(p / 'outputs' / file.name)
    receipt = {'state': state, 'revision': revision, 'format': format, 'files': files, 'via': 'viewer'}
    write(p / 'work/export.json', receipt)
    return receipt
