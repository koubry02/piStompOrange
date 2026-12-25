"""Loads the pedal's pso-sysupdate (a script without .py) as a module, for the tests."""
import importlib.machinery
import importlib.util
import os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.path.join(REPO, "userpatches/overlay/rootfs/usr/local/sbin/pso-sysupdate")


def load_sysupdate(path=PATH, name="pso_sysupdate"):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod
