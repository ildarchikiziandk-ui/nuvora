import shutil
import subprocess
from pathlib import Path
import pytest


def test_event_script_keeps_server_fixes_and_motion_policy():
    node=shutil.which('node')
    if not node:pytest.skip('Node is needed for browser-script regression checks')
    root=Path(__file__).parents[1]
    result=subprocess.run([node,str(root/'tests/event_script_runtime.cjs'),str(root/'static/packs/v3/events.js')],
                          capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr
