"""Run actual restricted age-review flows against a synthetic localhost app.

Requires Playwright and its Chromium: playwright install chromium
The server always creates a temporary database; the production DB is not opened.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

root=Path(__file__).resolve().parent
artifacts=Path(tempfile.mkdtemp(prefix='nv-nuva-workshop-browser-'))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
env={**os.environ,'NV_PREVIEW_PORT':str(port),'NV_FORMS_TEST_URL':url,'NV_FORMS_ARTIFACTS':str(artifacts),'NUVA_ARTIFACT_DIR':str(artifacts/'files')}
with (artifacts/'server.log').open('wb') as log:
    server=subprocess.Popen([sys.executable,str(root/'_experience_fixture.py')],env=env,stdout=log,stderr=log)
    try:
        for _ in range(40):
            if server.poll() is not None:raise RuntimeError(f'Test server stopped; see {artifacts}')
            try:
                urllib.request.urlopen(url+'/healthz',timeout=1).close();break
            except OSError:time.sleep(.5)
        else:raise RuntimeError('Test server did not start')
        for script in ('_nuva_workshop_scenarios.py',):
            subprocess.run([sys.executable,str(root/script)],env=env,check=True,timeout=120)
        print(f'Browser checks OK. Screenshots: {artifacts}')
    finally:
        server.terminate()
        try:server.wait(timeout=10)
        except subprocess.TimeoutExpired:server.kill();server.wait()
