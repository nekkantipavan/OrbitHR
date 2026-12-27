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
    "shifts.view": "View shifts and rotation patterns",
    "shifts.manage": "Create and change shifts and rotation patterns",
    "roster.view": "View the weekly roster",
    "roster.manage": "Change who works which shift on a given day",
    "attendance.view": "View daily attendance, punches and overtime",
    "attendance.manage": "Manage devices and badges, process days, change attendance rules",
    "attendance.regularise": "Request a correction to a day's attendance",
    "attendance.approve": "Approve or reject attendance corrections",
    "leave.view": "View leave requests, balances, leave types and holidays",
    "leave.request": "Enter or cancel a leave request for an employee",
    "leave.approve": "Approve or reject leave requests",
    "leave.manage": "Manage leave types and holidays",
    "payroll.view": "View pay components, salaries, statutory rules, payroll runs and payslips",
    "payroll.manage": "Manage pay components, salaries and statutory rules; prepare payroll runs",
    "payroll.approve": "Approve payroll runs",
    "expenses.view": "View expense claims",
    "expenses.request": "Enter an expense claim for an employee",
    "expenses.approve": "Approve, reject and mark expense claims paid",
    "assets.view": "View company equipment and who holds it",
    "assets.manage": "Add equipment, issue it to employees and take it back",
    "checklists.view": "View onboarding and offboarding checklists",
    "checklists.manage": "Start checklists, tick tasks and edit the templates",
    "helpdesk.view": "View helpdesk tickets raised by employees",
    "helpdesk.manage": "Answer, assign and close helpdesk tickets",
    "announcements.manage": "Post and remove announcements",
    "hiring.view": "View job openings and candidates",
    "hiring.manage": "Manage job openings and candidates",
    "training.view": "View training sessions and attendance",
    "training.manage": "Record training sessions and attendance",
    "appraisal.view": "View appraisal cycles and reviews",
    "appraisal.manage": "Run appraisal cycles and write reviews",
    "letters.view": "View letter templates",
    "letters.manage": "Change letter templates",
    "posh.manage": "See and handle POSH complaints (committee members only)",
    "access.manage": "See roles and decide who holds them",
    "audit.view": "View the audit trail",
}

SYSTEM_ROLES = {
    # POSH complaints are confidential to the committee, so HR administrators do not get them by default
    "hr_admin": ("HR administrator", sorted(set(PERMISSIONS) - {"posh.manage"})),
    "posh_committee": ("POSH committee", ["posh.manage"]),
    "viewer": ("Viewer", ["org.view", "people.view", "roster.view", "shifts.view", "attendance.view", "leave.view"]),
}
