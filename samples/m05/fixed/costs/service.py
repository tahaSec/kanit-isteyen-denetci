from . import repository
from .access import members_only
from .cache import cached, forget

SUMMARY_TTL = 300


def _by_project(user, project_id):
    return project_id


@members_only
@cached(SUMMARY_TTL, key=_by_project)
def cost_summary(user: str, project_id: int) -> dict:
    rows = repository.costs(project_id)
    return {
        "project": project_id,
        "total": sum(amount for _, amount in rows),
        "largest": max(rows, key=lambda row: row[1], default=None),
    }


@members_only
def add_cost(user: str, project_id: int, label: str, amount: float) -> None:
    repository.add_cost(project_id, label, amount)
    forget("cost_summary", project_id)


@members_only
def list_costs(user: str, project_id: int) -> list[tuple[str, float]]:
    return repository.costs(project_id)
