"""Run project-owned motion checks and publish results for a built snapshot."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

import numpy as np

from .geometry import snapshot, viewer, write


def validate_cases(cases, part_names):
    if not isinstance(cases, list) or not cases:
        raise ValueError('The motion checker must return a nonempty list of cases.')
    for case in cases:
        for key in ('label', 'driver', 'unit'):
            if not isinstance(case[key], str) or not case[key].strip():
                raise ValueError(f'Motion case {key} must be nonempty text.')
        poses, checks = case['poses'], case['checks']
        if not isinstance(poses, list) or len(poses) < 2:
            raise ValueError('Each motion case needs at least two checked poses.')
        previous = float('-inf')
        for pose in poses:
            value, = viewer.vector([pose['input']], 'Motion input', size=1)
            if value <= previous:
                raise ValueError('Checked input values must increase strictly within a case.')
            previous = value
            transforms = pose['parts']
            if not isinstance(transforms, dict) or not transforms.keys() <= part_names:
                raise ValueError('Motion poses must map assembly part names to rigid transforms.')
            for transform in transforms.values():
                matrix = np.array(viewer.vector(transform, 'Motion transform', size=12)).reshape(3, 4)
                rotation = matrix[:, :3]
                if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0) or not np.isclose(
                    np.linalg.det(rotation), 1.0, atol=1e-6, rtol=0
                ):
                    raise ValueError('Motion transforms must contain proper rotations.')
        if not isinstance(checks, list) or not checks:
            raise ValueError('Each motion case needs at least one check result.')
        for check in checks:
            if type(check['passed']) is not bool or any(not isinstance(check[key], str) for key in ('label', 'detail')):
                raise ValueError('Motion checks need a boolean passed value, label, and detail text.')
            if 'sample' in check and (type(check['sample']) is not int or not 0 <= check['sample'] < len(poses)):
                raise ValueError('Motion check sample must index a checked pose.')


def run(p):
    checker = p / 'mechanism.py'
    if not checker.is_file():
        raise ValueError('This project needs a mechanism.py checker. Use the 3d-print-motion skill to author one.')
    assembly, state = snapshot(p)
    part_names = {part['name'] for part in assembly['parts']}
    check = runpy.run_path(str(checker)).get('check')
    if not callable(check):
        raise ValueError('mechanism.py must define check(assembly).')
    cases = check(assembly)
    validate_cases(cases, part_names)
    passed = all(check['passed'] for case in cases for check in case['checks'])
    path = p / 'work/motion.json'
    with TemporaryDirectory(prefix='motion-', dir=path.parent) as folder:
        candidate = Path(folder) / path.name
        write(candidate, {'schema': 1, 'state': state, 'passed': passed, 'cases': cases})
        if snapshot(p)[1] != state:
            raise ValueError('Assembly changed during the motion check. Run it again on the updated build.')
        candidate.replace(path)
    return {'report': str(path), 'passed': passed, 'cases': [
        {'label': case['label'], 'samples': len(case['poses']), 'checks': case['checks']} for case in cases
    ]}


@lru_cache(maxsize=8)
def _read_result(path, signature):
    body = path.read_bytes()
    result = json.loads(body)
    if not isinstance(result, dict) or result.get('schema') != 1 or not isinstance(result.get('cases'), list):
        return None, None
    return sha256(body).hexdigest(), result


def current_result(p, state):
    path = p / 'work/motion.json'
    try:
        stat = path.stat()
        version, result = _read_result(path, (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
        if result is not None and result.get('state') == state:
            return version, result
    except (OSError, ValueError):
        pass
    return None, None
