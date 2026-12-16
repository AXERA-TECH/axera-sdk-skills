import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

renderer, installer = load('render'), load('install')

class FrameworkTests(unittest.TestCase):
    def test_routing_and_invalid_inputs(self):
        for platform in ('m57', 'ax637'):
            for task in ('analyze', 'implement', 'validate'):
                result = renderer.normalize({'platform': platform, 'task': task})
                self.assertEqual(result['status'], 'needs_evidence')
                self.assertTrue((ROOT / result['platform_reference']).is_file())
                self.assertEqual(result['evidence'], [])
                self.assertEqual(result['verification'], [])
        for request in (None, {}, {'platform': 'other'}, {'platform': ['m57'], 'task': {}},
                        {'platform': 'm57', 'task': 'analyze', 'board': ''},
                        {'platform': 'm57', 'task': 'analyze', 'extra': True}):
            self.assertEqual(renderer.normalize(request)['status'], 'incomplete')

    def test_render_literal_data_and_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'request.json'
            value = '$(touch PWNED) `echo hello` $platform'
            source.write_text(json.dumps({'platform': 'ax637', 'task': 'analyze', 'symptom': value}))
            renderer.render(source, root / 'out')
            self.assertIn(value, (root / 'out/analysis.md').read_text())
            before = (root / 'out/result.json').read_bytes()
            with self.assertRaises(ValueError):
                renderer.render(source, root / 'out')
            self.assertEqual((root / 'out/result.json').read_bytes(), before)
            self.assertFalse((root / 'PWNED').exists())

    def test_incomplete_and_bad_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'request.json'
            source.write_text('{"task": "analyze"}')
            renderer.render(source, root / 'out')
            self.assertFalse((root / 'out/analysis.md').exists())
            source.write_text('{')
            with self.assertRaises(ValueError):
                renderer.render(source, root / 'bad')
            self.assertFalse((root / 'bad').exists())

    def test_bundle_boundary_and_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            destination = installer.install(root / 'bundle')
            manifest = json.loads((root / 'bundle/manifest.json').read_text())
            self.assertEqual(manifest['skill'], 'sdk-bsp-sleep-wakeup')
            installed = {str(path.relative_to(destination)) for path in destination.rglob('*') if path.is_file()}
            self.assertEqual(installed, {item['path'] for item in manifest['files']})
            for reference in ('linux-sample.md', 'rtthread-wakeup.md', 'rtthread-sleep-status.md'):
                self.assertIn('references/platforms/ax637/' + reference, installed)
            for reference in ('qnx.md', 'qnx-force-sleep.md', 'qnx-dispatch-order.md'):
                self.assertIn('references/platforms/m57/' + reference, installed)
            for item in manifest['files']:
                path = destination / item['path']
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item['sha256'])
                self.assertNotIn(Path(item['path']).parts[0], ('tests', 'evals', 'ci'))
                self.assertFalse(path.is_symlink())
            spec = importlib.util.spec_from_file_location('installed_render', destination / 'scripts/render.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            source = root / 'request.json'
            source.write_text('{"platform": "m57", "task": "analyze"}')
            self.assertEqual(module.render(source, root / 'out')['status'], 'needs_evidence')
            with self.assertRaises(ValueError):
                installer.install(root / 'bundle')

    def test_document_links(self):
        paths = list(ROOT.glob('*.md')) + list((ROOT / 'references').rglob('*.md'))
        for path in paths:
            for target in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if '://' not in target:
                    self.assertTrue((path.parent / target.split('#')[0]).exists(), f'{path}: {target}')

if __name__ == '__main__':
    unittest.main()
