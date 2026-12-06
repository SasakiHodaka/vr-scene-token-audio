"""Install the opt-in persona coroutine next to the existing Fusion automation."""
import argparse
from pathlib import Path


def install(project):
    runtime = project / "Assets/SceneTokenPcAutomation/Runtime"
    host = runtime / "PcAssemblyExperiment.cs"
    original = host.read_bytes()
    updated = original
    for before, after in (
        (b"public sealed class PcAssemblyExperiment : MonoBehaviour",
         b"public sealed partial class PcAssemblyExperiment : MonoBehaviour"),
        (b"if (plan == null) yield return ExecuteLeg(result, recorder);",
         b"if (PersonaMode) yield return ExecutePersona(result, recorder);"
         b"\n                    else if (plan == null) yield return ExecuteLeg(result, recorder);"),
        (b'p.Object && p.Object.IsValid && p.name.Contains("Leg")',
         b'p.Object && p.Object.IsValid && (PersonaMode || p.name.Contains("Leg"))'),
    ):
        if updated.count(after) == 1:
            continue
        if updated.count(before) != 1:
            raise ValueError("Unexpected Fusion automation host; update the insertion point explicitly")
        updated = updated.replace(before, after)
    source = Path(__file__).resolve().parents[1] / "Integrations/UnityCapture/PcAssemblyExperiment.Persona.cs"
    destination = runtime / source.name
    destination.write_bytes(source.read_bytes())
    if updated != original:
        host.write_bytes(updated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    install(parser.parse_args().project)
