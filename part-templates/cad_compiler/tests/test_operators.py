from __future__ import annotations

import math
import unittest

from cad_compiler.graph import execute_graph
from cad_compiler.validator import shape_facts


class OperatorTests(unittest.TestCase):
    def test_oblong_extrude_and_transform(self) -> None:
        geometry = {
            "nodes": [
                {
                    "id": "slot",
                    "operator": "sketch.oblong",
                    "args": {"length": 20, "width": 6}
                },
                {
                    "id": "tool",
                    "operator": "solid.extrude",
                    "inputs": {"profile": {"node": "slot"}},
                    "args": {"distance": 2}
                },
                {
                    "id": "placed",
                    "operator": "transform.place",
                    "inputs": {"source": {"node": "tool"}},
                    "args": {
                        "rotation": {"axis": [0, 0, 1], "center": [0, 0, 0], "degrees": 90},
                        "translation": [5, 0, 0]
                    }
                }
            ],
            "output": "placed"
        }
        result, _trace = execute_graph(geometry, {})
        facts = shape_facts(result.value)
        expected = ((20 - 6) * 6 + math.pi * 3 * 3) * 2
        self.assertAlmostEqual(facts["volumeMm3"], expected, delta=0.01)
        self.assertAlmostEqual(facts["boundingBox"]["minX"], 2, delta=1e-6)
        self.assertAlmostEqual(facts["boundingBox"]["maxX"], 8, delta=1e-6)
        self.assertAlmostEqual(facts["boundingBox"]["minY"], -10, delta=1e-6)
        self.assertAlmostEqual(facts["boundingBox"]["maxY"], 10, delta=1e-6)

    def test_fuse_and_common(self) -> None:
        base_nodes = [
            {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 10, "height": 10}},
            {"id": "first", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 2}},
            {"id": "second", "operator": "transform.place", "inputs": {"source": {"node": "first"}}, "args": {"translation": [5, 0, 0]}}
        ]
        fuse_graph = {
            "nodes": base_nodes + [{"id": "result", "operator": "boolean.fuse", "inputs": {"target": {"node": "first"}, "tools": {"node": "second"}}}],
            "output": "result"
        }
        common_graph = {
            "nodes": base_nodes + [{"id": "result", "operator": "boolean.common", "inputs": {"target": {"node": "first"}, "tools": {"node": "second"}}}],
            "output": "result"
        }
        fused, _ = execute_graph(fuse_graph, {})
        common, _ = execute_graph(common_graph, {})
        self.assertAlmostEqual(shape_facts(fused.value)["volumeMm3"], 300, places=5)
        self.assertAlmostEqual(shape_facts(common.value)["volumeMm3"], 100, places=5)

    def test_fillet_with_semantic_direction_selector(self) -> None:
        geometry = {
            "nodes": [
                {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 20, "height": 20}},
                {"id": "body", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 10}},
                {
                    "id": "rounded",
                    "operator": "feature.fillet",
                    "inputs": {"source": {"node": "body"}},
                    "args": {"radius": 1, "selector": {"parallelTo": [0, 0, 1]}}
                }
            ],
            "output": "rounded"
        }
        rounded, trace = execute_graph(geometry, {})
        facts = shape_facts(rounded.value)
        self.assertTrue(facts["validBRep"])
        self.assertEqual(trace["nodes"][-1]["metadata"]["selectedEdges"], 4)

    def test_revolve_creates_axisymmetric_solid(self) -> None:
        geometry = {
            "nodes": [
                {"id": "section", "operator": "sketch.rectangle", "args": {"width": 10, "height": 10, "center": [15, 0]}},
                {
                    "id": "body",
                    "operator": "solid.revolve",
                    "inputs": {"profile": {"node": "section"}},
                    "args": {"axis": {"origin": [0, 0, 0], "direction": [0, 1, 0]}, "degrees": 360},
                },
            ],
            "output": "body",
        }
        body, _ = execute_graph(geometry, {})
        facts = shape_facts(body.value)
        self.assertEqual(facts["solidCount"], 1)
        self.assertAlmostEqual(facts["volumeMm3"], math.pi * (20**2 - 10**2) * 10, delta=0.1)

    def test_loft_creates_tapered_solid(self) -> None:
        geometry = {
            "nodes": [
                {"id": "start", "operator": "sketch.rectangle", "args": {"width": 20, "height": 20}},
                {"id": "endBase", "operator": "sketch.rectangle", "args": {"width": 10, "height": 10}},
                {"id": "end", "operator": "transform.place", "inputs": {"source": {"node": "endBase"}}, "args": {"translation": [0, 0, 30]}},
                {"id": "body", "operator": "solid.loft", "inputs": {"profiles": [{"node": "start"}, {"node": "end"}]}, "args": {}},
            ],
            "output": "body",
        }
        body, _ = execute_graph(geometry, {})
        facts = shape_facts(body.value)
        self.assertEqual(facts["solidCount"], 1)
        self.assertAlmostEqual(facts["boundingBox"]["sizeZ"], 30, delta=1e-6)

    def test_sweep_creates_bent_member_from_declared_path(self) -> None:
        geometry = {
            "nodes": [
                {
                    "id": "section",
                    "operator": "sketch.circle",
                    "args": {"radius": 2, "plane": {"origin": [0, 0, 0], "xDirection": [0, 1, 0], "normal": [1, 0, 0]}},
                },
                {
                    "id": "centerline",
                    "operator": "path.wire",
                    "args": {
                        "segments": [
                            {"type": "line", "start": [0, 0, 0], "end": [50, 0, 0]},
                            {"type": "arc", "start": [50, 0, 0], "mid": [57.0710678, 2.9289322, 0], "end": [60, 10, 0]},
                            {"type": "line", "start": [60, 10, 0], "end": [60, 50, 0]},
                        ]
                    },
                },
                {"id": "body", "operator": "solid.sweep", "inputs": {"profile": {"node": "section"}, "path": {"node": "centerline"}}, "args": {}},
            ],
            "output": "body",
        }
        body, trace = execute_graph(geometry, {})
        facts = shape_facts(body.value)
        self.assertEqual(facts["solidCount"], 1)
        result_types = {node["nodeId"]: node["resultType"] for node in trace["nodes"]}
        self.assertEqual(result_types["centerline"], "path")

    def test_chamfer_uses_semantic_edge_selector(self) -> None:
        geometry = {
            "nodes": [
                {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 20, "height": 20}},
                {"id": "body", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 10}},
                {"id": "result", "operator": "feature.chamfer", "inputs": {"source": {"node": "body"}}, "args": {"distance": 1, "selector": {"parallelTo": [0, 0, 1]}}},
            ],
            "output": "result",
        }
        result, trace = execute_graph(geometry, {})
        self.assertTrue(shape_facts(result.value)["validBRep"])
        self.assertEqual(trace["nodes"][-1]["metadata"]["selectedEdges"], 4)

    def test_grid_pattern_cuts_four_holes(self) -> None:
        geometry = {
            "nodes": [
                {"id": "plateProfile", "operator": "sketch.rectangle", "args": {"width": 100, "height": 100}},
                {"id": "plate", "operator": "solid.extrude", "inputs": {"profile": {"node": "plateProfile"}}, "args": {"distance": 10}},
                {"id": "holeProfile", "operator": "sketch.circle", "args": {"radius": 2, "center": [-20, -20], "plane": {"origin": [0, 0, -1]}}},
                {"id": "hole", "operator": "solid.extrude", "inputs": {"profile": {"node": "holeProfile"}}, "args": {"distance": 12}},
                {"id": "holes", "operator": "pattern.grid", "inputs": {"source": {"node": "hole"}}, "args": {"count1": 2, "count2": 2, "step1": [40, 0, 0], "step2": [0, 40, 0]}},
                {"id": "result", "operator": "boolean.cut", "inputs": {"target": {"node": "plate"}, "tools": {"node": "holes"}}},
            ],
            "output": "result",
        }
        result, _ = execute_graph(geometry, {})
        self.assertAlmostEqual(shape_facts(result.value)["volumeMm3"], 100000 - 4 * math.pi * 2**2 * 10, delta=0.1)

    def test_polar_pattern_and_mirror_return_valid_shapes(self) -> None:
        geometry = {
            "nodes": [
                {"id": "profile", "operator": "sketch.rectangle", "args": {"width": 4, "height": 4, "center": [20, 0]}},
                {"id": "source", "operator": "solid.extrude", "inputs": {"profile": {"node": "profile"}}, "args": {"distance": 4}},
                {"id": "polar", "operator": "pattern.polar", "inputs": {"source": {"node": "source"}}, "args": {"count": 4, "axis": [0, 0, 1], "center": [0, 0, 0], "stepDegrees": 90}},
                {"id": "fused", "operator": "boolean.fuse", "inputs": {"target": {"node": "source"}, "tools": {"node": "polar"}}},
                {"id": "mirrored", "operator": "transform.mirror", "inputs": {"source": {"node": "fused"}}, "args": {"plane": {"origin": [0, 0, 0], "normal": [1, 0, 0], "xDirection": [0, 1, 0]}}},
            ],
            "output": "mirrored",
        }
        mirrored, trace = execute_graph(geometry, {})
        facts = shape_facts(mirrored.value)
        self.assertTrue(facts["validBRep"])
        metadata = {node["nodeId"]: node["metadata"] for node in trace["nodes"]}
        self.assertEqual(metadata["polar"]["count"], 4)


if __name__ == "__main__":
    unittest.main()
