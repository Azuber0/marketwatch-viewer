"""Load fresh renderer modules when Community Cloud updates a running app."""
import sys
from hashlib import sha256
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location


def renderer_revision(directory):
    digest = sha256()
    for path in sorted(directory.glob("*.py")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def load_renderer(directory, revision):
    # A distinct package keeps Python's existing imports valid for sessions on the
    # previous revision while new sessions import the code published on disk.
    name = "_marketwatch_viewer_" + revision
    if name not in sys.modules:
        spec = spec_from_file_location(name, directory / "__init__.py")
        package = module_from_spec(spec)
        sys.modules[name] = package
        try:
            spec.loader.exec_module(package)
        except Exception:
            sys.modules.pop(name, None)
            raise
    return import_module(f"{name}.viewer_navigation")
