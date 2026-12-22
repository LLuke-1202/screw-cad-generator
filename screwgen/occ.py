"""Thin helpers over OCP (OpenCASCADE). Replaces CadQuery: same OCCT calls, without its heavy dependencies
(vtk, scipy, casadi, ...), so the program starts much faster. All shapes are TopoDS_Shape, units mm."""
import math

from OCP.BRep import BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
                                BRepBuilderAPI_MakeSolid, BRepBuilderAPI_MakeWire, BRepBuilderAPI_Sewing,
                                BRepBuilderAPI_Transform)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFill import BRepFill
from OCP.BRepGProp import BRepGProp
from OCP.BRepLib import BRepLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.BRepTools import BRepTools
from OCP.GC import GC_MakeArcOfCircle
from OCP.GCE2d import GCE2d_MakeSegment
from OCP.Geom import Geom_CylindricalSurface
from OCP.Geom2d import Geom2d_Line
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GProp import GProp_GProps
from OCP.ShapeFix import ShapeFix_Face, ShapeFix_Shape, ShapeFix_Solid
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID, TopAbs_REVERSED
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape, TopTools_ListOfShape
from OCP.gp import gp_Ax1, gp_Ax2, gp_Ax3, gp_Dir, gp_Dir2d, gp_Pnt, gp_Pnt2d, gp_Trsf, gp_Vec

from OCP.Message import Message, Message_Gravity

for _printer in Message.DefaultMessenger_s().Printers():   # keep OCCT quiet (as CadQuery did)
    _printer.SetTraceLevel(Message_Gravity.Message_Fail)

Z = gp_Dir(0, 0, 1)


def pnt(x, y, z=0.0):
    return gp_Pnt(x, y, z)


# ------------------------------------------------------------------ topology access
def subshapes(shape, kind):
    out, ex = [], TopExp_Explorer(shape, kind)
    while ex.More():
        out.append(ex.Current())
        ex.Next()
    return out


def solids(shape):
    return [TopoDS.Solid_s(s) for s in subshapes(shape, TopAbs_SOLID)]


def first_edge(shape):
    return TopoDS.Edge_s(subshapes(shape, TopAbs_EDGE)[0])


def edge_ends(edge):
    c = BRepAdaptor_Curve(edge)
    return c.Value(c.FirstParameter()), c.Value(c.LastParameter())


# ------------------------------------------------------------------ construction
def helix_edge(pitch, height, radius, z=0.0, lefthand=False):
    """Helical edge on a cylinder about Z (same construction as CadQuery Wire.makeHelix)."""
    surf = Geom_CylindricalSurface(gp_Ax3(pnt(0, 0, z), Z), radius)
    line = Geom2d_Line(gp_Pnt2d(0.0, 0.0), gp_Dir2d(-2 * math.pi if lefthand else 2 * math.pi, pitch))
    n = height / pitch
    seg = GCE2d_MakeSegment(line.Value(0.0), line.Value(n * math.sqrt((2 * math.pi) ** 2 + pitch ** 2))).Value()
    w = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(seg, surf).Edge()).Wire()
    BRepLib.BuildCurves3d_s(w, 1e-6, MaxSegment=2000)
    return first_edge(w)


def ruled_face(e1, e2):
    return BRepFill.Face_s(e1, e2)


def translated(shape, dz):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(0, 0, dz))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def _face_from_wire(wire):
    sf = ShapeFix_Shape(wire)
    sf.Perform()
    fb = BRepBuilderAPI_MakeFace(TopoDS.Wire_s(sf.Shape()), True)
    fb.Build()
    if not fb.IsDone():
        raise ValueError("cannot build face")
    ff = ShapeFix_Face(fb.Face())
    ff.FixOrientation()
    ff.Perform()
    return ff.Result()


def polygon_wire(pts):
    mp = BRepBuilderAPI_MakePolygon()
    for p in pts:
        mp.Add(p)
    mp.Close()
    return mp.Wire()


def polygon_face(pts):
    """Planar face from a closed polygon of gp_Pnt."""
    return _face_from_wire(polygon_wire(pts))


def xz_face(segments):
    """Planar face in the XZ plane (x = radius, z = height) from a closed list of segments:
    ("line", (r, z)) or ("arc", (r_mid, z_mid), (r_end, z_end)); starts at the first point."""
    edges, cur = [], None
    for s in segments:
        if cur is None:
            cur = s[1]
            continue
        if s[0] == "line":
            if math.hypot(s[1][0] - cur[0], s[1][1] - cur[1]) > 1e-12:
                edges.append(BRepBuilderAPI_MakeEdge(pnt(cur[0], 0, cur[1]), pnt(s[1][0], 0, s[1][1])).Edge())
            cur = s[1]
        else:
            arc = GC_MakeArcOfCircle(pnt(cur[0], 0, cur[1]), pnt(s[1][0], 0, s[1][1]), pnt(s[2][0], 0, s[2][1])).Value()
            edges.append(BRepBuilderAPI_MakeEdge(arc).Edge())
            cur = s[2]
    start = segments[0][1]
    if math.hypot(start[0] - cur[0], start[1] - cur[1]) > 1e-12:  # close
        edges.append(BRepBuilderAPI_MakeEdge(pnt(cur[0], 0, cur[1]), pnt(start[0], 0, start[1])).Edge())
    mw = BRepBuilderAPI_MakeWire()
    for e in edges:
        mw.Add(e)
    return _face_from_wire(mw.Wire())


