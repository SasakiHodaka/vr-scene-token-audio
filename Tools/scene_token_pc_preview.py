"""Export a self-contained PC preview from a local Scene Token JSON file."""
import argparse
import json
from html import escape
from pathlib import Path

from unity_observation_pipeline import Receiver, deliver, encode, load_json


STATE_LABELS = {"not_started": "未開始", "started": "開始", "completed": "完了"}
OBSERVATION_LABELS = {"unobserved": "未観測", "unknown": "不明",
                      "not_applicable": "該当なし", "conflict": "矛盾"}


def evidence_detail(receiver, event_id):
    observation = receiver.evidence.get(event_id)
    if observation is None:
        return f"<code>{escape(event_id)}</code>（元の観測が欠落）"
    content = escape(json.dumps(observation, ensure_ascii=False, indent=2))
    return f"<details><summary><code>{escape(event_id)}</code></summary><pre>{content}</pre></details>"


def render_preview(receiver, stale_after_s, *, live_history=None, comparison=False, skipped_updates=()):
    def row(*cells):
        return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"

    gap = receiver.snapshot["observation_gap"]
    missing = (sorted(set(range(receiver.tokens[-1]["index"] + 1)) - {t["index"] for t in receiver.tokens})
               if live_history is None else [])
    # Age is relative to the saved replay cursor, not the wall clock.
    def freshness(at):
        if gap or missing:
            return "欠落あり"
        if at is None:
            return "不明"
        return "古い" if receiver.at - at > stale_after_s else "最新"

    stages = []
    for process_id, cell in sorted(receiver.snapshot["process_states"].items()):
        answer = receiver.query({"kind": "state", "domain": "process", "entity": process_id, "field": "state"})
        state = STATE_LABELS.get(answer["value"], OBSERVATION_LABELS.get(answer.get("observation_status"), "不明"))
        basis = "<br>".join(evidence_detail(receiver, eid) for eid in answer["evidence_ids"])
        if not basis:
            basis = "確認できる根拠なし"
            if gap:
                basis += "。欠落前の観測 → " + evidence_detail(receiver, cell["evidence_id"])
        label = freshness(cell["observed_at_s"]) if answer["status"] == "known" or gap or missing else "不明"
        stages.append(row(escape(process_id), state, label, basis))
    if not stages:
        stages.append('<tr><td colspan="4">工程の観測なし</td></tr>')

    operations = {}
    for event_id, event in receiver.evidence.items():
        if event.get("kind") == "operation":
            operations[event_id] = event
    actions = [
        row(escape(event["action"]), escape(event["object_id"]), f'{event["observed_at_s"]:.3f}',
            evidence_detail(receiver, event_id))
        for event_id, event in sorted(operations.items(), key=lambda pair: pair[1]["sequence"])
    ]
    if not actions:
        actions.append('<tr><td colspan="4">確認できる操作イベントなし</td></tr>')

    speech_ids = {
        event["utterance_id"] for event in receiver.evidence.values()
        if event.get("kind") == "speech" and event.get("utterance_id")
    }
    speech_ids.update(
        relation["source"] for relation in receiver.snapshot["relations"].values()
        if relation["kind"] in ("refers_to", "refers_to_part")
    )
    speech_parts = []
    part_status = {"unknown": "不明", "unavailable": "欠落あり", "stale": "期限切れ", "ambiguous": "候補が複数"}
    for utterance in sorted(speech_ids):
        answer = receiver.query({"kind": "speech_part", "speech": utterance})
        part = answer["value"] if answer["status"] == "known" else part_status[answer["status"]]
        context = receiver.query({"kind": "speech_context", "speech": utterance})
        value = context["value"]
        status = (f"話者 {value['speaker_id']} / 工程 {value['process_id']}" if value else
                  "複合照会を保留（話者・対象・工程の根拠を確認）")
        roots = sorted(set(answer["evidence_ids"] + context["evidence_ids"]))
        evidence = "<br>".join(evidence_detail(receiver, eid) for eid in roots)
        speech_parts.append(row(escape(utterance), escape(part) + "<br>" + escape(status),
                                evidence or "確認できる根拠なし"))
    if not speech_parts:
        speech_parts.append('<tr><td colspan="3">発話対象の観測なし</td></tr>')

    notices = []
    if live_history is not None:
        first, skipped = live_history
        notices.append("ライブ表示は最新区間で復元します。全操作履歴の照会は保留します。")
        if first > 0:
            notices.append(f"初回受理より前の区間：0–{first - 1}。")
        if skipped:
            ranges = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in skipped)
            notices.append(f"受理時に飛んだ区間：{ranges}。")
    if skipped_updates:
        ranges = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in skipped_updates)
        notices.append(f"未受信の更新 {ranges}。操作履歴に欠落があります。")
    connections = []
    for state_key in sorted(receiver.snapshot["state_end"]):
        domain, object_id, field = json.loads(state_key)
        if (domain, field) != ("attachment", "connection"):
            continue
        answer = receiver.query({"kind": "state", "domain": domain, "entity": object_id, "field": field})
        value = answer["value"]
        label = (OBSERVATION_LABELS.get(answer.get("observation_status"), "保留") if value is None else
                 "取付中" if value["attached"] else "取外し済み")
        target = value["target_id"] if value else None
        cell = receiver.snapshot["state_end"][state_key]
        roots = answer["evidence_ids"] or [cell["evidence_id"]]
        basis = "<br>".join(evidence_detail(receiver, eid) for eid in roots)
        connections.append(row(escape(object_id), label, escape(target or "—"), basis))
    attachment_table = (
        '<section><h2>観測された部品の接続状態</h2>'
        '<p>記録で確認できた部品を表示します。作業全体の取付部品数は部品範囲の確認が必要です。</p>'
        '<table><thead><tr><th>部品ID</th><th>接続状態</th><th>取付先</th><th>根拠</th></tr></thead>'
        f'<tbody>{"".join(connections)}</tbody></table></section>' if connections else ""
    )
    judgment_form = (
        '<section><h2>受信済み情報から判断する</h2><form action="/judgment">'
        '<input type="hidden" name="format" value="html"><label>照会 <select name="q">'
        + "".join(f'<option value="Q{i}">Q{i} {label}</option>' for i, label in enumerate(
            ("取付済み部品", "取付先", "再取付", "不足部品", "質問対象", "質問対象工程", "質問時の操作", "指示後の操作"), 7))
        + '</select></label> <label>部品ID <input name="part"></label> '
          '<label>発話ID <input name="utterance"></label> '
          '<label>指示イベントID <input name="instruction_event"></label> '
          '<label>作業者ID <input name="actor"></label> '
          '<label>根拠 <select name="evidence"><option value="records">元レコード</option><option value="ids">ID</option></select></label> '
          '<label>比較モード <select name="mode"><option value="purpose">目的別（通常）</option>'
          '<option value="state">状態</option><option value="events">履歴</option>'
          '<option value="fixed">固定統合</option><option value="dynamic">動的抽出</option></select></label> '
          '<button>判断する</button></form></section>'
    ) if live_history is not None else ""
    if comparison:
        judgment_form += '<p><a href="composition.html">Scene Tokenの構成比較を開く</a></p>'
    if gap:
        notices.append("観測の欠落あり。現在の工程状態は不明として表示。")
    if missing:
        notices.append("未受信区間：" + ", ".join(map(str, missing)) + " 秒。操作履歴は部分表示。")
    notice = " ".join(notices) or "観測・受信の欠落報告なし。"
    return f"""<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scene Token PCプレビュー</title>
<style>
body{{font:16px system-ui,sans-serif;color:#18334c;background:#f2f6fa;margin:0}}
main{{max-width:1080px;margin:auto;padding:32px 20px}}
section{{background:white;padding:20px;margin:20px 0;border:1px solid #d4dfe9}}
table{{width:100%;border-collapse:collapse;text-align:left}}
th,td{{padding:10px;border-bottom:1px solid #d4dfe9;vertical-align:top}}
summary{{cursor:pointer;color:#175797;overflow-wrap:anywhere}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef4fa;padding:10px}}
</style>
<main><h1>Scene Token PCプレビュー</h1>
<p>セッション <code>{escape(receiver.meta['session_id'])}</code> · 再生時点 {receiver.at} 秒</p>
<p>{escape(notice)}</p><p>鮮度は再生時点と観測時刻の差で表示（閾値 {stale_after_s:g} 秒）。</p>
{attachment_table}
{judgment_form}
<section><h2>工程状態</h2><table>
<thead><tr><th>工程ID</th><th>状態</th><th>データの状態</th><th>工程状態の根拠ID</th></tr></thead>
<tbody>{''.join(stages)}</tbody></table></section>
<section><h2>発話の対象部品</h2><table>
<thead><tr><th>発話ID</th><th>対象部品</th><th>対象指定の根拠ID</th></tr></thead>
<tbody>{''.join(speech_parts)}</tbody></table></section>
<section><h2>操作イベント</h2><table>
<thead><tr><th>操作</th><th>対象部品</th><th>観測時刻（秒）</th><th>操作の根拠ID</th></tr></thead>
<tbody>{''.join(actions)}</tbody></table></section></main></html>"""


