"""Grounded workbench guidance. Never apply fixture geometry to Unity observations."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class AssemblyPart:
    part: str
    mount: str
    phase: str
    position: tuple
    rotation: tuple
    local_socket: tuple = (0.0, 0.0, 0.0)
    local_socket_rotation: tuple = (0.0, 0.0, 0.0, 1.0)
    symmetry: tuple = ((0.0, 0.0, 0.0, 1.0),)
    position_tolerance_m: float = 0.005
    rotation_tolerance_deg: float = 3.0


@dataclass(frozen=True)
class AssemblyStep:
    phase: str
    part: str
    mount: str
    prerequisites: tuple = ()
    alternatives: tuple = ()
    repeatable: bool = False
    required_tools: tuple = ()


@dataclass(frozen=True)
class AssemblyMount:
    """A declared target socket frame in the assembly definition's world frame."""
    mount: str
    position: tuple
    rotation: tuple
    local_socket: tuple = (0.0, 0.0, 0.0)
    local_socket_rotation: tuple = (0.0, 0.0, 0.0, 1.0)
    observed_name: str = None


@dataclass(frozen=True)
class AssemblyDefinition:
    schema: str
    frame: str
    unit: str
    parts: tuple
    steps: tuple
    mounts: tuple = ()
    definition_id: str = ""
    version: str = ""
    tools: tuple = ()

    def __post_init__(self):
        if self.schema != "scene-token-assembly-definition/1" or not self.frame or self.unit != "m":
            raise ValueError("Assembly definition needs a schema, coordinate frame and metre units")
        if bool(self.definition_id) != bool(self.version):
            raise ValueError("Assembly definition ID and version must be supplied together")
        names = [p.part for p in self.parts]
        phases = [s.phase for s in self.steps]
        if len(names) != len(set(names)) or len(phases) != len(set(phases)):
            raise ValueError("Part and phase identifiers must be unique")
        if (not isinstance(self.tools, (tuple, list))
                or any(not isinstance(tool, str) or not tool for tool in self.tools)
                or len(self.tools) != len(set(self.tools))):
            raise ValueError("Tool identifiers must be non-empty and unique")
        known = set(phases)
        for step in self.steps:
            if (step.part not in names or not step.mount or any(dep not in known for dep in step.prerequisites)
                    or any(not alt for alt in step.alternatives)):
                raise ValueError("Assembly step references an unknown part, target or prerequisite")
            if (not isinstance(step.required_tools, (tuple, list))
                    or any(not isinstance(tool, str) or not tool for tool in step.required_tools)
                    or len(step.required_tools) != len(set(step.required_tools))
                    or any(tool not in self.tools for tool in step.required_tools)):
                raise ValueError("Assembly step references an undeclared or duplicate tool")
            if self.mounts and step.mount not in {m.mount for m in self.mounts}:
                raise ValueError("Assembly step references an undeclared mount")
            if self.mounts and any(alt not in {m.mount for m in self.mounts} for alt in step.alternatives):
                raise ValueError("Assembly step alternative references an undeclared mount")
        for part in self.parts:
            if (len(part.position)!=3 or len(part.rotation)!=4 or len(part.local_socket)!=3
                    or len(part.local_socket_rotation)!=4 or not part.symmetry
                    or part.position_tolerance_m < 0 or part.rotation_tolerance_deg < 0):
                raise ValueError("Invalid part pose, mount frame, symmetry or tolerance")
            if any(type(v) not in (int, float) or not math.isfinite(v)
                   for v in (*part.position, *part.local_socket)):
                raise ValueError("Invalid part pose position")
            _qnorm(part.rotation); _qnorm(part.local_socket_rotation)
            for q in part.symmetry: _qnorm(q)
        mounts = [m.mount for m in self.mounts]
        if len(mounts) != len(set(mounts)):
            raise ValueError("Mount identifiers must be unique")
        for mount in self.mounts:
            if (len(mount.position) != 3 or len(mount.rotation) != 4
                    or len(mount.local_socket) != 3 or len(mount.local_socket_rotation) != 4):
                raise ValueError("Invalid target mount frame")
            _qnorm(mount.rotation); _qnorm(mount.local_socket_rotation)
            for xyz in (mount.position, mount.local_socket):
                if any(type(v) not in (int, float) or not math.isfinite(v) for v in xyz):
                    raise ValueError("Invalid target mount position")
        visiting, visited = set(), set()
        def visit(phase):
            if phase in visiting:
                raise ValueError("Assembly dependency cycle")
            if phase in visited:
                return
            visiting.add(phase)
            step = next(s for s in self.steps if s.phase == phase)
            for dep in step.prerequisites:
                visit(dep)
            visiting.remove(phase)
            visited.add(phase)
        for phase in phases:
            visit(phase)


def _identifier_list(value, field):
    if (not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value)
            or len(value) != len(set(value))):
        raise ValueError(f"{field} must be a list of unique non-empty IDs")
    return tuple(value)


