"""Deny by default. No standard or viewer permissions are enabled yet."""


def allows(user, owner=None):
    return user.is_authenticated and user.role == "admin" and (owner is None or owner == user.owner)
