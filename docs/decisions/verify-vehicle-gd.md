# `verify_vehicle.gd` — the import and the scene are the half no test could see

**Status.** Shipped

Holds the silent channels from ETL to shader: the glTF material name, the `instance uniform` names,
the `UV` payload, the rig's node paths. Runs in `check.sh` outside `VERIFY_GENERATED`. It cannot
tell that the shader compiled. Grades `taxi.tscn` only.