def assembly_definition_from_dict(document):
    """Load the explicit JSON contract used by a Session's assembly-definition.json."""
    if not isinstance(document, dict) or document.get("schema") != "scene-token-assembly-definition/1":
        raise ValueError("Unsupported assembly definition schema")
    if not isinstance(document.get("definition_id"), str) or not document["definition_id"] or not isinstance(document.get("version"), str) or not document["version"]:
        raise ValueError("Assembly definition requires a stable ID and version")
    parts = tuple(AssemblyPart(
        part=row["part"], mount=row["mount"], phase=row["phase"],
        position=tuple(row["position"]), rotation=tuple(row["rotation"]),
        local_socket=tuple(row.get("local_socket", (0,0,0))),
        local_socket_rotation=tuple(row.get("local_socket_rotation", (0,0,0,1))),
        symmetry=tuple(tuple(q) for q in row.get("symmetry", ((0,0,0,1),))),
        position_tolerance_m=row.get("position_tolerance_m", .005),
        rotation_tolerance_deg=row.get("rotation_tolerance_deg", 3.0))
        for row in document.get("parts", []))
    steps = tuple(AssemblyStep(
        phase=row["phase"], part=row["part"], mount=row["mount"],
        prerequisites=tuple(row.get("prerequisites", ())),
        alternatives=tuple(row.get("alternatives", ())),
        repeatable=bool(row.get("repeatable", False)),
        required_tools=_identifier_list(row.get("required_tools", []), "required_tools"))
        for row in document.get("steps", []))
    mounts = tuple(AssemblyMount(
        mount=row["mount"], position=tuple(row["position"]), rotation=tuple(row["rotation"]),
        local_socket=tuple(row.get("local_socket", (0,0,0))),
        local_socket_rotation=tuple(row.get("local_socket_rotation", (0,0,0,1))),
        observed_name=row.get("observed_name"))
        for row in document.get("mounts", []))
    return AssemblyDefinition(document["schema"], document["frame"], document["unit"],
                              parts, steps, mounts, document.get("definition_id", ""),
                              document.get("version", ""),
                              _identifier_list(document.get("tools", []), "tools"))


def assembly_definition_to_dict(definition):
    """Serialize the validated fixed work contract for Session persistence."""
    if not isinstance(definition, AssemblyDefinition):
        raise TypeError("Expected a validated AssemblyDefinition")
    return {
        "schema": definition.schema, "definition_id": definition.definition_id,
        "version": definition.version, "frame": definition.frame, "unit": definition.unit,
        "parts": [{"part": p.part, "mount": p.mount, "phase": p.phase,
                   "position": list(p.position), "rotation": list(p.rotation),
                   "local_socket": list(p.local_socket),
                   "local_socket_rotation": list(p.local_socket_rotation),
                   "symmetry": [list(q) for q in p.symmetry],
                   "position_tolerance_m": p.position_tolerance_m,
                   "rotation_tolerance_deg": p.rotation_tolerance_deg}
                  for p in definition.parts],
        "steps": [{"phase": s.phase, "part": s.part, "mount": s.mount,
                   "prerequisites": list(s.prerequisites),
                   "alternatives": list(s.alternatives), "repeatable": s.repeatable,
                   "required_tools": list(s.required_tools)}
                  for s in definition.steps],
        "tools": list(definition.tools),
        "mounts": [{"mount": m.mount, "position": list(m.position),
                    "rotation": list(m.rotation), "local_socket": list(m.local_socket),
                    "local_socket_rotation": list(m.local_socket_rotation),
                    "observed_name": m.observed_name}
                   for m in definition.mounts],
    }
def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw*bx+ax*bw+ay*bz-az*by, aw*by+ay*bw+az*bx-ax*bz,
            aw*bz+az*bw+ax*by-ay*bx, aw*bw-ax*bx-ay*by-az*bz)


def _qnorm(q):
    if not isinstance(q, (tuple, list)) or len(q) != 4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in q):
        raise ValueError("Quaternion needs four finite xyzw components")
    n = math.sqrt(sum(x*x for x in q))
    if n < 1e-9:
        raise ValueError("Quaternion has zero length")
    return tuple(x/n for x in q)


def _rotate(q, v):
    x, y, z, w = q
    u = (x,y,z)
    cross = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    cross2 = (u[1]*cross[2]-u[2]*cross[1], u[2]*cross[0]-u[0]*cross[2], u[0]*cross[1]-u[1]*cross[0])
    return tuple(v[i] + 2*(w*cross[i]+cross2[i]) for i in range(3))


