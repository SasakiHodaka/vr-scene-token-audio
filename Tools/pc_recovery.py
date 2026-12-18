"""Durable sender journal and replay helpers for pc_receiver deliveries."""
import json
import os
import argparse
from copy import deepcopy
from hashlib import sha256
from pc_receiver import Receiver
from pathlib import Path
from threading import Lock


class RecoveryStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = Lock()
        self.items = {}
        self.validator = Receiver(strict_history=True)
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                self.validator.receive(dict(row, schema="pc-delivery/1"))
                self.items[row["number"]] = row["snapshot"]

    def save(self, snapshot):
        if snapshot.get("schema") != "pc-support/1" or type(snapshot.get("sequence")) is not int:
            raise ValueError("invalid snapshot")
        with self.lock:
            number = len(self.items) + 1
            row = {"number": number, "snapshot": deepcopy(snapshot)}
            candidate = deepcopy(self.validator)
            candidate.receive(dict(row, schema="pc-delivery/1"))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"),allow_nan=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            self.validator = candidate
            self.items[number] = row["snapshot"]
            return {"schema": "pc-delivery/1", **deepcopy(row)}

    def pending_after(self, last_delivery):
        if type(last_delivery) is not int or last_delivery < 0:
            raise ValueError("invalid receiver checkpoint")
        with self.lock:
            if last_delivery > len(self.items):
                raise ValueError("receiver checkpoint is ahead of sender journal")
            return [{"schema": "pc-delivery/1", "number": n, "snapshot": deepcopy(self.items[n])}
                    for n in range(last_delivery+1,len(self.items)+1)]

    def resume(self, ack):
        number = ack["received"]
        deliveries = self.pending_after(number)
        if number and (ack["session_id"],ack["version"]) != (
                self.items[number]["session_id"],self.items[number]["version"]):
            raise ValueError("different receiver checkpoint")
        return deliveries

    def recover(self, receiver, last_delivery):
        """Replay in order; rejects impossible/ahead checkpoints and invalid gaps."""
        if last_delivery != (receiver.delivery or 0):
            raise ValueError("checkpoint disagrees with receiver")
        deliveries = self.resume(receiver.checkpoint())
        results = []
        expected = last_delivery + 1
        for delivery in deliveries:
            if delivery["number"] != expected:
                raise ValueError("sender journal has an unrecoverable delivery gap")
            results.append(receiver.receive(delivery))
            expected += 1
        return results


def replay_journal(path, include_state=False):
    """Validate and replay a saved receiver-delivery journal for PC diagnostics."""
    path=Path(path)
    raw=path.read_bytes()
    store=RecoveryStore(path)
    receiver=Receiver(strict_history=True)
    results=store.recover(receiver,0)
    report={"schema":"pc-delivery-replay/1","integrity":"validated",
            "journal_sha256":sha256(raw).hexdigest(),"delivery_count":len(store.items),
            "replayed_count":len(results),"checkpoint":receiver.checkpoint(),
            "source_provenance":"inherited_from_snapshot; not inferred"}
    if include_state:
        report["restored_state"]=deepcopy(receiver.state)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description="Validate and replay a PC delivery journal")
    parser.add_argument("journal",type=Path)
    parser.add_argument("--include-state",action="store_true",
                        help="include the complete reconstructed receiver state in JSON output")
    parser.add_argument("--output",type=Path,help="write replay report JSON to a file instead of stdout")
    args=parser.parse_args(argv)
    if args.output and (args.output.resolve()==args.journal.resolve() or args.output.exists()):
        parser.error("refusing to overwrite the source journal or an existing report")
    report=replay_journal(args.journal,args.include_state)
    encoded=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(encoded,encoding="utf-8")
        print(json.dumps({key:report[key] for key in
                          ("schema","integrity","journal_sha256","delivery_count","replayed_count")},
                         ensure_ascii=False))
    else:
        print(encoded,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
