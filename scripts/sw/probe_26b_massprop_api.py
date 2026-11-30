"""SolidWorks probe 26b (11-29): which members do the mass property interfaces have (an accuracy setting?).
The live object gives no type info (late binding), so the signatures are read from sldworks.tlb next to the
SolidWorks executable (as constants.read_typelib_enums reads swconst.tlb). No document is opened."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import session  # noqa: E402


def main():
    import pythoncom
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tlb = pythoncom.LoadTypeLib(str(Path(sw.GetExecutablePath()) / "sldworks.tlb"))
    for i in range(tlb.GetTypeInfoCount()):
        name = tlb.GetDocumentation(i)[0]
        if name not in ("IMassProperty", "IMassProperty2", "IModelDocExtension"):
            continue
        ti = tlb.GetTypeInfo(i)
        attr = ti.GetTypeAttr()
        out = set()
        for k in range(attr.cFuncs):
            fd = ti.GetFuncDesc(k)
            names = ti.GetNames(fd.memid)
            kind = {1: "method", 2: "get", 4: "put", 8: "putref"}.get(fd.invkind, str(fd.invkind))
            out.add(f"{kind} {names[0]}({', '.join(names[1:])})")
        keys = ("accur", "volume", "override", "massprop")
        print(name, attr.cFuncs, "functions")
        for m in sorted(out):
            if any(key in m.lower() for key in keys):
                print("  ", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