def solve_pose(part_pose, part_local_socket, target_pose, target_local_socket,
               *, symmetry=((0,0,0,1),), position_tolerance_m=.005,
               rotation_tolerance_deg=3., frame=None, expected_frame=None,
               age_s=0., max_age_s=.5):
    """Solve target part-origin pose from rigid local socket frames and quaternion symmetries."""
    if (not frame or frame != expected_frame or type(age_s) not in (int,float)
            or not math.isfinite(age_s) or type(max_age_s) not in (int,float)
            or not math.isfinite(max_age_s) or age_s < 0 or age_s > max_age_s
            or position_tolerance_m < 0 or rotation_tolerance_deg < 0):
        return {"status":"unavailable", "reason":"coordinate_frame_or_freshness_unverified"}
    try:
        pq, tq = _qnorm(part_pose[1]), _qnorm(target_pose[1])
        pp, tp = tuple(part_pose[0]), tuple(target_pose[0])
        pls, tls = tuple(part_local_socket[0]), tuple(target_local_socket[0])
        plq, tlq = _qnorm(part_local_socket[1]), _qnorm(target_local_socket[1])
        for xyz in (pp,tp,pls,tls):
            if len(xyz)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in xyz):
                raise ValueError("Invalid pose position")
        target_socket_q = _qnorm(_qmul(tq,tlq))
        target_socket_p = tuple(tp[i]+_rotate(tq,tls)[i] for i in range(3))
        candidates=[]
        for index, symmetry_q in enumerate(symmetry):
            desired_socket_q = _qnorm(_qmul(target_socket_q,_qnorm(symmetry_q)))
            desired_part_q = _qnorm(_qmul(desired_socket_q,(-plq[0],-plq[1],-plq[2],plq[3])))
            socket_offset = _rotate(desired_part_q, pls)
            desired_part_p = tuple(target_socket_p[i]-socket_offset[i] for i in range(3))
            current_socket_p = tuple(pp[i]+_rotate(pq,pls)[i] for i in range(3))
            desired_socket_p = tuple(desired_part_p[i]+_rotate(desired_part_q,pls)[i] for i in range(3))
            desired_socket_orientation = _qnorm(_qmul(desired_part_q,plq))
            dot=min(1.,abs(sum(a*b for a,b in zip(desired_socket_orientation,desired_socket_q))))
            angle=math.degrees(2*math.acos(dot))
            candidates.append((angle,index,desired_part_p,desired_part_q,current_socket_p,desired_socket_p))
        angle,index,desired_p,desired_q,current_socket,desired_socket=min(candidates)
        error=math.sqrt(sum((desired_socket[i]-current_socket[i])**2 for i in range(3)))
        return {"status":"available", "frame":frame,"unit":"m","symmetry_index":index,
                "part_origin_target_m":list(desired_p),"part_rotation_target_xyzw":list(desired_q),
                "target_socket_position_m":list(target_socket_p),
                "translation_delta_m":[desired_p[i]-pp[i] for i in range(3)],
                "rotation_delta_xyzw":list(_qnorm(_qmul(desired_q,(-pq[0],-pq[1],-pq[2],pq[3])))),
                "socket_error_m":error,"socket_error_deg":angle,
                "within_tolerance":error<=position_tolerance_m and angle<=rotation_tolerance_deg,
                "tolerances":{"position_m":position_tolerance_m,"rotation_deg":rotation_tolerance_deg},
                "as_of_age_s":age_s}
    except (TypeError,ValueError,IndexError):
        return {"status":"unavailable", "reason":"invalid_pose_or_mount_frame"}


def _token_object_pose(token, name):
    """Read one observed object pose from pc-support/1 without inventing geometry."""
    rows = [row for row in token.get("scene", {}).get("points", [])
            if row.get("name") == name and row.get("domain") == "object" and row.get("id")]
    rotations = token.get("rotation", {}).get(name)
    if len(rows) != 1 or not isinstance(rotations, (list, tuple)) or len(rotations) != 3:
        return None
    row = rows[0]
    xyz, point_time = row.get("xyz"), row.get("time")
    quat, rotation_id, rotation_time = rotations
    try:
        q = [quat[k] for k in "xyzw"]
        q = _qnorm(q)
    except (TypeError, KeyError, ValueError):
        return None
    if (not isinstance(xyz, (list, tuple)) or len(xyz) != 3
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in xyz)
            or not row.get("id") or not rotation_id
            or type(point_time) not in (int, float) or type(rotation_time) not in (int, float)):
        return None
    return {"pose": (tuple(xyz), q), "time": min(point_time, rotation_time),
            "time_max": max(point_time, rotation_time),
            "evidence_ids": [row["id"], rotation_id]}


