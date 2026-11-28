"""Load madmom model pickles as plain data, without executing any madmom code.

Normal pickle loading imports and calls whatever classes the file names, so
it can run arbitrary code. This loader only allows the numpy functions needed
to rebuild arrays. Every madmom class is replaced by an inert `Obj` that just
records its class name and attributes.
"""
import pickle

import numpy as np

_NUMPY_ALLOWED = {
    ("numpy.core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "_reconstruct"),
    ("numpy.core.multiarray", "scalar"),
    ("numpy._core.multiarray", "scalar"),
    ("numpy", "ndarray"),
    ("numpy", "dtype"),
}


class Obj:
    """Placeholder for a madmom object: class name + attribute dict."""

    def __init__(self, *args, **kwargs):
        self._args = args

    def __setstate__(self, state):
        if isinstance(state, tuple) and len(state) == 2:
            state = {**(state[0] or {}), **(state[1] or {})}
        self.__dict__.update(state)

    def __repr__(self):
        keys = [k for k in self.__dict__ if not k.startswith("_")]
        return f"<{self._cls} {keys}>"


def _make_class(module, name):
    return type(name, (Obj,), {"_cls": f"{module}.{name}"})


class _SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in _NUMPY_ALLOWED:
            mod = __import__(module, fromlist=[name])
            return getattr(mod, name)
        if module.startswith("madmom."):
            return _make_class(module, name)
        if module == "copy_reg" and name == "_reconstructor":
            return _reconstructor
        if module == "__builtin__" and name == "object":
            return object
        if module in ("builtins", "__builtin__") and name in ("object", "list", "tuple", "dict"):
            return {"object": object, "list": list, "tuple": tuple, "dict": dict}[name]
        raise pickle.UnpicklingError(f"blocked: {module}.{name}")


def _reconstructor(cls, base, state):
    obj = cls.__new__(cls)
    return obj


def load(path):
    with open(path, "rb") as f:
        return _SafeUnpickler(f, encoding="latin1").load()


def describe(obj, indent=0):
    pad = "  " * indent
    if isinstance(obj, np.ndarray):
        return f"{pad}ndarray{obj.shape} {obj.dtype}"
    if isinstance(obj, (list, tuple)):
        return "\n".join(describe(o, indent) for o in obj)
    if isinstance(obj, Obj):
        lines = [f"{pad}{obj._cls}"]
        for k, v in obj.__dict__.items():
            if k.startswith("_"):
                continue
            if isinstance(v, (np.ndarray, Obj, list, tuple)):
                lines.append(f"{pad}  .{k}:")
                lines.append(describe(v, indent + 2))
            else:
                lines.append(f"{pad}  .{k} = {v!r}")
        return "\n".join(lines)
    return f"{pad}{obj!r}"
