import json
import unittest
from pathlib import Path

from nese.engine import simulate
from nese.errors import ScenarioError
from nese.models import Scenario


def make_scenario(**overrides):
    data = {
        "name": "test system",
        "grid_import_limit_mw": 0,
        "generators": [],
        "hours": [{"label": "h1", "load_mw": 0}],
    }
    data.update(overrides)
    return Scenario.from_mapping(data)


class ScenarioValidationTests(unittest.TestCase):
    def test_rejects_empty_hours(self):
        with self.assertRaisesRegex(ScenarioError, "non-empty array"):
            make_scenario(hours=[])

    def test_rejects_negative_load(self):
        with self.assertRaisesRegex(ScenarioError, r"hours\[0\].load_mw"):
            make_scenario(hours=[{"load_mw": -1}])

    def test_rejects_non_finite_values(self):
        with self.assertRaisesRegex(ScenarioError, "finite"):
            make_scenario(hours=[{"load_mw": float("nan")}])

    def test_rejects_boolean_as_numeric_input(self):
        with self.assertRaisesRegex(ScenarioError, "must be a number"):
            make_scenario(hours=[{"load_mw": True}])

    def test_rejects_duplicate_generator_names(self):
        generator = {
            "name": "Unit A",
            "capacity_mw": 10,
            "marginal_cost_per_mwh": 20,
        }
        with self.assertRaisesRegex(ScenarioError, "unique"):
            make_scenario(
                generators=[generator, {**generator, "name": "unit a"}]
            )

    def test_rejects_numeric_overflow(self):
        with self.assertRaisesRegex(ScenarioError, "finite"):
            make_scenario(hours=[{"load_mw": 10**400}])

    def test_rejects_too_many_intervals(self):
        with self.assertRaisesRegex(ScenarioError, "cannot exceed"):
            make_scenario(hours=[{"load_mw": 0}] * 8785)

    def test_rejects_too_many_generators(self):
        generators = [
            {"name": f"unit-{index}", "capacity_mw": 1, "marginal_cost_per_mwh": 1}
            for index in range(101)
        ]
        with self.assertRaisesRegex(ScenarioError, "cannot exceed"):
            make_scenario(generators=generators)

    def test_rejects_overlong_names(self):
        with self.assertRaisesRegex(ScenarioError, "at most 120 characters"):
            make_scenario(name="x" * 121)

    def test_rejects_invalid_storage_efficiency(self):
        with self.assertRaisesRegex(ScenarioError, "charge_efficiency"):
            make_scenario(
                storage={
                    "capacity_mwh": 10,
                    "power_mw": 5,
                    "charge_efficiency": 1.2,
                }
            )