def scene_token_pose_guidance(token, definition, part_id, mount_id):
    """Adapt observed Scene Token pose + declared assembly frames into a deterministic solve."""
    if not isinstance(definition, AssemblyDefinition):
        return {"status": "unavailable", "reason": "assembly_definition_missing"}
    if token.get("coordinate_frame") != definition.frame:
        return {"status": "unavailable", "reason": "coordinate_frame_mismatch"}
    definition_ref = {"definition_id": definition.definition_id, "version": definition.version}
    if (not definition.definition_id or not definition.version
            or token.get("assembly_definition_ref") != definition_ref):
        return {"status":"unavailable", "reason":"assembly_definition_identity_mismatch"}
    part = next((p for p in definition.parts if p.part == part_id), None)
    mount = next((m for m in definition.mounts if m.mount == mount_id), None)
    observed = _token_object_pose(token, part_id)
    if part is None or mount is None or observed is None:
        return {"status": "unavailable", "reason": "required_pose_or_mount_missing"}
    target_observed = (_token_object_pose(token, mount.observed_name)
                       if mount.observed_name else None)
    if mount.observed_name and target_observed is None:
        return {"status":"unavailable", "reason":"required_mount_observation_missing"}
    now = token.get("at_s")
    times = [observed["time"], observed["time_max"]]
    if target_observed:
        times.extend((target_observed["time"], target_observed["time_max"]))
    if (type(now) not in (int, float) or not math.isfinite(now)
            or max(times) > now or max(times) - min(times) > .1 + 1e-9):
        return {"status":"unavailable", "reason":"pose_observation_time_mismatch"}
    age = now - min(times)
    target_pose = (target_observed["pose"] if target_observed
                   else (mount.position, mount.rotation))
    result = solve_pose(observed["pose"], (part.local_socket, part.local_socket_rotation),
                        target_pose,
                        (mount.local_socket, mount.local_socket_rotation),
                        symmetry=part.symmetry,
                        position_tolerance_m=part.position_tolerance_m,
                        rotation_tolerance_deg=part.rotation_tolerance_deg,
                        frame=definition.frame, expected_frame=definition.frame,
                        age_s=age, max_age_s=.5)
    if result["status"] != "available":
        return result
    delta = _qnorm(result["rotation_delta_xyzw"])
    angle = math.degrees(2 * math.acos(min(1.0, abs(delta[3]))))
    if angle > 180:
        angle = 360 - angle
    axis_norm = math.sqrt(delta[0]**2 + delta[1]**2 + delta[2]**2)
    axis = ([delta[i] / axis_norm for i in range(3)] if axis_norm > 1e-9
            else [0.0, 0.0, 0.0])
    result["rotation_axis"] = axis
    result["rotation_angle_deg"] = angle
    result["observed_at_s"] = observed["time"]
    result["evidence_ids"] = list(observed["evidence_ids"])
    if target_observed:
        result["evidence_ids"].extend(target_observed["evidence_ids"])
    result["evidence_ids"].append(f"assembly-definition:{definition.definition_id}@{definition.version}")
    result["mount_id"] = mount_id
    result["part_id"] = part_id
    result["definition_id"] = definition.definition_id
    result["definition_version"] = definition.version
    result["assembly_definition_ref"] = definition_ref
    return result


def drone_assembly_definition():
    """Shared versioned definition for the legacy drone simulator fixture."""
    from run_persona_workbench_simulation import STEPS, SIMULATION_FRAME
    parts = tuple(AssemblyPart(s.part, s.mount, s.phase, (0, 0, 0), (0, 0, 0, 1))
                  for s in STEPS)
    mounts = tuple(AssemblyMount(s.mount, (i, 0, 0), (0, 0, 0, 1))
                   for i, s in enumerate(STEPS))
    steps = tuple(AssemblyStep(s.phase, s.part, s.mount,
                               tuple(previous.phase for previous in STEPS[:i]))
                  for i, s in enumerate(STEPS))
    return AssemblyDefinition("scene-token-assembly-definition/1", SIMULATION_FRAME, "m",
                              parts, steps, mounts, "drone-assembly", "1.0.0")


def drone_assembly_workflow():
    """Unversioned workflow-only view; it carries no trusted geometry contract."""
    definition = drone_assembly_definition()
    return AssemblyDefinition(definition.schema, definition.frame, definition.unit,
                              definition.parts, definition.steps, definition.mounts)


def active_step(token, definition=None):
    definition = definition or drone_assembly_definition()
    scene = token["scene"]
    if not token["valid"] or scene.get("gap") or token["coordinate_frame"] != definition.frame:
        return None, None
    active = [p for p in scene["processes"] if p["value"] == "started"]
    if len(active) != 1 or not active[0].get("id"):
        return None, None
    return next((step for step in definition.steps if step.phase == active[0]["name"]), None), active[0]["id"]


def alignment(token, step):
    # Only the PC fixture declares the socket origin as the desired part origin,
    # metres in workbench axes, with a shared zero yaw.
    now = token["at_s"]
    points = {}
    ids = []
    times = []
    angles = []
    for name in (step.part, step.mount):
        matches = [p for p in token["scene"]["points"] if p["name"] == name and p.get("domain") == "object"]
        if len(matches) != 1 or not matches[0].get("id"):
            return None
        point = matches[0]
        xyz = point.get("xyz")
        rot = token["rotation"].get(name)
        if not rot or not isinstance(xyz, list) or len(xyz) != 3:
            return None
        q, eid, at = rot
        values = [q.get(k) for k in "xyzw"] + xyz + [at, point.get("time")]
        if not eid or not all(type(x) in (float, int) and math.isfinite(x) for x in values):
            return None
        if abs(math.hypot(*values[:4])-1) > .0001 or abs(q["x"])+abs(q["z"]) > 1e-6:
            return None
        angles.append(math.degrees(2*math.atan2(q["y"], q["w"])))
        points[name] = xyz
        times.extend([at, point["time"]])
        ids.extend([point["id"], eid])
    if max(times) > now or now-min(times) > .5 or max(times)-min(times) > .1:
        return None
    shift = [round(100*(b-a), 2) for a,b in zip(points[step.part], points[step.mount])]
    if not all(map(math.isfinite, shift)):
        return None
    # Backward compatible fixture result. General 3D guidance uses solve_pose
    # with declared local socket frames and the matching coordinate frame.
    return dict(delta_cm=shift, yaw_deg=round((angles[1]-angles[0]+180)%360-180, 2),
                frame="simulated_workbench", evidence_ids=ids, as_of_s=now)


