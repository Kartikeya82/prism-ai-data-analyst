from pathlib import Path

from benchmarks.studio_linked import make

for name, path in make(Path(__file__).parent).items():
    print(path, path.stat().st_size // 1024, "KB")
