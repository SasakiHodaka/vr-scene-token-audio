"""Goal and actor policies over visible attributes; Unity adjudicates actions."""

from dataclasses import dataclass
from math import dist, inf


@dataclass(frozen=True)
class Persona:
    goal: str = "作業台の部品で組立を進める"
    selection_rank: int = 0
    placement_limit: int = 1
    alignment_error_m: float = 0.0
    question: str = "これはどこに付けるの？"
    rework_after_attachment: bool = False
    connector_knowledge: bool = True
    goal_connector_tag: str | None = None
    retry_limit: int = 0
    connector_goals: tuple[str, ...] = ()
    sdk_goal_phase_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.retry_limit) is not int or self.retry_limit < 0:
            raise ValueError("retry_limit must be a nonnegative integer")
        if (not isinstance(self.connector_goals, (list, tuple))
                or any(not isinstance(tag, str) or not tag.strip() for tag in self.connector_goals)
                or (self.goal_connector_tag is not None and self.connector_goals)):
            raise ValueError("Supply either a single connector goal or an ordered list")
        if (not isinstance(self.sdk_goal_phase_ids, (list, tuple))
                or (self.sdk_goal_phase_ids and len(self.sdk_goal_phase_ids) != len(self.connector_goals))
                or any(not isinstance(phase, str) or not phase.strip() for phase in self.sdk_goal_phase_ids)):
            raise ValueError("SDK phase gates must match the ordered connector goals")


def point_distance(source, target):
    positions = [point.get("position") for point in (source, target)]
    if not all(isinstance(position, dict) and all(axis in position for axis in "xyz")
               for position in positions):
        return inf
    return dist(*(tuple(position[axis] for axis in "xyz") for position in positions))


def matching_ports(source, target):
    return bool(set(source["tags"]).intersection(target["accepts"])
                and set(target["tags"]).intersection(source["accepts"]))


def compatible_pairs(view, excluded=(), *, connector_knowledge=True):
    parts = {part["id"]: part for part in view["visibleParts"]}
    points = [point for point in view["visiblePoints"] if not point["occupied"]]
    counts = {part: sum(point["partId"] == part for point in points) for part in parts}
    return sorted(
        ((source, target) for source in points for target in points
         if source["partId"] != target["partId"] and source["partId"] not in excluded
         and (not connector_knowledge or matching_ports(source, target))),
        key=lambda pair: (counts[pair[0]["partId"]], pair[0]["partId"], pair[0]["id"], pair[1]["id"]),
    )


def choices_for(view, excluded, *, connector_knowledge=True):
    # Each visible part gets one entry independent of how many target points it has.
    choices = {}
    for source, target in compatible_pairs(view, excluded, connector_knowledge=connector_knowledge):
        choices.setdefault(source["partId"], (source, target))
    return choices


def choose_part(choices, persona):
    if persona.goal_connector_tag is not None:
        scores = {part: point_distance(*pair) for part, pair in choices.items()}
        nearest = min(scores.values(), default=inf)
        candidates = [part for part, score in scores.items() if score == nearest]
        return candidates[0] if len(candidates) == 1 else None
    return list(choices)[persona.selection_rank % len(choices)] if choices else None


def goal_choices(view, excluded, persona):
    if persona.goal_connector_tag is None:
        return choices_for(view, excluded, connector_knowledge=persona.connector_knowledge)
    if not persona.connector_knowledge:
        return {}
    choices = {}
    for source, target in compatible_pairs(view, excluded):
        if persona.goal_connector_tag not in target["tags"]:
            continue
        part = source["partId"]
        if part not in choices or point_distance(source, target) < point_distance(*choices[part]):
            choices[part] = source, target
    return choices


def goal_question(persona, view, part):
    label = next((candidate["label"] for candidate in view["visibleParts"] if candidate["id"] == part), None)
    return f"{label}はどこに取り付ければよいですか？" if label else persona.question


def goal_destination(persona, source, destinations):
    matches = [point for point in destinations if persona.goal_connector_tag in point["tags"]]
    closest = min((point_distance(source, point) for point in matches), default=inf)
    closest_points = [point for point in matches if point_distance(source, point) == closest]
    return closest_points[0] if len(closest_points) == 1 else None


def choose_guidance(question, knowledge=None):
    if question and question.get("intent") == "ask_progress":
        return "progress_check"
    if question and question.get("intent") == "ask_part_location":
        return "search_hint"
    if question and question.get("intent") == "ask_orientation" and question.get("target"):
        return "orientation_hint"
    if question and question.get("target"):
        return "geometry_hint"
    return "clarify"


GUIDANCE = {
    "geometry_hint": "部品と取付口の形状を比較してみよう。",
    "clarify": "どの部品について質問していますか？",
    "progress_check": "現在の工程と未完了の操作を確認しましょう。",
    "search_hint": "作業台の見えていない範囲を確認しましょう。",
    "orientation_hint": "部品と取付口の向きを見比べましょう。",
}