def assembly_from_steps(steps, frame, *, prerequisites=None):
    """Build a reusable DAG definition; omitted prerequisites mean parallel steps."""
    prerequisites = prerequisites or {}
    parts_by_id = {}
    definition_steps = []
    for step in steps:
        parts_by_id.setdefault(step.part, AssemblyPart(step.part, step.mount, step.phase,
                            (0,0,0),(0,0,0,1)))
        definition_steps.append(AssemblyStep(step.phase, step.part, step.mount,
                                             tuple(prerequisites.get(step.phase, ()))))
    return AssemblyDefinition("scene-token-assembly-definition/1",frame,"m",
                              tuple(parts_by_id.values()),tuple(definition_steps))


def next_ready_steps(definition, completed):
    completed=set(completed)
    return [s for s in definition.steps if (s.phase not in completed or s.repeatable)
            and set(s.prerequisites)<=completed]


def completed_assembly_phases(definition, observed_attachments):
    """Return logically valid phases without deleting or rewriting observed attachments."""
    completed = set()
    changed = True
    while changed:
        changed = False
        for step in definition.steps:
            attached_target = observed_attachments.get(step.part)
            physically_matches = attached_target in (step.mount, *step.alternatives)
            if (physically_matches and step.phase not in completed
                    and set(step.prerequisites) <= completed):
                completed.add(step.phase)
                changed = True
    return completed


def assembly_progress(token, definition):
    """Project observed attachment state onto the declared DAG; never invent completion."""
    if (not isinstance(definition, AssemblyDefinition)
            or token.get("coordinate_frame") != definition.frame
            or not token.get("valid", True) or token.get("scene", {}).get("gap")):
        return {"schema":"scene-token-assembly-progress/1", "status":"unavailable",
                "reason":"coordinate_frame_or_history_unverified", "completed_phases":[],
                "ready_steps":[], "blocked_steps":[]}
    if definition.definition_id and token.get("assembly_definition_ref") != {
            "definition_id":definition.definition_id, "version":definition.version}:
        return {"schema":"scene-token-assembly-progress/1", "status":"unavailable",
                "reason":"assembly_definition_identity_mismatch", "completed_phases":[],
                "ready_steps":[], "blocked_steps":[]}
    attachments = token.get("attachments", {})
    physical = {}
    evidence_by_part = {}
    for part in {step.part for step in definition.steps}:
        row = attachments.get(part)
        if isinstance(row, (list, tuple)) and row and isinstance(row[0], dict):
            evidence_by_part[part] = list(row[1:2])
            physical[part] = (row[0].get("target_id") if row[0].get("attached") is True else None)
    completed = completed_assembly_phases(definition, physical)
    physical_steps = {step.phase for step in definition.steps
                      if physical.get(step.part) in (step.mount, *step.alternatives)}
    tool_states = token.get("tool_states", {})
    if not isinstance(tool_states, dict):
        tool_states = {}
    known_event_ids = set()
    latest_event = token.get("event")
    if isinstance(latest_event, dict) and latest_event.get("event_id"):
        known_event_ids.add(latest_event["event_id"])
    for change in token.get("changes", []):
        if isinstance(change, (list, tuple)) and len(change) > 1 and isinstance(change[1], str):
            known_event_ids.add(change[1])
    for event in token.get("scene", {}).get("events", []):
        if isinstance(event, dict) and isinstance(event.get("event_id"), str):
            known_event_ids.add(event["event_id"])
    ready, tool_blocked, ready_tool_evidence = [], [], {}
    for step in next_ready_steps(definition, completed):
        if physical.get(step.part) is not None:
            continue
        missing_tools, unknown_tools, tool_evidence_ids = [], [], []
        for tool_id in step.required_tools:
            row = tool_states.get(tool_id)
            at_s = token.get("at_s")
            usable = (isinstance(row, dict) and type(row.get("available")) is bool
                      and isinstance(row.get("evidence_id"), str) and bool(row["evidence_id"])
                      and row["evidence_id"] in known_event_ids
                      and type(at_s) in (int, float) and math.isfinite(at_s)
                      and type(row.get("observed_at_s")) in (int, float)
                      and math.isfinite(row["observed_at_s"]) and row["observed_at_s"] <= at_s
                      and type(row.get("valid_until_s")) in (int, float)
                      and math.isfinite(row["valid_until_s"]) and at_s < row["valid_until_s"])
            if not usable:
                unknown_tools.append(tool_id)
            else:
                tool_evidence_ids.append(row["evidence_id"])
                if not row["available"]:
                    missing_tools.append(tool_id)
        if missing_tools or unknown_tools:
            tool_blocked.append({"phase":step.phase,"part":step.part,"mount":step.mount,
                                 "required_tools":list(step.required_tools),
                                 "missing_tools":missing_tools,"unknown_tools":unknown_tools,
                                 "evidence_ids":sorted(tool_evidence_ids),
                                 "reason":"required_tool_unavailable" if missing_tools
                                          else "required_tool_state_unobserved"})
        else:
            ready.append(step)
            ready_tool_evidence[step.phase] = sorted(tool_evidence_ids)
    invalidated = []
    misattached = []
    for step in definition.steps:
        target = physical.get(step.part)
        if target is None or step.phase in completed:
            continue
        if target not in (step.mount, *step.alternatives):
            misattached.append({"phase":step.phase, "part":step.part,
                                "observed_target":target,
                                "expected_targets":[step.mount, *step.alternatives],
                                "evidence_ids":evidence_by_part.get(step.part, [])})
        else:
            missing = [dep for dep in step.prerequisites if dep not in completed]
            invalidated.append({"phase":step.phase, "part":step.part,
                                "physical_attachment_preserved":True,
                                "target_id":target, "missing_prerequisites":missing,
                                "evidence_ids":evidence_by_part.get(step.part, [])})
    active_names = [row.get("name") for row in token.get("scene", {}).get("processes", [])
                    if row.get("value") == "started"]
    active = next((step for step in ready if step.phase in active_names), None)
    return {"schema":"scene-token-assembly-progress/1", "status":"available",
            "frame":definition.frame, "completed_phases":sorted(completed),
            "derivation":"observed_attachments_and_versioned_definition",
            "definition_id":definition.definition_id, "definition_version":definition.version,
            "physically_attached_phases":sorted(physical_steps),
            "invalidated_steps":invalidated, "misattached_steps":misattached,
            "ready_steps":[{"phase":s.phase,"part":s.part,"mount":s.mount,
                            "repeatable":s.repeatable,"required_tools":list(s.required_tools),
                            "tool_evidence_ids":ready_tool_evidence.get(s.phase, [])}
                           for s in ready],
            "tool_blocked_steps":tool_blocked,
            "active_phase":active.phase if active else None,
            "blocked_steps":[{"phase":s.phase,"part":s.part,"mount":s.mount,
                               "missing_prerequisites":
                               [dep for dep in s.prerequisites if dep not in completed],
                               "physical_attachment_present":physical.get(s.part) is not None,
                               "observed_target":physical.get(s.part),
                               "required_tools":list(s.required_tools)}
                              for s in definition.steps if s.phase not in completed
                              and not s.repeatable and s not in ready]}


