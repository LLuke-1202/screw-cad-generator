"""Real geometric gap of a B-rep: max distance between each edge's 3D curve and its trace on every
adjacent face (sampled), and between each vertex and the edge ends. This is what a receiving CAD sees."""
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Curve2d
from OCP.BRep import BRep_Tool
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Surface
def measured_gap(shape, n=60):
    """Max distance between each edge's 3D curve and its trace on every adjacent face (sampled),
    plus max vertex-to-edge-end distance. This is what a receiving CAD sees as a gap."""
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    worst_e = 0.0; worst_v = 0.0
    for i in range(1, m.Extent() + 1):
        e = TopoDS.Edge_s(m.FindKey(i))
        if BRep_Tool.Degenerated_s(e): continue
        c3 = BRepAdaptor_Curve(e)
        a, b = c3.FirstParameter(), c3.LastParameter()
        for f in m.FindFromIndex(i):
            fc = TopoDS.Face_s(f)
            c2 = BRepAdaptor_Curve2d(e, fc); s = BRepAdaptor_Surface(fc, False)
            for k in range(n + 1):
                t = a + (b - a) * k / n
                uv = c2.Value(t)
                worst_e = max(worst_e, c3.Value(t).Distance(s.Value(uv.X(), uv.Y())))
        v1, v2 = TopExp.FirstVertex_s(e), TopExp.LastVertex_s(e)
        worst_v = max(worst_v, BRep_Tool.Pnt_s(v1).Distance(c3.Value(a)), BRep_Tool.Pnt_s(v2).Distance(c3.Value(b)))
    return worst_e, worst_v
