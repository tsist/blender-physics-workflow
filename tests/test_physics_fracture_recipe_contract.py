"""Public CLI and work-copy recipe invariants. No Blender required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from physics_nodes_workflow_addon import contract, fracture_recipe


def request(override, op="bake"):
    return contract.normalize_request(dict(operation=op, target_object="Target", preset_id="native_destruction",
                                           native_setup=dict(recipe=override), parameters=dict(frame_start=1, frame_end=48)))


class DestructionContract(unittest.TestCase):
    def test_new_templates_do_not_change_legacy_requests(self):
        templates = contract.describe_contract()["native_point_cache"]["new_shot_templates"]
        self.assertEqual(templates["dense_convex_2000"]["preset_id"], "native_physika")
        self.assertEqual(templates["animated_shelf_96"]["preset_id"], "native_bullet_cache")
        self.assertNotIn("native_destruction", contract.WORLD_CACHE_PRESETS)

    def test_saved_selection_survives_partial_request(self):
        saved = fracture_recipe.normalize(dict(mode="impact", material="glass", density=2123., trigger="Ball",
                                                impact_dust="ENGINE", dust=True))
        for op in ("bake", "build", "inspect"):
            normalized = request(dict(seed=0), op)
            self.assertEqual(normalized["bridge_mode"], "PHYSIKA_FRACTURE")
            self.assertEqual(normalized["native_setup"], {"recipe": {"seed": 0}})
        restored = fracture_recipe.normalize({"seed": 0}, saved)
        self.assertEqual(restored, {**saved, "seed": 0})
        self.assertEqual(fracture_recipe.normalize({"material": "wood"}, saved)["density"], 650.)
        self.assertEqual(fracture_recipe.normalize({"material": "stone"})["density"], 2700.)

    def test_zero_and_disabled_are_valid(self):
        self.assertEqual(fracture_recipe.normalize({"debris_amount": 0., "dust": False})["debris_amount"], 0.)
        self.assertEqual(fracture_recipe.normalize({})["strength"], 1.)
        self.assertEqual(fracture_recipe.normalize({})["impact_dust"], "EVENT")

    def test_invalid_fields(self):
        zone = dict(axis="X", min=-3., max=-1.9, factor=2)
        request({"zones": [zone]})
        for invalid in ({"zones": [zone], "mode":"impact"}, {"zones": [{**zone,"factor":-1}]},
                        {"count": True}, {"strength": float("inf")}, {"roughness": 1.1},
                        {"debris": 1}, {"density": 0}, {"detail": 7}, {"voxel": .001},
                        {"mass_mode": "total"}, {"keys": ["A", "A"]}, {"impact_dust": "bad"},
                        {"material": "sand"}, {"typo": False}, None):
            with self.subTest(invalid=invalid), self.assertRaises(contract.PhysicsContractError):
                request(invalid)


if __name__ == "__main__":
    unittest.main()
