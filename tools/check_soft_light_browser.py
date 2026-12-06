"""Run the approved design flows against a synthetic DB, never the live server."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

root=Path(__file__).resolve().parent
artifacts=Path(tempfile.mkdtemp(prefix='nv-soft-browser-'))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
env={**os.environ,'NV_PREVIEW_PORT':str(port),'NV_SOFT_URL':url,'NV_SOFT_ARTIFACTS':str(artifacts),
     'NUVA_ARTIFACT_DIR':str(artifacts/'nuva')}
with (artifacts/'server.log').open('wb') as log:
    server=subprocess.Popen([sys.executable,str(root/'_experience_fixture.py')],env=env,stdout=log,stderr=log)
    try:
        for _ in range(60):
            if server.poll() is not None:raise RuntimeError(f'Test server stopped; see {artifacts}')
            try:urllib.request.urlopen(url+'/healthz',timeout=1).close();break
            except OSError:time.sleep(.5)
        else:raise RuntimeError('Test server did not start')
        subprocess.run([sys.executable,str(root/'_soft_light_scenarios.py')],env=env,check=True,timeout=120)
        print(f'Browser checks OK. Screenshots: {artifacts}')
    finally:
        server.terminate()
        try:server.wait(timeout=5)
        except subprocess.TimeoutExpired:server.kill();server.wait()
