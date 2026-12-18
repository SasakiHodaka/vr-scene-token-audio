import sys
import json
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pc_support_loop as loop
from incremental_f2_history import IncrementalF2History
from incremental_observation_packet import IncrementalObservationPacket
from pc_rework_trial import Trial
import study_task_information as study


class IncrementalF2HistoryTests(unittest.TestCase):
    def test_each_increment_matches_full_history_projection(self):
        trial = Trial("incremental-f2-parity")
        projection = IncrementalObservationPacket()
        f2 = IncrementalF2History()
        consumed = 0

        def compare_current():
            nonlocal consumed
            rows = trial.observations
            suffix = rows[consumed:]
            packet = projection.append(suffix)
            incremental = f2.append(suffix, packet)
            consumed = len(rows)
            reference_packet = study.produce(rows, {})
            reference = loop.capture(rows, packet=reference_packet)["f2"]
            actual = loop.capture(rows, packet=packet, f2_state=incremental)["f2"]
            self.assertEqual(actual, reference, f"F2 mismatch at sequence {len(rows)}")

        compare_current()
        for command in ("grab magnetic-leg", "mount board-slot", "ask これが入らない",
                        "release", "grab magnetic-leg", "rotate 90", "mount leg-socket",
                        "wait 12"):
            trial.command(command)
            compare_current()

    def test_gap_clears_held_state_and_suppresses_history_spine(self):
        trial = Trial("incremental-f2-gap")
        trial.command("grab magnetic-leg")
        projection = IncrementalObservationPacket()
        f2 = IncrementalF2History()
        packet = projection.append(trial.observations)
        before = f2.append(trial.observations, packet)
        self.assertIn("magnetic-leg", before["speech_context"]["held_parts"])

        trial.emit("gap", reason="injected-observation-gap")
        suffix = trial.observations[len(trial.observations)-1:]
        packet = projection.append(suffix)
        after = f2.append(suffix, packet)
        reference = loop.capture(trial.observations, packet=study.produce(trial.observations, {}))["f2"]
        self.assertEqual(after, reference)
        self.assertEqual(after["target_order"], {})
        self.assertEqual(after["speech_context"]["held_parts"], {})

    def test_order_tail_is_bounded_while_complete_counts_continue(self):
        f2 = IncrementalF2History()
        state = None
        for sequence in range(1, 301):
            row = {"session_id":"long-f2", "clock_id":"clock", "coordinate_frame":"world",
                   "sequence":sequence, "event_id":f"long-f2/{sequence}",
                   "observed_at_s":sequence / 10, "kind":"operation", "known":True,
                   "action":"grab", "object_id":"part-A", "target_id":"target-A"}
            packet = {"metadata":{"session_id":"long-f2", "clock_id":"clock"},
                      "tokens":[{"index":sequence, "at_s":row["observed_at_s"],
                                 "snapshot":{"last_sequence":sequence,"observation_gap":False}}]}
            state = f2.append([row], packet)
        spine = state["target_order"]["part-A"]
        self.assertEqual(len(spine["targets"]), 256)
        self.assertEqual(spine["range"], [45, 300])
        counts = state["operation_counts"]
        self.assertEqual(counts["grabs_by_part"], {"part-A":300})
        self.assertEqual(counts["coverage"]["through_sequence"], 300)

    def test_unknown_target_ids_do_not_create_a_target_order_spine(self):
        f2 = IncrementalF2History()
        rows = [{"session_id":"unknown-target", "clock_id":"clock", "coordinate_frame":"world",
                 "sequence":sequence, "event_id":f"unknown-target/{sequence}",
                 "observed_at_s":sequence / 10, "kind":"operation", "known":True,
                 "action":action, "object_id":"part-A", "target_id":target}
                for sequence, action, target in ((1, "grab", ""), (2, "release", None),
                                                 (3, "attach", ""))]
        rows.append({"session_id":"unknown-target", "clock_id":"clock", "coordinate_frame":"world",
                     "sequence":4, "event_id":"unknown-target/4", "observed_at_s":0.4,
                     "kind":"native", "known":True, "action":"attachment_rejected",
                     "object_id":"part-A", "target_id":"unknown"})
        packet = {"metadata":{"session_id":"unknown-target", "clock_id":"clock"},
                  "tokens":[{"index":4, "at_s":0.4,
                              "snapshot":{"last_sequence":4,"observation_gap":False}}]}
        state = f2.append(rows, packet)
        self.assertEqual(state["target_order"], {})
        self.assertIsNone(state["version"])
        self.assertEqual(state["operation_counts"]["action_counts_by_part"]["part-A"],
                         {"grab":1,"release":1,"attach":1})
        self.assertIsNone(state["speech_context"]["latest_rejection"]["target_id"])

    def test_checkpoint_restore_normalizes_legacy_blank_target_ids(self):
        reducer = IncrementalF2History()
        rows = [{"session_id":"legacy-target", "clock_id":"clock", "coordinate_frame":"world",
                 "sequence":sequence, "event_id":f"legacy-target/{sequence}",
                 "observed_at_s":sequence / 10, "kind":"operation", "known":True,
                 "action":"attach", "object_id":"part-A", "target_id":target}
                for sequence, target in ((1, "socket-A"), (2, ""), (3, "unknown"),
                                         (4, "not_applicable"))]
        rows.append({"session_id":"legacy-target", "clock_id":"clock", "coordinate_frame":"world",
                     "sequence":5, "event_id":"legacy-target/5", "observed_at_s":0.5,
                     "kind":"native", "known":True, "action":"attachment_rejected",
                     "object_id":"part-A", "target_id":""})
        packet = {"metadata":{"session_id":"legacy-target", "clock_id":"clock"},
                  "tokens":[{"index":5, "at_s":0.5,
                              "snapshot":{"last_sequence":5,"observation_gap":False}}]}
        reducer.append(rows, packet)
        checkpoint = json.loads(json.dumps(reducer.to_checkpoint()))
        checkpoint["target_order"]["part-A"][1][0] = ""
        checkpoint["target_order"]["part-A"][2][0] = "unknown"
        checkpoint["target_order"]["part-A"][3][0] = "not_applicable"
        checkpoint["rejections"][0]["target_id"] = ""
        restored = IncrementalF2History.from_checkpoint(checkpoint)
        restored_state = restored.append([], packet)
        self.assertEqual(restored_state["target_order"]["part-A"]["targets"],
                         ["socket-A", None, None, None])
        self.assertIsNone(restored_state["speech_context"]["latest_rejection"]["target_id"])

    def test_checkpoint_json_restore_matches_state_and_continues_after_restart(self):
        reducer = IncrementalF2History()

        def update(sequence, kind="operation", known=True):
            row = {"session_id":"restart-f2", "clock_id":"clock", "coordinate_frame":"world",
                   "sequence":sequence, "event_id":f"restart-f2/{sequence}",
                   "observed_at_s":sequence / 10, "kind":kind, "known":known,
                   "action":"grab" if kind == "operation" else None,
                   "object_id":"part-A", "target_id":"target-A"}
            packet = {"metadata":{"session_id":"restart-f2", "clock_id":"clock"},
                      "tokens":[{"index":sequence, "at_s":row["observed_at_s"],
                                 "snapshot":{"last_sequence":sequence,
                                             "observation_gap":not known}}]}
            return row, packet

        for sequence in range(1, 21):
            row, packet = update(sequence, kind="gap", known=False) if sequence == 11 else update(sequence)
            reducer.append([row], packet)

        checkpoint = json.loads(json.dumps(reducer.to_checkpoint()))
        restored = IncrementalF2History.from_checkpoint(checkpoint)
        current_packet = update(20)[1]
        self.assertEqual(restored.append([], current_packet), reducer.append([], current_packet))
        self.assertFalse(restored.history_complete)
        self.assertEqual(restored.event_chain, reducer.event_chain)

        row, packet = update(21)
        resumed_state = restored.append([row], packet)
        continuous_state = reducer.append([row], packet)
        self.assertEqual(resumed_state, continuous_state)
        self.assertIsNone(resumed_state["operation_counts"])
        self.assertEqual(resumed_state["target_order"], {})

    def test_ten_thousand_operation_batch_survives_checkpoint_and_resume(self):
        reducer = IncrementalF2History()
        rows = [{"session_id":"long-restart", "clock_id":"clock", "coordinate_frame":"world",
                 "sequence":sequence, "event_id":f"long-restart/{sequence}",
                 "observed_at_s":sequence / 100, "kind":"operation", "known":True,
                 "action":"grab" if sequence % 2 else "release", "object_id":"part-A",
                 "target_id":"target-A"} for sequence in range(1, 10001)]
        packet = {"metadata":{"session_id":"long-restart", "clock_id":"clock"},
                  "tokens":[{"index":10000, "at_s":rows[-1]["observed_at_s"],
                             "snapshot":{"last_sequence":10000,"observation_gap":False}}]}
        state = reducer.append(rows, packet)
        self.assertEqual(state["operation_counts"]["action_counts_by_part"]["part-A"],
                         {"grab":5000,"release":5000})
        self.assertEqual(state["target_order"]["part-A"]["range"], [9745, 10000])

        restored = IncrementalF2History.from_checkpoint(json.loads(json.dumps(reducer.to_checkpoint())))
        next_row = {**rows[-1], "sequence":10001, "event_id":"long-restart/10001",
                    "observed_at_s":100.01, "action":"grab"}
        next_packet = {"metadata":{"session_id":"long-restart", "clock_id":"clock"},
                       "tokens":[{"index":10001,"at_s":100.01,
                                  "snapshot":{"last_sequence":10001,"observation_gap":False}}]}
        restored_state = restored.append([next_row], next_packet)
        expected = reducer.append([next_row], next_packet)
        self.assertEqual(restored_state, expected)
        self.assertEqual(restored_state["operation_counts"]["grabs_by_part"]["part-A"], 5001)

    def test_operation_tail_limit_is_configurable_and_checkpointed(self):
        reducer = IncrementalF2History(tail_limit=10)
        rows = [{"session_id":"config-f2", "clock_id":"clock", "coordinate_frame":"world",
                 "sequence":sequence, "event_id":f"config-f2/{sequence}",
                 "observed_at_s":sequence / 10, "kind":"operation", "known":True,
                 "action":"move", "object_id":"part-A", "target_id":"target-A"}
                for sequence in range(1, 21)]
        packet = {"metadata":{"session_id":"config-f2", "clock_id":"clock"},
                  "tokens":[{"index":20,"at_s":2,
                             "snapshot":{"last_sequence":20,"observation_gap":False}}]}
        state = reducer.append(rows, packet)
        self.assertEqual(state["target_order_scope"], "per_part_tail/10")
        self.assertEqual(state["target_order"]["part-A"]["range"], [11, 20])
        restored = IncrementalF2History.from_checkpoint(json.loads(json.dumps(reducer.to_checkpoint())))
        self.assertEqual(restored.tail_limit, 10)
        self.assertEqual(restored.append([], packet), state)


if __name__ == "__main__":
    unittest.main()
