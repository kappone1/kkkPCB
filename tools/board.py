"""Necessary PCB evidence checks, independent of job completion."""


def blockers(*, expected, imported, strict_drc, unconnected):
    issues = []
    if type(expected) is not int or expected <= 0:
        issues.append("missing_reference")
    elif type(imported) is not int or imported != expected:
        issues.append("component_count")
    if strict_drc is not True:
        issues.append("strict_drc")
    if type(unconnected) is not int or unconnected != 0:
        issues.append("connectivity")
    return issues
