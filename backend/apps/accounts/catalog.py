"""Every permission the product knows, and the roles each company starts with.

Permissions are defined in code because the code is what enforces them. Roles are data,
so a company can later build its own from this list.
"""

PERMISSIONS = {
    "people.view": "View employees",
    "people.manage": "Add employees and change their jobs",
    "people.sensitive.view": "View statutory numbers (PAN, UAN, PF, ESI) and bank account details",
    "people.sensitive.manage": "Change statutory numbers and bank accounts",
    "org.view": "View plants, departments and designations",
    "access.manage": "See roles and decide who holds them",
    "audit.view": "View the audit trail",
}

SYSTEM_ROLES = {
    "hr_admin": ("HR administrator", sorted(PERMISSIONS)),
    "viewer": ("Viewer", ["org.view", "people.view"]),
}
