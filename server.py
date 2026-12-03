"""Loopback interface with bounded background jobs and observable progress."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
import uuid

from lab import Harness, load, parse_time

PORT = int(os.environ.get('LAB_PORT', '8765'))
ROOT = Path(__file__).parent
JOBS = {}
JOB_LOCK = threading.Lock()


def start_job(request, mode):
    with JOB_LOCK:
        if any(job['state'] == 'running' for job in JOBS.values()):
            raise RuntimeError('An investigation is already running. Wait for it to finish.')
        # Completed jobs are retained only for this server session, with a bounded count.
        while len(JOBS) >= 20:
            del JOBS[next(iter(JOBS))]
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {'state': 'running', 'stage': 'sources',
                        'message': 'Checking eligible documents', 'started': time.monotonic()}

    def progress(update):
        with JOB_LOCK:
            JOBS[job_id].update(update)

    def work():
        try:
            report = Harness(request, progress=progress).run(mode)
            with JOB_LOCK:
                JOBS[job_id].update(state='done', stage='done', result=report)
        except Exception:
            with JOB_LOCK:
                JOBS[job_id].update(state='failed', message=(
                    'The investigation could not start. Check the assessment date and model '
                    'configuration, or use the offline preview.'))

    threading.Thread(target=work, daemon=True).start()
    return job_id


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind='application/json'):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get('Host') in ('127.0.0.1:' + str(PORT), 'localhost:' + str(PORT))

    def do_GET(self):
        if not self.valid_host():
            return self.send(403, {'error': 'Loopback access only'})
        assets = {'/': ('web/index.html', 'text/html'),
                  '/app.js': ('web/app.js', 'text/javascript'),
                  '/style.css': ('web/style.css', 'text/css')}
        if self.path in assets:
            path, kind = assets[self.path]
            return self.send(200, (ROOT / path).read_text(), kind)
        reports = {'/pilot': ('pilot_report.html', 'text/html'),
                   '/api/pilot': ('pilot_summary.json', 'application/json')}
        if self.path in reports:
            path, kind = reports[self.path]
            file = ROOT / 'reports' / path
            return self.send(200, file.read_text(), kind) if file.exists() else self.send(404, {'error': 'Report unavailable'})
        if self.path == '/api/cases':
            return self.send(200, load('cases.json'))
        if self.path == '/api/config':
            return self.send(200, {'configured': bool(os.environ.get('LLM_BASE_URL') and os.environ.get('LLM_MODEL')),
                                   'model': os.environ.get('LLM_MODEL', '')})
        if self.path.startswith('/api/jobs/'):
            with JOB_LOCK:
                job = dict(JOBS.get(self.path.split('/')[-1], {}))
            if not job:
                return self.send(404, {'error': 'Investigation no longer available. Start a new run.'})
            job['elapsed_seconds'] = round(time.monotonic() - job.pop('started'), 1)
            return self.send(200, job)
        self.send(404, {'error': 'Not found'})

    def do_POST(self):
        if not self.valid_host():
            return self.send(403, {'error': 'Loopback access only'})
        origin = self.headers.get('Origin')
        if origin and origin not in ('http://127.0.0.1:' + str(PORT), 'http://localhost:' + str(PORT)):
            return self.send(403, {'error': 'Origin rejected'})
        if self.path not in ('/api/run', '/api/jobs'):
            return self.send(404, {'error': 'Not found'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 10000:
                raise ValueError('The request is too large or empty.')
            if not self.headers.get('Content-Type', '').startswith('application/json'):
                raise ValueError('Send the request as JSON.')
            data = json.loads(self.rfile.read(length))
            request = data['request']
            for name in ('event', 'ticker', 'assessment_time'):
                if not isinstance(request.get(name), str) or not 0 < len(request[name]) <= 4000:
                    raise ValueError('Please complete the ' + name.replace('_', ' ') + ' field.')
            try:
                parse_time(request['assessment_time'])
            except ValueError:
                raise ValueError('Choose a valid assessment date, time and time zone.')
            if 'live_sources' in request and not isinstance(request['live_sources'], bool):
                raise ValueError('Source retrieval must be on or off.')
            mode = data.get('mode', 'preview')
            if mode not in ('preview', 'single', 'multi'):
                raise ValueError('Select a valid analysis method.')
            if mode != 'preview' and not (os.environ.get('LLM_BASE_URL') and os.environ.get('LLM_MODEL')):
                raise ValueError('Model connection is unavailable. Select the offline preview in Advanced settings.')
            if self.path == '/api/jobs':
                return self.send(202, {'job_id': start_job(request, mode)})
            self.send(200, Harness(request).run(mode))
        except (ValueError, KeyError, TypeError) as error:
            message = str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else 'Complete the event, ticker and assessment time, then try again.'
            self.send(400, {'error': message})
        except RuntimeError as error:
            self.send(409, {'error': str(error)})
        except Exception:
            self.send(500, {'error': 'The investigation could not finish. Try the offline preview or check the local model configuration.'})

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    print('Open http://127.0.0.1:%s — press Ctrl+C to stop' % PORT, flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