class DispatchTests(unittest.TestCase):
    def test_merit_order_dispatches_lowest_cost_first(self):
        scenario = make_scenario(
            hours=[{"label": "h1", "load_mw": 100}],
            generators=[
                {
                    "name": "expensive",
                    "capacity_mw": 80,
                    "marginal_cost_per_mwh": 100,
                    "emissions_t_per_mwh": 1.0,
                },
                {
                    "name": "cheap",
                    "capacity_mw": 50,
                    "marginal_cost_per_mwh": 20,
                    "emissions_t_per_mwh": 0.2,
                },
            ],
        )
        result = simulate(scenario)
        dispatch = result.hours[0].generator_dispatch_mw
        self.assertEqual(dispatch["cheap"], 50)
        self.assertEqual(dispatch["expensive"], 50)
        self.assertEqual(result.summary["unserved_energy_mwh"], 0)
        self.assertAlmostEqual(result.summary["operating_cost"], 6_000)

    def test_generator_availability_caps_dispatch(self):
        result = simulate(
            make_scenario(
                hours=[{"load_mw": 10}],
                generators=[
                    {
                        "name": "limited unit",
                        "capacity_mw": 10,
                        "availability": 0.5,
                        "marginal_cost_per_mwh": 10,
                    }
                ],
            )
        )
        self.assertEqual(result.hours[0].generator_dispatch_mw["limited unit"], 5)
        self.assertEqual(result.hours[0].unserved_mw, 5)

    def test_renewable_surplus_is_curtailed_when_no_storage_exists(self):
        result = simulate(
            make_scenario(hours=[{"load_mw": 50, "solar_mw": 70}])
        )
        self.assertEqual(result.hours[0].renewable_to_load_mw, 50)
        self.assertEqual(result.summary["curtailed_energy_mwh"], 20)

    def test_storage_charges_from_surplus_and_discharges_into_deficit(self):
        result = simulate(
            make_scenario(
                hours=[
                    {"label": "charge", "load_mw": 30, "solar_mw": 60},
                    {"label": "discharge", "load_mw": 50},
                ],
                storage={
                    "capacity_mwh": 20,
                    "power_mw": 20,
                    "charge_efficiency": 1,
                    "discharge_efficiency": 1,
                    "initial_soc_fraction": 0,
                },
            )
        )
        self.assertEqual(result.hours[0].storage_charge_mw, 20)
        self.assertEqual(result.hours[1].storage_discharge_mw, 20)
        self.assertEqual(result.hours[1].unserved_mw, 30)
        self.assertEqual(result.summary["final_storage_soc_mwh"], 0)

    def test_storage_efficiencies_reduce_delivered_energy(self):
        result = simulate(
            make_scenario(
                hours=[
                    {"label": "charge", "load_mw": 0, "solar_mw": 10},
                    {"label": "discharge", "load_mw": 5},
                ],
                storage={
                    "capacity_mwh": 8,
                    "power_mw": 10,
                    "charge_efficiency": 0.8,
                    "discharge_efficiency": 0.5,
                    "initial_soc_fraction": 0,
                },
            )
        )
        self.assertEqual(result.hours[0].storage_charge_mw, 10)
        self.assertEqual(result.hours[1].storage_discharge_mw, 4)
        self.assertEqual(result.hours[1].unserved_mw, 1)

    def test_grid_limit_and_generation_shortfall_are_reported(self):
        result = simulate(
            make_scenario(
                hours=[{"load_mw": 70}],
                grid_import_limit_mw=30,
                generators=[
                    {
                        "name": "gas",
                        "capacity_mw": 20,
                        "marginal_cost_per_mwh": 50,
                        "emissions_t_per_mwh": 0.4,
                    }
                ],
            )
        )
        self.assertEqual(result.hours[0].grid_import_mw, 30)
        self.assertEqual(result.hours[0].unserved_mw, 20)
        self.assertAlmostEqual(result.summary["reliability_pct"], 100 * 50 / 70)

    def test_every_hour_obeys_energy_balance(self):
        scenario = Scenario.from_mapping(
            json.loads(
                Path("examples/base_case.json").read_text(encoding="utf-8")
            )
        )
        result = simulate(scenario)
        self.assertLess(result.summary["maximum_absolute_balance_error_mw"], 1e-9)


    def test_initial_storage_energy_is_not_assumed_renewable(self):
        result = simulate(
            make_scenario(
                hours=[{"label": "initial battery", "load_mw": 4}],
                storage={
                    "capacity_mwh": 10,
                    "power_mw": 10,
                    "charge_efficiency": 1,
                    "discharge_efficiency": 1,
                    "initial_soc_fraction": 0.5,
                },
            )
        )
        self.assertEqual(result.hours[0].storage_discharge_mw, 4)
        self.assertEqual(result.hours[0].renewable_to_load_mw, 0)
        self.assertEqual(result.hours[0].unattributed_storage_discharge_mw, 4)
        self.assertEqual(result.summary["unattributed_storage_discharge_mwh"], 4)
        self.assertEqual(result.summary["renewable_share_of_served_load_pct"], 0)

    def test_summary_contains_peak_and_supply_mix_diagnostics(self):
        result = simulate(
            make_scenario(
                grid_import_limit_mw=5,
                hours=[
                    {"label": "surplus", "load_mw": 50, "solar_mw": 60},
                    {"label": "shortage-a", "load_mw": 40},
                    {"label": "shortage-b", "load_mw": 20},
                ],
            )
        )
        summary = result.summary
        self.assertEqual(summary["peak_demand_mw"], 50)
        self.assertEqual(summary["peak_unserved_mw"], 35)
        self.assertEqual(summary["hours_with_unserved_load"], 2)
        self.assertEqual(summary["hours_with_curtailment"], 1)
        self.assertAlmostEqual(summary["grid_share_of_served_load_pct"], 100 / 6)
        self.assertAlmostEqual(summary["renewable_curtailment_pct"], 100 / 6)

    def test_zero_demand_is_fully_reliable(self):
        result = simulate(make_scenario())
        self.assertEqual(result.summary["reliability_pct"], 100)
        self.assertEqual(result.summary["renewable_share_of_served_load_pct"], 0)


if __name__ == "__main__":
    unittest.main()
