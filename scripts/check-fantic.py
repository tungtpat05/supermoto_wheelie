"""Run in Blender on the assembly saved by scripts/rig-fantic.py."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_rig import verify_scene

verify_scene("Fantic XXF 450")
