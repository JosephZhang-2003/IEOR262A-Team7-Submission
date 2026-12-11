"""Regression checks for the revised report and its data provenance."""
import copy
import json
import unittest
from pathlib import Path
from report_evidence import (
    collect_evidence, get_run, read_mip_log, read_solution, render_source, validate_summary
)

ROOT=Path(__file__).resolve().parent


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/"results"/"part1_results.json").read_text())
        cls.evidence=collect_evidence(cls.data,ROOT)
        cls.info=json.loads((ROOT/"report_info.json").read_text())
        cls.template=(ROOT/"source"/"part1_report_template.tex").read_text()

    def test_actual_csv_witnesses_and_log_iterations(self):
        expected={"base":(27.309236947791163,6.690763052208835),
                  "modular":(30.65461847389558,3.3453815261044175)}
        for track,(violation,rhs) in expected.items():
            w=self.evidence["runs"][f"{track}_original_lp"]["worst_link_witness"]
            self.assertEqual((w["site"],w["customer"],w["shipment"],w["demand"]),(4,70,34,34))
            self.assertAlmostEqual(w["rhs"],rhs)
            self.assertAlmostEqual(w["violation"],violation)
        for name,count in {"base_original_ip":1516,"base_strong_ip":3046,
                           "modular_original_ip":3366,"modular_strong_ip":10462}.items():
            self.assertEqual(self.evidence["runs"][name]["simplex_iterations"],count)

    def test_report_fields_follow_changed_metadata(self):
        # Synthetic formatting-only inputs; no L-instance result is claimed or saved.
        data=copy.deepcopy(self.data);e=copy.deepcopy(self.evidence)
        data["metadata"].update(family="L",sites=100,customers=500,seed=703,ratio_parameter=8)
        e["runs"]["base_strong_lp"]["fractional_opening_variables"]=2
        e["runs"]["modular_strong_lp"]["fractional_opening_variables"]=3
        e["max_feasibility_residual"]=2e-8
        text=render_source(data,e,self.info,self.template)
        self.assertIn("family L ($100$ sites, $500$ customers)",text)
        self.assertIn("seed 703",text)
        self.assertIn("ratio 8",text)
        self.assertIn("have 2 (base) and 3 (modular)",text)
        self.assertIn(r"2.0\times10^{-8}",text)
        self.assertNotIn("four fractional",text)
        self.assertNotIn("@@",text)

    def test_zero_objective_gap_does_not_claim_full_hull(self):
        data=copy.deepcopy(self.data)
        get_run(data,"base",True,True)["objective"]=get_run(data,"base",True,False)["objective"]
        text=render_source(data,self.evidence,self.info,self.template)
        self.assertIn("that equality alone does not establish equality",text)
        self.assertNotIn("certifies a remaining global integrality gap",text)

    def test_incomplete_solve_is_rejected(self):
        data=copy.deepcopy(self.data)
        data["runs"][0].update(optimal=False,gurobi_status=9,termination="maxTimeLimit")
        with self.assertRaisesRegex(RuntimeError,"did not prove optimality"):
            validate_summary(data)

    def test_duplicate_run_is_rejected(self):
        data=copy.deepcopy(self.data);data["runs"][1]=copy.deepcopy(data["runs"][0])
        with self.assertRaisesRegex(RuntimeError,"eight distinct"):
            validate_summary(data)

    def test_csv_json_objective_mismatch_is_rejected(self):
        row=copy.deepcopy(get_run(self.data,"base",False,True))
        row["objective"]+=1
        inst=json.loads((ROOT/"results"/"instance.json").read_text())
        with self.assertRaisesRegex(RuntimeError,"reconstructed solution is inconsistent"):
            read_solution(ROOT,row,inst)

    def test_mixed_log_statistics_are_rejected(self):
        original=get_run(self.data,"base",False,False)
        for key,value in [("nodes",original["nodes"]+1),("simplex_iterations",1517)]:
            with self.subTest(field=key):
                row=copy.deepcopy(original);row[key]=value
                with self.assertRaises(RuntimeError):
                    read_mip_log(ROOT/"logs"/"base_original_ip.log",row)

    def test_solver_setting_violation_is_rejected(self):
        data=copy.deepcopy(self.data);data["metadata"]["solver_settings"]["Cuts"]=2
        with self.assertRaisesRegex(RuntimeError,"Cuts=0"):
            validate_summary(data)

    def test_original_predictions_and_applicable_residuals(self):
        predictions=json.loads((ROOT/"results"/"predictions.json").read_text())
        self.assertEqual(self.evidence["preserved_predictions"],predictions)
        # Original LPs may violate new links and integrality; these are not their constraints.
        self.assertGreater(self.evidence["runs"]["base_original_lp"]["worst_link_witness"]["violation"],20)
        self.assertLess(self.evidence["max_feasibility_residual"],1e-5)
        self.assertEqual(self.evidence["max_integer_feasibility_residual"],0)


if __name__=="__main__":
    unittest.main()
