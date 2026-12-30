import functools

from . import repository


class Forbidden(Exception):
    pass


def members_only(fn):
    @functools.wraps(fn)
    def wrapper(user, project_id, *args):
        if user not in repository.members(project_id):
            raise Forbidden(project_id)
        return fn(user, project_id, *args)

    return wrapper
