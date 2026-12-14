import importlib.util
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "bin/selftest.py"
spec = importlib.util.spec_from_file_location("fresh", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
FreshAgent = module.FreshAgent
