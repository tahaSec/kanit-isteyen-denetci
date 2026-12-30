from string import Template


class User:
    def __init__(self, name, api_key):
        self.name = name
        self.api_key = api_key


def render(template, user):
    return Template(template).safe_substitute(user=user, name=user.name)


def own_key(user):
    return user.api_key