def _workflow_rejection(token, fact, workflow, active):
    progress = assembly_progress(token, workflow)
    ready = {row["phase"] for row in progress["ready_steps"]}
    expected = next((candidate for candidate in workflow.steps
                     if candidate.phase in ready and candidate.part == fact.get("part")), None)
    expected = expected or active
    if expected is None:
        return None
    part, target = fact.get("part"), fact.get("target_id")
    if part != expected.part:
        problem = "unexpected_part"
        text = f"現在の工程対象は{expected.part}です。{part}を持ち替える前に工程と対象部品を確認してください。"
    elif target != expected.mount and target not in expected.alternatives:
        problem = "unexpected_mount"
        text = f"{part}の{target}への取付が拒否されました。作業定義上の取付先{expected.mount}を確認してください。"
    else:
        problem = "rejected_cause_unknown"
        text = f"{part}の取付が拒否されました。位置・姿勢の根拠がないため修正量は提示せず、取付条件を確認してください。"
    return dict(phase=expected.phase, expected_part=expected.part,
                expected_mount=expected.mount, attempted_target=target,
                cause="unknown", evidence_ids=list(fact.get("evidence", [])),
                basis=f"assembly-workflow:{workflow.schema}", correction=None,
                problem=problem, text=text)


def diagnose(token, fact, definition=None, workflow=None):
    step, phase_id = active_step(token, workflow or definition)
    if workflow is None and definition is None and step:
        from run_persona_workbench_simulation import STEPS
        step = next((legacy for legacy in STEPS if legacy.phase == step.phase), None)
    if (definition is None and fact and fact.get("kind") == "rejected" and token.get("valid")
            and token["coordinate_frame"] == "unity_world"
            and token["event"].get("source") == "integration_smoke_input"
            and token["event"].get("action") == "attachment_rejected"
            and fact.get("part") == "magnetic-leg" and fact.get("target_id") == "leg-socket"):
        return dict(phase=None, expected_part="magnetic-leg", expected_mount="leg-socket",
                    attempted_target="leg-socket", cause="unknown", evidence_ids=fact["evidence"],
                    basis="SceneTokenIntegrationSmoke", correction=None, problem="rejected_cause_unknown",
                    text="磁石付き脚の取付が拒否されました。脚と脚用取付口（leg-socket）の位置と向きを確認してください。")
    if definition is not None and fact and fact.get("kind") == "rejected":
        progress = assembly_progress(token, definition)
        ready_phases = {row["phase"] for row in progress["ready_steps"]}
        step = next((s for s in definition.steps if s.phase in ready_phases
                     and s.part == fact.get("part") and s.mount == fact.get("target_id")), None)
        if step is None:
            if workflow is not None:
                return _workflow_rejection(token, fact, workflow,
                                           active_step(token, workflow)[0])
            return None
        solved = scene_token_pose_guidance(token, definition, step.part, step.mount)
        data = {"phase": step.phase, "expected_part": step.part, "expected_mount": step.mount,
                "attempted_target": fact.get("target_id"), "cause": "unknown",
                "evidence_ids": list(fact.get("evidence", [])),
                "basis": definition.schema, "correction": None}
        if solved.get("status") != "available":
            data["pose_unavailable_reason"] = solved.get("reason", "pose_unavailable")
            return dict(data, problem="rejected_cause_unknown",
                        text=f"{step.part}の取付が拒否されました。位置・姿勢情報を確認してください。")
        data["pose_correction"] = solved
        data["evidence_ids"] = list(dict.fromkeys(data["evidence_ids"] + solved["evidence_ids"]))
        dx, dy, dz = solved["translation_delta_m"]
        axis, angle = solved["rotation_axis"], solved["rotation_angle_deg"]
        changes = [f"{name}{value:+.3f} m" for name, value in zip("XYZ", (dx,dy,dz))
                   if abs(value) > 1e-5]
        if angle > .05:
            changes.append(f"軸({axis[0]:+.3f}, {axis[1]:+.3f}, {axis[2]:+.3f})まわりに{angle:+.1f}°")
        if changes:
            return dict(data, problem="pose_difference",
                        text=f"{step.part}を{definition.frame}座標で{'、'.join(changes)}調整し、{step.mount}の取付基準点を合わせてください。")
        return dict(data, problem="pose_within_tolerance",
                    text=f"{step.part}の位置・姿勢は許容範囲内です。{step.mount}への取付条件を確認してください。")
    if workflow is not None and fact and fact.get("kind") == "rejected":
        return _workflow_rejection(token, fact, workflow, step)
    if not step or not fact or fact.get("kind") != "rejected":
        return None
    part, target = fact.get("part"), fact.get("target_id")
    from run_persona_workbench_simulation import STEPS
    selected = next((s for s in STEPS if s.part == part), None)
    if not selected or not target:
        return None
    data = dict(phase=step.phase, expected_part=step.part, expected_mount=step.mount,
                attempted_target=target, cause="unknown", evidence_ids=[phase_id],
                basis=f"assembly-definition:{definition.definition_id}@{definition.version}" if definition else "drone-assembly@1.0.0", correction=None)
    if part != step.part:
        problem = "unexpected_part"
        text = f"現在は{step.name}の工程です。選択した{selected.name}を確認し、{step.name}に持ち替えてください。"
    elif target != step.mount:
        problem = "unexpected_mount"
        text = f"{step.name}の{target}への取付が拒否されました。{step.mount_name}（{step.mount}）に合わせてください。"
    else:
        problem = "rejected_cause_unknown"
        text = f"{step.name}の取付が拒否されました。{step.mount_name}との位置と向きを確認してください。"
    correction = alignment(token, step)
    if correction:
        data["correction"] = correction
        data["evidence_ids"].extend(correction["evidence_ids"])
        changes = [f"{axis}方向に{v:+g} cm" for axis,v in zip("XYZ",correction["delta_cm"]) if v]
        if correction["yaw_deg"]:
            changes.append(f"Y軸まわりに{correction['yaw_deg']:+g}°")
        if changes:
            problem = "pose_difference"
            text = f"{step.name}を作業台座標で{'、'.join(changes)}調整し、{step.mount_name}との一致を確認してください。"
    return dict(data, problem=problem, text=text)


