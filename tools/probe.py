"""Read the local JLCEDA Pro API index without opening an editor or design."""
import argparse
import json
import shutil
import subprocess
import sys

TARGETS = {
    "DMT_Project": "createProject waitForReady",
    "DMT_Board": "createBoard",
    "DMT_EditorControl": "waitForDocumentReady openPcb3DPreview",
    "LIB_Device": "search getByLcscIds searchByProperties",
    "SCH_SourceDocument": "waitForPersistReady",
    "SCH_SourcePin": "getGeometry",
    "SCH_Document": "autoLayout autoRouting checkComponentOverlaps waitForAllDocsConsistent",
    "SCH_Drc": "check",
    "SCH_ManufactureData": "getBomFile getNetlistFile getSimulationNetlistFile",
    "PCB_Document": (
        "importChanges startAutoLayout startAutoRouting getAutoJobStatus "
        "cancelAutoJob getAutoJobLog getRatlines beginCommandGroup "
        "commitCommandGroup rollbackCommandGroup"
    ),
    "PCB_PrimitiveComponent": "getAll modify getAllPinsByPrimitiveId",
    "PCB_Net": "getNetlist getNetLength",
    "PCB_Drc": (
        "checkDetailed getCurrentRuleConfiguration getAllNetClasses "
        "getAllDifferentialPairs getAllEqualLengthNetGroups"
    ),
    "PCB_Dfm": "checkDfm getDfmAvailability",
    "PCB_ManufactureData": (
        "getGerberFile get3DFile getBomFile getPickAndPlaceFile "
        "getNetlistFile getIpc2581CFile getOpenDatabaseDoublePlusFile"
    ),
}


def query(exe, *args):
    proc = subprocess.run([exe, *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=30, check=True)
    return proc.stdout.decode("utf-8-sig").strip()


def scan(exe, targets):
    found, errors = {}, {}
    for cls, names in targets.items():
        try:
            data = json.loads(query(exe, "doc", "api", "--class-name", cls))
            if data["ok"] is not True:
                raise ValueError("CLI query failed")
            index = {m["name"]: m for m in data["value"]["methods"]}
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
            errors[cls] = str(exc)
            continue
        for name in names.split():
            key = cls + "." + name
            if name in index:
                found[key] = index[name].get("visibility", "unspecified")
            else:
                errors[key] = "not indexed"
    return found, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="lceda-pro", help="CLI name or executable path")
    exe = shutil.which(parser.parse_args().cli)
    if not exe:
        parser.error("CLI not found")
    try:
        version = query(exe, "--help").splitlines()[0]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
        parser.error(str(exc))
    found, errors = scan(exe, TARGETS)
    print(json.dumps(dict(version=version, indexed=len(found), methods=found,
                          errors=errors), indent=2, sort_keys=True))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