def revolve_z(face):
    """Full revolution about the Z axis, then UnifySameDomain (as CadQuery Workplane.revolve with clean=True)."""
    return clean(BRepPrimAPI_MakeRevol(face, gp_Ax1(pnt(0, 0, 0), Z), math.radians(360), True).Shape())


def revolve_profile(rz_pts):
    """Closed (r, z) polyline revolved about Z."""
    return revolve_z(xz_face([("line", rz_pts[0])] + [("line", p) for p in rz_pts[1:]]))


def extrude_z(face, h):
    return clean(BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, h), True).Shape())


def regular_polygon(n, diameter, z=0.0):
    """Polygon inscribed in a circle of this diameter, first vertex on +X (as CadQuery Workplane.polygon)."""
    a, r = 2 * math.pi / n, diameter / 2
    return [pnt(r * math.cos(a * i), r * math.sin(a * i), z) for i in range(n)]


def cylinder(r, h, z0=0.0, x=0.0, y=0.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(pnt(x, y, z0), Z), r, h, 2 * math.pi).Shape()


def box(x, y, z0, z1):
    return BRepPrimAPI_MakeBox(gp_Ax2(pnt(-x / 2, -y / 2, z0), Z), x, y, z1 - z0).Shape()


def sew_solid(faces, tol=1e-6):
    sew = BRepBuilderAPI_Sewing(tol)
    for f in faces:
        sew.Add(f)
    sew.Perform()
    fix = ShapeFix_Solid(BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(sew.SewedShape())).Solid())
    fix.Perform()
    return fix.Solid()


# ------------------------------------------------------------------ booleans (as CadQuery: parallel, no fuzzy)
def _bool(op, a, b):
    args, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    args.Append(a)
    tools.Append(b)
    op.SetArguments(args)
    op.SetTools(tools)
    op.SetRunParallel(True)
    op.Build()
    if not op.IsDone():
        raise RuntimeError("boolean operation failed")
    return op.Shape()


def fuse(a, b):
    return _bool(BRepAlgoAPI_Fuse(), a, b)


def cut(a, b):
    return _bool(BRepAlgoAPI_Cut(), a, b)


def common(a, b):
    return _bool(BRepAlgoAPI_Common(), a, b)


def clean(shape):
    u = ShapeUpgrade_UnifySameDomain(shape, True, True, True)
    u.AllowInternalEdges(False)
    u.Build()
    return u.Shape()


# ------------------------------------------------------------------ queries
def is_valid(shape):
    return BRepCheck_Analyzer(shape).IsValid()


def volume(shape):
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    return g.Mass()


def tessellate(shape, tol, ang_tol):
    """Mesh (per-face vertices) + B-rep edges as line segments lying exactly on the mesh.
    Returns (verts[float], tris[int], segs[float]); seam edges are skipped, as CAD programs hide them."""
    if not BRepTools.Triangulation_s(shape, tol):
        BRepMesh_IncrementalMesh(shape, tol, True, ang_tol)
    verts, tris, off = [], [], 0
    for f in subshapes(shape, TopAbs_FACE):
        face = TopoDS.Face_s(f)
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face, loc)
        if poly is None:
            continue
        tr = loc.Transformation()
        rev = face.Orientation() == TopAbs_REVERSED
        for i in range(1, poly.NbNodes() + 1):
            p = poly.Node(i).Transformed(tr)
            verts += (p.X(), p.Y(), p.Z())
        for i in range(1, poly.NbTriangles() + 1):
            a, b, c = poly.Triangle(i).Get()
            tris += (a + off - 1, c + off - 1, b + off - 1) if rev else (a + off - 1, b + off - 1, c + off - 1)
        off += poly.NbNodes()
    segs = []
    emap = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, emap)
    for i in range(1, emap.Extent() + 1):
        edge = TopoDS.Edge_s(emap.FindKey(i))
        if BRep_Tool.Degenerated_s(edge):
            continue
        faces = emap.FindFromIndex(i)
        if faces.Size() == 0:
            continue
        face = TopoDS.Face_s(faces.First())
        if BRep_Tool.IsClosed_s(edge, face):  # seam of a cylinder / cone
            continue
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            continue
        pol = BRep_Tool.PolygonOnTriangulation_s(edge, tri, loc)
        if pol is None:
            continue
        tr = loc.Transformation()
        nodes = pol.Nodes()
        prev = None
        for j in range(nodes.Lower(), nodes.Upper() + 1):
            p = tri.Node(nodes.Value(j)).Transformed(tr)
            cur = (p.X(), p.Y(), p.Z())
            if prev is not None:
                segs += prev + cur
            prev = cur
    return verts, tris, segs
