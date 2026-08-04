from __future__ import annotations

import unittest

from OCP.BRep import BRep_Builder
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.Bnd import Bnd_Box
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from cad_compiler.validator import shape_facts


class ShapeFactsTests(unittest.TestCase):
    def test_geometric_bounds_do_not_include_topology_tolerance(self) -> None:
        shape = BRepPrimAPI_MakeBox(10, 20, 30).Shape()
        builder = BRep_Builder()
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        while explorer.More():
            builder.UpdateFace(TopoDS.Face_s(explorer.Current()), 2.0)
            explorer.Next()

        tolerance_box = Bnd_Box()
        BRepBndLib.Add_s(shape, tolerance_box, False)
        tolerance_bounds = tolerance_box.Get()
        self.assertLessEqual(min(tolerance_bounds[:3]), -2.0)
        self.assertGreaterEqual(max(tolerance_bounds[3:]), 32.0)

        bounds = shape_facts(shape)["boundingBox"]
        self.assertEqual(
            {name: bounds[name] for name in ("minX", "minY", "minZ", "maxX", "maxY", "maxZ")},
            {"minX": 0.0, "minY": 0.0, "minZ": 0.0, "maxX": 10.0, "maxY": 20.0, "maxZ": 30.0},
        )


if __name__ == "__main__":
    unittest.main()
