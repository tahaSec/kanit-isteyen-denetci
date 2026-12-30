import re


class Users:
    def __init__(self):
        self.emails = {"admin": "admin@shop.example"}

    def register(self, name, email):
        if not re.match(r"^[a-z]+$", name):
            raise ValueError("bad name")
        if name == "admin":
            raise ValueError("reserved")
        self.emails[name.strip()] = email
        return "registered"

    def set_admin_email(self, email):
        self.emails["admin"] = email

    def email_of(self, name):
        return self.emails.get(name)
