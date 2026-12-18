"""Follow-up only: freeze the placement evaluator, replace the test cases."""
from collections import defaultdict
import placement_study as study


def run():
    folder = study.DATA.parent/"conflict-v1"
    source, labels = folder/"cases.json",folder/"answers.json"
    cases = study.json.loads(source.read_bytes())
    pairs = defaultdict(list)
    for c in cases:
        if c["speech"][-1][0] or len({c["attention"],c["ops"][-1][2],c["speech"][0][0]})!=3:
            raise ValueError("targets must be distinct")
        pairs[study.wire(dict(study.project(c,"summary"), id=""))].append(c["ops"][1][2])
    if len(pairs)!=4 or any(len(v)!=2 or v[0]==v[1] for v in pairs.values()):
        raise ValueError("expected four counterexample pairs")
    rows = study.deterministic(cases)
    ai = study.local(cases)
    report = study.evaluate(cases,rows,study.json.loads(labels.read_bytes()),ai)
    report["hashes"] = {p.name:study.sha256(p.read_bytes()).hexdigest()
                        for p in (source,labels,study.Path(study.__file__),study.Path(__file__))}
    dest = study.ROOT/"SceneTokenLogs"/study.datetime.now().strftime("conflict-%Y%m%d-%H%M%S-%f.json")
    dest.write_bytes(study.wire(report))
    print(dest,report["totals"])


if __name__ == "__main__":
    run()
