import hashlib
import fcntl
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import site004_release as release
from site004_ssh_guard import select_operation


class Site004Tests(unittest.TestCase):
    def setUp(self):
        self.context = tempfile.TemporaryDirectory()
        self.addCleanup(self.context.cleanup)
        self.home = Path(self.context.name)
        self.root = self.home / 'root'
        self.root.mkdir()
        self.file = self.root / 'index.html'
        self.original = (b'<html><main><a href="mailto:Angarlp@yandex.ru">Contact</a>'
                         b'<p>Angarlp@yandex.ru</p></main>'
                         b'<form action="/api/lead.php"><input value="recipient-unchanged"></form>'
                         b'<script>var recipient="internal@example.com";</script></html>')
        self.file.write_bytes(self.original)
        self.backup = self.home / 'backup'
        self.manifest = self.home / 'manifest.json'
        data = {
            'domain': 'смартангар.рф', 'root': str(self.root),
            'files': [{
                'path': 'index.html', 'sha256': hashlib.sha256(self.original).hexdigest(),
                'edits': [{'before': 'mailto:Angarlp@yandex.ru'},
                          {'before': '<p>Angarlp@yandex.ru</p>'}],
            }],
        }
        self.manifest.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def run_operation(self, action):
        return release.execute(action, self.root, self.manifest, self.backup)

    def test_inventory_only_reports_matching_files(self):
        result = self.run_operation('inventory')
        self.assertEqual(result['files'][0]['current_email_count'], 2)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_prepare_publish_rollback_preserves_forms(self):
        self.assertEqual(self.run_operation('prepare')['prepared'], 1)
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertEqual(self.run_operation('publish')['updated'], 1)
        updated = self.file.read_bytes()
        self.assertEqual(updated.count(b'smartangar@yandex.ru'), 2)
        self.assertNotIn(b'Angarlp@yandex.ru', updated)
        self.assertIn(b'<form action="/api/lead.php"><input value="recipient-unchanged"></form>', updated)
        self.assertEqual(self.run_operation('rollback')['updated'], 1)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_script_email_replacement_refused(self):
        with self.assertRaises(ValueError):
            release.apply_exact_edits(b'<script>const email="Angarlp@yandex.ru"</script>',
                                     [{'before': 'Angarlp@yandex.ru'}])

    def test_unclosed_form_email_replacement_refused(self):
        with self.assertRaises(ValueError):
            release.apply_exact_edits(b'<form><p>Angarlp@yandex.ru</p>',
                                     [{'before': 'Angarlp@yandex.ru'}])

    def test_email_in_non_mailto_attribute_refused(self):
        with self.assertRaises(ValueError):
            release.apply_exact_edits(b'<input value="Angarlp@yandex.ru">',
                                     [{'before': 'Angarlp@yandex.ru'}])

    def test_form_email_replacement_refused(self):
        with self.assertRaises(ValueError):
            release.apply_exact_edits(b'<form><input value="Angarlp@yandex.ru"></form>',
                                     [{'before': 'Angarlp@yandex.ru'}])

    def test_changed_manifest_rejected(self):
        self.run_operation('prepare')
        obj = json.loads(self.manifest.read_text())
        obj['files'][0]['edits'].pop()
        self.manifest.write_text(json.dumps(obj), encoding='utf-8')
        with self.assertRaises(ValueError):
            self.run_operation('publish')
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_changed_file_rejected(self):
        self.run_operation('prepare')
        self.file.write_bytes(self.original + b'changed')
        with self.assertRaises(ValueError):
            self.run_operation('publish')

    def test_symlink_rejected(self):
        symlink = self.root / 'alias.html'
        symlink.symlink_to('index.html')
        with self.assertRaises(ValueError):
            release.inspect_path(self.root, 'alias.html')

    def test_other_domain_rejected(self):
        obj = json.loads(self.manifest.read_text())
        obj['domain'] = 'смарт-ангар.рф'
        self.manifest.write_text(json.dumps(obj), encoding='utf-8')
        with self.assertRaises(ValueError):
            self.run_operation('prepare')

    def test_lock_contention_refuses_prepare_without_changes(self):
        lock = self.home / 'backup.lock'
        with lock.open('xb') as handle:
            lock.chmod(0o600)
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.run_operation('prepare')
            self.assertFalse(self.backup.exists())
            self.assertEqual(self.file.read_bytes(), self.original)
        self.assertEqual(self.run_operation('prepare')['prepared'], 1)

    def test_backup_cannot_be_overwritten(self):
        self.run_operation('prepare')
        with self.assertRaises(FileExistsError):
            self.run_operation('prepare')

    def test_probe_publish_read_and_remove_leaves_site_unchanged(self):
        config = {'nonce': '1' * 32, 'expires_at': int(time.time()) + 600}
        written = release.probe_operation('probe-write', self.root, config)
        path = self.root / written['path']
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), written['sha256'])
        self.assertEqual(path.stat().st_mode & 0o777, 0o644)
        self.assertEqual(release.probe_operation('probe-read', self.root, config)['sha256'],
                         written['sha256'])
        with self.assertRaises(FileExistsError):
            release.probe_operation('probe-write', self.root, config)
        release.probe_operation('probe-remove', self.root, config)
        self.assertEqual(list(self.root.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_probe_http_status_and_body_hash(self):
        config = {'nonce': '4' * 32, 'expires_at': int(time.time()) + 600}
        handler = partial(SimpleHTTPRequestHandler, directory=self.root)
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as http:
            worker = threading.Thread(target=http.serve_forever)
            worker.start()
            try:
                url = f'http://127.0.0.1:{http.server_port}/sam29-deploy-probe-{config["nonce"]}.html'
                client = build_opener(ProxyHandler({}))
                with self.assertRaises(HTTPError) as absent:
                    client.open(url, timeout=3)
                self.assertEqual(absent.exception.code, 404)
                absent.exception.close()
                receipt = release.probe_operation('probe-write', self.root, config)
                with client.open(url, timeout=3) as published:
                    self.assertEqual(published.status, 200)
                    self.assertEqual(hashlib.sha256(published.read()).hexdigest(), receipt['sha256'])
                release.probe_operation('probe-remove', self.root, config)
                with self.assertRaises(HTTPError) as removed:
                    client.open(url, timeout=3)
                self.assertEqual(removed.exception.code, 404)
                removed.exception.close()
            finally:
                http.shutdown()
                worker.join()

    def test_probe_refuses_symlink_and_unexpected_file(self):
        config = {'nonce': '2' * 32, 'expires_at': int(time.time()) + 600}
        path = self.root / ('sam29-deploy-probe-' + config['nonce'] + '.html')
        path.symlink_to(self.file)
        for operation in ('probe-write', 'probe-read', 'probe-remove'):
            with self.assertRaises(OSError):
                release.probe_operation(operation, self.root, config)
        path.unlink()
        path.write_bytes(b'other content')
        for operation in ('probe-read', 'probe-remove'):
            with self.assertRaises(ValueError):
                release.probe_operation(operation, self.root, config)
        self.assertEqual(path.read_bytes(), b'other content')
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_probe_refuses_expired_window_and_path_like_nonce(self):
        for config in ({'nonce': '3' * 32, 'expires_at': 1},
                       {'nonce': '../index', 'expires_at': int(time.time()) + 600}):
            with self.assertRaises(ValueError):
                release.probe_operation('probe-write', self.root, config)
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_guard_roles_allow_only_their_exact_commands(self):
        roles = {'probe': ('probe-write', 'probe-read', 'probe-remove'),
                 'prepare': ('inventory', 'prepare'), 'publish': ('publish', 'rollback')}
        for owner, operations in roles.items():
            for operation in operations:
                command = f'site004-{operation}'
                self.assertEqual(select_operation(owner, command), operation)
                for role in roles.keys() - {owner}:
                    with self.assertRaises(ValueError):
                        select_operation(role, command)
                with self.assertRaises(ValueError):
                    select_operation(owner, command + ' argument')
        for role in roles:
            for command in ('', 'sh', 'site004-probe-write; id'):
                with self.assertRaises(ValueError):
                    select_operation(role, command)


if __name__ == '__main__':
    unittest.main()
