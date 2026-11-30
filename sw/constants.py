"""SolidWorks API enum values used by the builder.

Values match swconst.tlb of SolidWorks 2024 (read 11-22 with read_typelib_enums; verify() compares them again);
fix any mismatch here, never inline numbers elsewhere.
"""
import pythoncom

SW = {
    "swDefaultTemplatePart": 8,      # swUserPreferenceStringValue_e
    "swInputDimValOnCreate": 10,     # swUserPreferenceToggle_e: "Input dimension value" (Modify dialog)
    "swSaveAsCurrentVersion": 0,     # swSaveAsVersion_e
    "swSaveAsOptions_Silent": 1,     # swSaveAsOptions_e
    "swSelectOptionDefault": 0,      # swSelectOption_e
    "swUnitSystem": 263,             # swUserPreferenceIntegerValue_e
    "swUnitSystem_MMGS": 5,          # swUnitSystem_e
    "swFullyConstrained": 3,         # swConstrainedStatus_e
    "swEndCondBlind": 0,             # swEndConditions_e
    "swEndCondThroughAll": 1,
    "swEndCondMidPlane": 6,
    "swEndCondUpToSurface": 4,
    "swStartSketchPlane": 0,         # swStartConditions_e
    "swRefPlaneReferenceConstraint_Coincident": 4,   # swRefPlaneReferenceConstraints_e
    "swRefPlaneReferenceConstraint_Distance": 8,
    "swRefPlaneReferenceConstraint_Angle": 16,
    "swRefPlaneReferenceConstraint_OptionFlip": 256,
    "swConstrainedCornerKeepGeometry": 1,            # swConstrainedCornerAction_e
    "swFeatureFilletPropagate": 1,   # swFeatureFilletOptions_e
    "swFeatureFilletUniformRadius": 2,
    "swConstRadiusFillet": 0,        # swFilletType_e
    "swFilletOverFlowType_Default": 0,
    "swFeatureFilletCircular": 0,    # swFeatureFilletProfileType_e
    "swFeatureChamferTangentPropagation": 4,         # swFeatureChamferOption_e
    "swChamferEqualDistance": 16,    # swChamferType_e
    "swChamferAngleDistance": 1,
    "swChamferDistanceDistance": 2,
    "swWzdCounterBore": 0,           # swWzdGeneralHoleTypes_e
    "swWzdCounterSink": 1,
    "swWzdHole": 2,
    "swStandardISO": 8,              # swWzdHoleStandards_e
    "swStandardISOSocketHeadCap": 139,   # swWzdHoleStandardFastenerTypes_e
    "swStandardISOCTSKFlatHead": 141,
    "swStandardISODrillSizes": 143,
    "swStandardISOScrewClearances": 144,
    "swThinWallOneDirection": 0,     # swThinWallType_e (probe_14 / probe_17)
    "swThinWallOppDirection": 1,
    "swThinWallMidPlane": 2,
}


def read_typelib_enums(tlb_path):
    """{member_name: value} for every enum member in a type library (e.g. swconst.tlb)."""
    tlb = pythoncom.LoadTypeLib(str(tlb_path))
    values = {}
    for i in range(tlb.GetTypeInfoCount()):
        ti = tlb.GetTypeInfo(i)
        attr = ti.GetTypeAttr()
        if attr.typekind != pythoncom.TKIND_ENUM:
            continue
        for j in range(attr.cVars):
            vd = ti.GetVarDesc(j)
            values[ti.GetNames(vd.memid)[0]] = vd.value
    return values


def verify(tlb_path):
    """[(name, ours, typelib_value, ok)] for every constant in SW."""
    lib = read_typelib_enums(tlb_path)
    return [(k, v, lib.get(k), lib.get(k) == v) for k, v in SW.items()]
