"""Starts the card as `python -I run.py [options]`. Isolated mode (-I) ignores PYTHON* variables and the user's
site-packages, but it also leaves this folder off sys.path, so `python -I -m ai_usage_card` cannot find the package:
this file puts its own folder there first."""
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
runpy.run_module("ai_usage_card", run_name="__main__", alter_sys=True)