def render_comparison(report, legacy_reports=None):
    data = json.dumps({**report, "related_reports": legacy_reports or {}},
                      ensure_ascii=False).replace("<", "\\u003c")
    return """<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scene Token 構成比較</title>
<style>
body{font:16px system-ui,sans-serif;margin:0;background:#f2f6fa;color:#18334c}
main{max-width:1180px;margin:auto;padding:26px 20px}
section{background:white;padding:20px;margin:16px 0;border:1px solid #d4dfe9;border-radius:8px}
h1{margin-bottom:8px} label{display:inline-block;margin:8px 16px 8px 0}
select{font:inherit;padding:6px;max-width:100%} table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:10px;border-bottom:1px solid #d4dfe9;vertical-align:top}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.85em;max-height:300px;overflow:auto}
summary{cursor:pointer} .scroll{overflow-x:auto} .hold{color:#903c12}.known{color:#165740}
</style>
<main><a href="pc-preview.html">収録のPCプレビュー</a>
<h1>Scene Token 構成比較</h1><p id="source"></p>
<section><label>判断要求 <select id="case"></select></label>
<label>受信条件 <select id="condition"></select></label>
<label>比較方式 <select id="group"><option value="C">C1〜C6</option><option value="without">除去比較</option><option value="mask">組合せ比較</option></select></label>
<details><summary>照会・観測境界・要求の記録</summary><pre id="request"></pre></details></section>
<section class="scroll"><table>
<thead><tr><th>構成</th><th>含む情報</th><th>判断・保留理由</th><th>根拠・選択理由</th><th>Token JSON</th><th>ローカル処理時間</th></tr></thead>
<tbody id="rows"></tbody></table><p id="empty"></p></section>
<section id="speech-relations" hidden><h2>発話対象の関係表現</h2><div id="speech-relation-results"></div></section>
<section id="publication" hidden><h2>発行間隔・生成契機・保持方式</h2>
<p>操作・工程記録の完全受信を前提とした再生。観測から発行までの待ち時間を表示します。</p>
<div id="publication-results"></div></section>
<p id="downloads"><a href="composition.json">全比較のJSON</a></p>
</main><script id="report" type="application/json">""" + data + """</script>
<script>
const report = JSON.parse(document.getElementById('report').textContent);
const element = id => document.getElementById(id);
const questions = {'progress':'工程進捗','operations':'操作履歴','reattach':'再取付',
  'speech-target':'発話対象','speech-context':'発話時点の作業','join':'途中参加','position':'部品位置'};
const content = {space:'空間',operation:'動作',work:'作業状態',speech:'発話',relations:'関係',history:'履歴'};
const coverage = {F:'F 全区間',W:'W 最新区間のみ',R:'R 中間欠落'};
const state = {completed:'工程完了',started:'工程開始',not_started:'工程未開始'};
function holdReason(reason) {
  if (!reason) return '理由未記録';
  if (reason.startsWith('missing-content:')) return '情報区分が不足 · ' +
    reason.split(':')[1].split(',').map(field => content[field]).join('・');
  return ({'whole-recorded-history-unavailable':'必要な履歴区間が未受信',
    'unique-speech-start-required':'発話開始マーカーを一意に確認できない',
    'not-observed':'対象の観測なし','observed-value-unknown':'観測値が不明',
    'observations-conflict':'観測が矛盾','source-observation-gap':'収録元に欠測あり',
    'root-record-missing':'元の観測レコードが未受信'})[reason] || reason;
}
const pretty = value => JSON.stringify(value, null, 2);
function options(node, values, label) {
  const previous = node.value;
  node.replaceChildren(...[...new Set(values)].map(value => new Option(label(value), value)));
  if ([...node.options].some(option => option.value === previous)) node.value = previous;
}
function details(title, value) {
  const block = document.createElement('details');
  const summary = document.createElement('summary');
  const pre = document.createElement('pre');
  summary.textContent = title;
  pre.textContent = pretty(value);
  block.append(summary, pre);
  return block;
}
function render() {
  const cases = report.rows.filter(row => row.case === element('case').value);
  options(element('condition'), cases.map(row => row.condition), id => coverage[id]);
  const selected = cases.filter(row => row.condition === element('condition').value);
  const first = selected[0];
  element('request').textContent = first ? pretty({boundary: first.at, lost: first.lost,
    request: first.request, context: first.context}) : '';
  const group = element('group').value;
  const rows = selected.filter(row => group === 'without' ? row.composition === 'C5' ||
    row.composition.startsWith(group) : row.composition.startsWith(group));
  element('rows').replaceChildren(...rows.map(row => {
    const tr = document.createElement('tr');
    tr.insertCell().textContent = row.composition;
    tr.insertCell().textContent = row.fields.map(field => content[field]).join('・') || '共通メタ情報のみ';
    const status = tr.insertCell();
    status.className = row.answer.status;
    status.textContent = row.answer.status === 'known'
      ? state[row.answer.value] || '回答あり' : '保留 · ' + holdReason(row.answer.reason);
    if (row.answer.status === 'known') status.append(details('回答内容', row.answer.value));
    if (row.score) {
      const score = document.createElement('p');
      score.textContent = '注釈との照合 · ' + row.score;
      status.append(score);
    }
    tr.insertCell().append(details('観測根拠 ' + row.answer.evidence_ids.length + '件',
      {ids: row.answer.evidence_ids, records: row.answer.records}), details('構成選択', row.selection));
    if (row.required_root_retention) {
      const {retained, required} = row.required_root_retention;
      tr.cells[3].append(document.createTextNode('必要根拠 ' + retained + ' / ' + required + ' 件'));
    }
    tr.insertCell().textContent = row.bytes.toLocaleString('ja') + ' B';
    tr.insertCell().textContent = row.processing_ns == null ? '—' :
      (row.processing_ns / 1e6).toLocaleString('ja', {maximumFractionDigits: 3}) + ' ms';
    return tr;
  }));
  element('empty').textContent = rows.length ? '' : 'この比較の出力はありません。';
  const relation = report.speech_relation_alternatives?.find(row =>
    row.case === element('case').value && row.condition === element('condition').value);
  element('speech-relations').hidden = !relation;
  if (relation) {
    const kinds = {'direct-relation':'発話 → 部品', 'relation-path':'発話 → 工程 → 部品'};
    element('speech-relation-results').replaceChildren(...Object.entries(kinds).map(([kind, title]) => {
      const candidate = relation.candidates[kind];
      return details(title, candidate ? {部品:candidate.value, 根拠:candidate.evidence.ids} :
        {不採用理由:relation.rejected[kind] || relation.rejected.all || relation.speech_target_reason});
    }));
  }
}
element('source').textContent = 'セッション ' + report.session_id + ' ／ ' +
  report.declared_evidence_kind + ' ／ ' + report.execution_mode;
options(element('case'), report.rows.map(row => row.case), id => {
  const row = report.rows.find(item => item.case === id);
  return questions[row.request.question] + ' · ' + id;
});
for (const id of ['case', 'condition', 'group']) element(id).addEventListener('change', render);
render();
for (const [kind, file] of Object.entries(report.related_reports)) {
  const link = document.createElement('a');
  link.href = file;
  link.textContent = ({basic:'Q1〜Q6',compound:'Q7〜Q14',attachment:'接続状態の代替表現',
    ablation:'状態・イベント・関係・メタ情報・外部参照の比較'})[kind];
  element('downloads').append(' ／ ', link);
}
if (report.publication) {
  const {granularity, integrated, sensitivity} = report.publication;
  element('publication').hidden = false;
  const table = document.createElement('table');
  const header = table.createTHead().insertRow();
  for (const name of ['生成契機 / 保持形式', '発行回数', 'JSON', '工程の最大待ち', '操作の最大待ち']) {
    const cell = document.createElement('th');
    cell.textContent = name;
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of integrated.candidates) {
    const tr = body.insertRow();
    for (const value of [row.id, row.frames, row.json_bytes + ' B',
      row.process_max_wait_ms + ' ms', row.operation_max_wait_ms + ' ms']) tr.insertCell().textContent = value;
  }
  const results = element('publication-results');
  results.append(table, details('時間粒度の比較', granularity.rows),
    details('要求を満たす構成と選択理由', integrated.decisions));
  if (sensitivity) results.append(details('通知頻度の感度分析（追加通知は合成）',
    sensitivity.map(trial => ({shape: trial.shape, added: trial.synthetic_additions,
      candidates: trial.result.candidates, decisions: trial.result.decisions}))));
}
</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("token", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--at", type=int, help="Token boundary in seconds (default: final)")
    parser.add_argument("--stale-after", type=float, default=5)
    args = parser.parse_args()
    if not 0 <= args.stale_after < float("inf"):
        parser.error("--stale-after must be finite and nonnegative")
    packet = load_json(args.token.read_bytes())
    if "delivery" not in packet:
        cursor = args.at if args.at is not None else len(packet["tokens"]) - 1
        packet = deliver(packet, "F", cursor)
    elif args.at is not None:
        parser.error("--at can only be used with an undelivered Token stream")
    args.output.write_text(render_preview(Receiver(encode(packet)), args.stale_after), encoding="utf-8")


if __name__ == "__main__":
    main()
