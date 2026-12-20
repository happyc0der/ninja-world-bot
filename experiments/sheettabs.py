"""Contact sheet of every tab screenshot of one window: sheettabs.py NAME [OUT]"""
import glob
import os
import subprocess
import sys

name = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else f"shots/tabs-{name}.png"
files = sorted(glob.glob(f"shots/map/{name}/tab-*.png"))
subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "sheet.py"), out, *files,
                "--crop", "100,20,1160,640", "--scale", "0.45", "--cols", "3"], check=True)