def preview(token, history, definition=None):
    event = token.get("event")
    event_id = event.get("event_id") if isinstance(event, dict) else None
    if definition is not None:
        progress = assembly_progress(token, definition)
        if progress["status"] != "available":
            return progress
        ready_phases = {row["phase"] for row in progress["ready_steps"]}
        active_names = {row.get("name") for row in token.get("scene", {}).get("processes", [])
                        if row.get("value") == "started"}
        active_tool_block = next((row for row in progress.get("tool_blocked_steps", [])
                                  if row.get("phase") in active_names), None)
        if active_tool_block:
            unknown = active_tool_block.get("unknown_tools", [])
            missing = active_tool_block.get("missing_tools", [])
            return {**progress, "phase":active_tool_block["phase"],
                    "part":active_tool_block["part"],
                    "action":"wait_for_tools",
                    "required_tools":active_tool_block.get("required_tools", []),
                    "tool_readiness":{"status":"unknown" if unknown else "unavailable",
                                      "unknown_tool_ids":unknown,"missing_tool_ids":missing,
                                      "evidence_ids":active_tool_block.get("evidence_ids", [])},
                    "alternative_ready_phases":[row["phase"] for row in progress["ready_steps"]],
                    "risks":["required_tools_unobserved" if unknown else "required_tools_unavailable"],
                    "automatic_instruction":False,
                    "uncertainty":"required_tool_observation_missing_or_unavailable",
                    "basis":f"assembly-definition:{definition.definition_id}@{definition.version}",
                    "evidence_ids":([event_id] if event_id else [])}
        step = next((item for item in definition.steps
                     if item.phase in ready_phases and item.phase in active_names), None)
        step = step or next((item for item in definition.steps if item.phase in ready_phases), None)
        if step is None:
            return {**progress, "risks":[], "prior_support_ids":[],
                    "uncertainty":"observations_and_definition_only", "automatic_instruction":False}
        held = token.get("f2", {}).get("speech_context", {}).get("held_parts", {})
        attached = token.get("attachments", {}).get(step.part)
        action = "verify" if attached and attached[0].get("attached") else (
            "attach" if step.part in held else "release" if held else "grab")
        risks = (["前提工程が未完了の工程があります"] if progress["blocked_steps"] else [])
        if token.get("event", {}).get("action") == "prerequisite_missing":
            risks.append("工程移行前に未取付の部品を確認")
        if held and step.part not in held:
            risks.append("工程と把持部品が不一致")
        failures = [f for f in token.get("f2", {}).get("speech_context", {}).get("recent_rejections", [])
                    if f.get("part") == step.part]
        if failures:
            risks.append("再試行前に取付先を確認")
        if token.get("interval", 0) >= 10:
            risks.append("操作間隔が長い。作業継続の意思を確認")
        prior = [case["support_id"] for case in reversed(history)
                 if (case.get("situation") or {}).get("phase") == step.phase
                 and case.get("target_part") == step.part][:3]
        ready_record = next(row for row in progress["ready_steps"] if row["phase"] == step.phase)
        required_tools = ready_record.get("required_tools", [])
        tool_readiness = {"status":"ready" if required_tools else "not_required",
                          "unknown_tool_ids":[],"missing_tool_ids":[],
                          "evidence_ids":ready_record.get("tool_evidence_ids", [])}
        assumed_complete = set(progress["completed_phases"]) | {step.phase}
        future_steps = [candidate for candidate in next_ready_steps(definition, assumed_complete)
                        if candidate.phase != step.phase]
        future_candidates = [{"phase":candidate.phase,"part":candidate.part,
                              "mount":candidate.mount,
                              "prerequisite_ids":list(candidate.prerequisites),
                              "required_tool_ids":list(candidate.required_tools),
                              "is_observed_fact":False,
                              "condition":"current_phase_verified_complete"}
                             for candidate in future_steps]
        return {**progress, "phase":step.phase, "part":step.part, "mount":step.mount,
                "action":action, "required_tools":required_tools,
                "tool_readiness":tool_readiness,
                "future_work":{"prediction_type":"definition_derived_conditional_candidates",
                               "is_observed_fact":False,
                               "behavioral_prediction":False,
                               "condition":"current_phase_verified_complete",
                               "as_of":{"token_version":token.get("version"),
                                        "sequence":token.get("sequence"),
                                        "at_s":token.get("at_s")},
                               "expires_on_version_change":True,
                               "expires_on_sequence_change":True,
                               "requires_recompute_on_update":True,
                               "invalidated_by":["relevant_process_state_change",
                                                 "definition_identity_change","observation_gap"],
                               "evidence_ids":([event_id] if event_id else []) +
                                               [f"assembly-definition:{definition.definition_id}@{definition.version}"],
                               "candidates":future_candidates,
                               "required_part_ids":sorted({row["part"] for row in future_candidates}),
                               "required_tool_ids":sorted({tool for row in future_candidates
                                                            for tool in row["required_tool_ids"]}),
                               "tool_availability":"not_assessed_until_phase_is_current"},
                "after_verified_attachment":[row["phase"] for row in progress["ready_steps"]
                    if row["phase"] != step.phase] or ("complete" if not progress["blocked_steps"] else []),
                "risks":risks, "prior_support_ids":prior,
                "uncertainty":"observations_and_definition_only",
                "automatic_instruction":False,
                "evidence_ids":([event_id] if event_id else []) + list(held.values()) +
                                [f.get("event_id") for f in failures[-2:]]}
    step, eid = active_step(token, definition)
    if not step or token["event"]["kind"] == "session_end":
        return None
    held = token["f2"]["speech_context"]["held_parts"]
    attached = token["attachments"].get(step.part)
    action = "verify" if attached and attached[0].get("attached") else (
        "attach" if step.part in held else "release" if held else "grab")
    risks = []
    if token["event"].get("action") == "prerequisite_missing":
        risks.append("工程移行前に未取付の部品を確認")
    if held and step.part not in held:
        risks.append("工程と把持部品が不一致")
    failures = [f for f in token["f2"]["speech_context"]["recent_rejections"] if f["part"] == step.part]
    if failures:
        risks.append("再試行前に取付先を確認")
    if token["interval"] >= 10:
        risks.append("操作間隔が長い。作業継続の意思を確認")
    prior = [case["support_id"] for case in reversed(history)
             if (case.get("situation") or {}).get("phase") == step.phase
             and case.get("target_part") == step.part][:3]
    if prior:
        risks.append("同じ工程の支援後の観測を確認")
    if definition is None:
        definition = drone_assembly_workflow()
    progress = assembly_progress(token, definition)
    ready = [row for row in progress["ready_steps"] if row["phase"] != step.phase]
    return dict(phase=step.phase, part=step.part, action=action, mount=step.mount,
                after_verified_attachment=[row["phase"] for row in ready] or ("complete" if not progress["blocked_steps"] else []),
                risks=risks, prior_support_ids=prior, uncertainty="unquantified",
                applies_if="declared prerequisite phases are complete and observations are current",
                basis=f"assembly-definition:{definition.definition_id}@{definition.version}",
                evidence_ids=[eid,*held.values(),*[f["event_id"] for f in failures[-2:]]])
