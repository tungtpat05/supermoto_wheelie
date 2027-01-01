"""Run in Blender on the assembly saved by scripts/rig-ktm-f.py."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_rig import verify_fork_travel, verify_scene

verify_scene("KTM EXC-F 450 V3")
verify_fork_travel("KTM EXC-F 450 V3", 0.5551)
