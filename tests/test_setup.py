import subprocess
import sys

CHECK = """
import sys
import core, core.chat, core.upload, core.pipeline, core.search
bad = {"fastapi", "starlette", "api"} & set(sys.modules)
assert not bad, bad
"""


def test_core_imports_without_a_web_framework():
    # A fresh process, so modules other tests imported don't count.
    subprocess.run([sys.executable, "-c", CHECK], check=True)
