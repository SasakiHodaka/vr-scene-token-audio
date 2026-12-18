import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import pc_support_loop
import study_task_information as study
from pc_receiver import (Receiver, apply_expert_view_delta, expert_display,
                         make_expert_view_delta, unity_document)
from scene_token_integrated import from_pc_support


class ReceiverTests(unittest.TestCase):
    def test_tool_readiness_survives_four_layer_and_unity_projections(self):
        token = pc_support_loop.capture(study.Trial("tool-projection").observations)
        token["assembly_definition_ref"] = {"definition_id":"tool-kit", "version":"1"}
        token["assembly_progress"] = {
            "schema":"scene-token-assembly-progress/1", "status":"available",
            "definition_id":"tool-kit", "definition_version":"1",
            "ready_steps":[{"phase":"fit","part":"part","mount":"socket",
                             "required_tools":[],"tool_evidence_ids":[]}],
            "tool_blocked_steps":[{"phase":"secure","part":"bolt",
                "reason":"required_tool_state_unobserved", "required_tools":["wrench"],
                "missing_tools":[], "unknown_tools":["wrench"], "evidence_ids":[]}],
            "blocked_steps":[], "invalidated_steps":[], "misattached_steps":[],
            "completed_phases":[]}
        integrated = from_pc_support(token)
        view = expert_display(integrated)
        progress = view["assembly_progress"]["value"]
        self.assertEqual(progress["tool_blocked_steps"][0]["unknown_tools"],
                         ["wrench"])
        unity = unity_document(token, {"positions":{}, "rotation":{}, "attached":{}})
        self.assertEqual(unity["assembly_progress"]["ready_steps"][0]["phase"], "fit")
        self.assertEqual(unity["assembly_progress"]["tool_blocked_steps"][0]["reason"],
                         "required_tool_state_unobserved")

    def test_expert_display_is_projected_from_integrated_token(self):
        token = from_pc_support(pc_support_loop.capture(study.Trial("expert-view").observations))
        view = expert_display(token)
        self.assertEqual(view["schema"], "scene-token-expert-view/1")
        self.assertEqual(view["sequence"], token["identity"]["sequence"])
        self.assertEqual(view["scene"]["status"], "observed")
        self.assertEqual({point["name"] for point in view["scene"]["points"]},
                         {"magnetic-leg", "upper-board"})
        self.assertEqual(view["operation_order"], token["layers"]["history_summary"]["operation_order"])
        self.assertEqual(view["future_work"], token["layers"]["situation_dependent"]["forecast"])
        self.assertNotIn("pc-support/1", json.dumps(view))

    def test_expert_view_delta_applies_keyed_pose_changes_and_rejects_stale_base(self):
        previous = {"schema":"scene-token-expert-view/1", "session_id":"s", "version":"v1",
                    "sequence":1, "scene":{"points":[{"name":"p1","xyz":[0,0,0]},
                                                       {"name":"p2","xyz":[1,0,0]}]},
                    "attachments":{}, "held_parts":[]}
        current = {"schema":"scene-token-expert-view/1", "session_id":"s", "version":"v2",
                   "sequence":2, "scene":{"points":[{"name":"p1","xyz":[0.2,0,0]},
                                                      {"name":"p3","xyz":[2,0,0]}]},
                   "attachments":{"p3":{"attached":True}}, "held_parts":["p3"]}
        delta = make_expert_view_delta(previous, current)
        self.assertEqual(apply_expert_view_delta(previous, delta), current)
        points_delta = delta["changes"]["merge"]["scene"]["merge"]["points"]
        self.assertEqual(points_delta["remove"], ["p2"])
        self.assertEqual([row["name"] for row in points_delta["upsert"]], ["p1", "p3"])
        with self.assertRaises(ValueError):
            apply_expert_view_delta({**previous, "version":"stale"}, delta)

    def test_batch_is_not_packet_loss(self):
        token = pc_support_loop.capture(study.Trial("batch").observations)
        receiver = Receiver()
        def send(number, seq):
            return receiver.receive(dict(schema="pc-delivery/1", number=number, snapshot=dict(token,sequence=seq)))
        send(1,6)
        self.assertEqual(send(2,12)["missing_deliveries"],0)
        with self.assertRaises(ValueError):
            send(2,13)
        self.assertEqual(send(5,15)["missing_deliveries"],2)

    def test_invalid_frame_does_not_advance(self):
        receiver = Receiver()
        token = pc_support_loop.capture(study.Trial("fault").observations)
        self.assertFalse(receiver.receive(token)["resynchronized"])
        for changes in (dict(clock_id="other"), dict(coordinate_frame="other"), dict(at_s=0),
                        dict(valid=False), dict(scene={"points":[dict(name="p",xyz=[0,0,float("nan")])]})):
            with self.assertRaises(ValueError):
                receiver.receive(dict(token, sequence=7, **changes))
        self.assertFalse(receiver.receive(dict(token,sequence=7))["resynchronized"])

    def test_process_can_emit_integrated_contract_sidecar(self):
        trial = study.Trial("integrated-sidecar")
        token = pc_support_loop.capture(trial.observations)
        with tempfile.TemporaryDirectory() as folder:
            integrated_path = Path(folder) / "integrated.json"
            proc = subprocess.Popen([sys.executable, "-X", "utf8", "-B", str(TOOLS / "pc_receiver.py"),
                                     "--integrated-out", str(integrated_path)],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
            raw = json.dumps(token, ensure_ascii=False, separators=(",", ":")) + "\n"
            proc.stdin.write(raw)
            proc.stdin.flush()
            reply = json.loads(proc.stdout.readline())
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=5), 0)
            proc.stdout.close()
            integrated = json.loads(integrated_path.read_text(encoding="utf-8"))
            self.assertEqual(integrated["schema"], "scene-token-integrated/1")
            self.assertEqual(integrated["identity"]["session_id"], token["session_id"])
            self.assertEqual(integrated["layers"]["history_summary"]["operation_order"]["status"], "observed")
            self.assertFalse(reply.get("error"))

    def test_process_faults_and_snapshots(self):
        trial = study.Trial('receiver-test')
        other = study.Trial('other-trial')
        proc = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', str(TOOLS / 'pc_receiver.py')],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        self.addCleanup(proc.kill)
        total = 0
        elapsed = []
        numbers = {}
        def send(token):
            nonlocal total
            number = numbers.setdefault(token["version"],len(numbers)+1)
            envelope = dict(schema="pc-delivery/1",number=number,snapshot=token)
            raw = json.dumps(envelope, ensure_ascii=False, separators=(',', ':')) + '\n'
            total += len(raw.encode('utf-8'))
            start = time.perf_counter()
            proc.stdin.write(raw)
            proc.stdin.flush()
            line = proc.stdout.readline()
            elapsed.append((time.perf_counter() - start) * 1000)
            total += len(line.encode('utf-8'))
            return json.loads(line)
        first = pc_support_loop.capture(trial.observations)
        def expected():
            positions, rotation, attached = {}, {}, {}
            for r in trial.observations:
                p = r.get("object_id")
                if r["kind"] == "pose" and r.get("has_position"):
                    positions[p] = [r["position"][k] for k in "xyz"]
                if r.get("action") == "object_orientation":
                    rotation[p] = json.loads(r["evidence_note"])
                if r.get("action") == "attach":
                    attached[p] = r["target_id"]
                if r.get("action") == "detach":
                    attached.pop(p,None)
            return dict(positions=positions, rotation=rotation, attached=attached)
        self.assertEqual(send(first)["state"], expected())
        self.assertIn('error', send(first))
        trial.command("grab magnetic-leg")
        skipped = pc_support_loop.capture(trial.observations)
        numbers[skipped["version"]] = 2
        trial.command("move 1 1 0")
        current = pc_support_loop.capture(trial.observations)
        result = send(current)
        self.assertEqual(result["skipped_observations"], current["sequence"]-first["sequence"]-1)
        self.assertTrue(result['resynchronized'])
        self.assertEqual(result["missing_deliveries"],1)
        self.assertEqual(result["state"], expected())
        self.assertIn('error', send(skipped))
        self.assertIn('error', send(pc_support_loop.capture(other.observations)))
        # The rejected trial has its own sender sequence.
        numbers.popitem()
        start = time.perf_counter()
        for i in range(100):
            trial.command("rotate "+str(i) if i < 99 else "mount leg-socket")
            current = pc_support_loop.capture(trial.observations)
            response = send(current)
            self.assertEqual(response["missing_deliveries"],0)
            self.assertEqual(response["state"], expected())
        duration = time.perf_counter() - start
        print(f'process: messages=105 bytes={total} capture+roundtrip_hz={100/duration:.1f} '
              f'roundtrip_mean_ms={sum(elapsed)/len(elapsed):.3f} max_ms={max(elapsed):.3f}')
        proc.stdin.close()
        self.assertEqual(proc.wait(timeout=5), 0)
        proc.stdout.close()


if __name__ == '__main__':
    unittest.main()
