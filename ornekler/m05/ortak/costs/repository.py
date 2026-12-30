_members = {}
_costs = {}


def create_project(project_id: int, members: set[str]) -> None:
    _members[project_id] = set(members)
    _costs[project_id] = []


def members(project_id: int) -> set[str]:
    return _members.get(project_id, set())


def costs(project_id: int) -> list[tuple[str, float]]:
    return list(_costs[project_id])


def add_cost(project_id: int, label: str, amount: float) -> None:
    _costs[project_id].append((label, amount))
