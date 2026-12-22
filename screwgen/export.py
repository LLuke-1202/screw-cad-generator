"""STEP export (AP214, mm, named product) and the pre-export checks."""
import os
import tempfile
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from .gap import measured_gap
from . import occ as O
from OCP.STEPControl import STEPControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFApp import XCAFApp_Application
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDataStd import TDataStd_Name
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.Interface import Interface_Static
from OCP.IFSelect import IFSelect_RetDone

TOL_TARGET = 1e-6   # mm, LL target for edge / vertex gaps
TOL_LIMIT = 1e-5    # mm, hard limit: above this the file is not written


def free_edge_count(shape):
    fb = ShapeAnalysis_FreeBounds(shape, 1e-6, False, False)
    n = 0
    for w in (fb.GetClosedWires(), fb.GetOpenWires()):
        ex = TopExp_Explorer(w, TopAbs_EDGE)
        while ex.More():
            n += 1
            ex.Next()
    return n


def write_step(shape, path, part_name):
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))
    app.InitDocument(doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    label = tool.AddShape(shape, False)
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(part_name))
    Interface_Static.SetCVal_s("write.step.schema", "AP214IS")
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    Interface_Static.SetIVal_s("write.precision.mode", 2)
    Interface_Static.SetRVal_s("write.precision.val", TOL_TARGET)
    w = STEPCAFControl_Writer()
    w.SetNameMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    if w.Write(path) != IFSelect_RetDone:
        raise IOError("STEP writer failed")


def read_step_solids(path):
    Interface_Static.SetCVal_s("xstep.cascade.unit", "MM")
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise IOError("STEP file could not be read back")
    r.TransferRoots()
    out = []
    for i in range(1, r.NbShapes() + 1):
        out += O.solids(r.Shape(i))
    return out


def check_and_export(shape, path, part_name):
    """Runs every check; writes the STEP only if all pass. Returns a report dict."""
    rep = {"path": path, "part_name": part_name}
    rep["solids"] = len(O.solids(shape))
    rep["valid"] = BRepCheck_Analyzer(shape).IsValid()
    rep["free_edges"] = free_edge_count(shape)
    te, tv = measured_gap(shape)
    rep["gap_edge"], rep["gap_vertex"] = te, tv
    use = shape
    rep["volume"] = O.volume(shape)
    ok = rep["solids"] == 1 and rep["valid"] and rep["free_edges"] == 0 and max(te, tv) <= TOL_LIMIT
    if ok:
        fd, tmp = tempfile.mkstemp(suffix=".step", dir=os.path.dirname(os.path.abspath(path)) or ".")
        os.close(fd)
        write_step(use, tmp, part_name)
        bs = read_step_solids(tmp)
        rep["reimport_solids"] = len(bs)
        rep["reimport_valid"] = all(O.is_valid(s) for s in bs)
        rep["volume_diff_pct"] = abs(sum(O.volume(s) for s in bs) - rep["volume"]) / rep["volume"] * 100
        ok = rep["reimport_solids"] == 1 and rep["reimport_valid"] and rep["volume_diff_pct"] < 0.01
        if ok:
            os.replace(tmp, path)
        else:
            os.remove(tmp)
    rep["tol_target_met"] = max(te, tv) <= TOL_TARGET
    rep["ok"] = ok
    return rep
