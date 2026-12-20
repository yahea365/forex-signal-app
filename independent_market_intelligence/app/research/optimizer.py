from app.research.evaluation import PARAMETER_GRID, FAMILIES

def next_parameter_generation(family, previous_results=None, limit=32):
    """Bounded deterministic parameter mutations for shadow experiments only."""
    family=family.upper()
    if family not in FAMILIES:raise ValueError("Unknown research family")
    candidates=list(PARAMETER_GRID[family])
    parents=[]
    for result in (previous_results or []):
        if result.get("family")==family:
            parents.extend(result.get("selected_parameters",[]))
    deltas=((-2,-4),(-1,-2),(0,-2),(0,2),(1,3),(2,5),(3,8))
    for parent in parents[:6]:
        fast=int(parent.get("fast",0)); slow=int(parent.get("slow",0))
        for df,ds in deltas:
            f=max(2,min(40,fast+df)); s=max(f+2,min(150,slow+ds))
            candidates.append((f,s))
    unique=[]
    for pair in candidates:
        if pair[0]<pair[1] and pair not in unique:
            unique.append(pair)
        if len(unique)>=max(4,min(limit,64)):break
    return tuple(unique)
