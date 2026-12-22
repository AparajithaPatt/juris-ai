"""Read the texts out of a LangChain FAISS index.pkl WITHOUT running any code from it.
Every class the pickle names is replaced with an inert stub that just records its data."""
import io
import json
import pickle
import sys


class Stub:
    def __init__(self, *a, **kw):
        self.args, self.kw, self.state = a, kw, None

    def __setstate__(self, state):
        self.state = state

    @classmethod
    def __reduce_new__(cls, *a):
        return cls()


SEEN = set()


class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        SEEN.add(f"{module}.{name}")
        if module == "builtins" and name in ("dict", "list", "set", "tuple", "str", "int", "float", "object"):
            return getattr(__import__("builtins"), name)
        if module == "copyreg" and name == "_reconstructor":
            return lambda cls, base, state: cls()
        return type(name, (Stub,), {})


def plain(o, depth=0):
    if depth > 12:
        return "..."
    if isinstance(o, Stub):
        return {"__class__": type(o).__name__, "args": plain(getattr(o, "args", ()), depth + 1),
                "kw": plain(getattr(o, "kw", {}), depth + 1), "state": plain(getattr(o, "state", None), depth + 1)}
    if isinstance(o, dict):
        return {str(k): plain(v, depth + 1) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [plain(v, depth + 1) for v in o]
    return o


data = SafeUnpickler(io.BytesIO(open(sys.argv[1], "rb").read())).load()
print("classes referenced:", sorted(SEEN), file=sys.stderr)
json.dump(plain(data), open(sys.argv[2], "w"), indent=1, default=str)
