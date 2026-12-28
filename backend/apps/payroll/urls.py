from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api

router = SimpleRouter(trailing_slash=False)
router.register("pay-components", api.PayComponentViewSet, basename="pay-component")

urlpatterns = [
    path("me/payslips", api.MyPayslips.as_view()),
    path("me/payslips/<uuid:pk>/pdf", api.MyPayslipPdf.as_view()),
    path("statutory-rules", api.RuleList.as_view()),
    path("salary-structures", api.StructureList.as_view()),
    path("payroll-runs/<uuid:pk>/check", api.RunCheck.as_view()),
    path("salary-structures/<uuid:pk>", api.StructureDetail.as_view()),
    path("people/<uuid:person_id>/salary", api.Salary.as_view()),
    path("payroll-runs", api.RunList.as_view()),
    path("payroll-runs/<uuid:pk>", api.RunDetail.as_view()),
    path("payroll-runs/<uuid:pk>/generate", api.RunGenerate.as_view()),
    path("payroll-runs/<uuid:pk>/approve", api.RunApprove.as_view()),
    path("payslips/<uuid:pk>", api.PayslipDetail.as_view()),
    path("payslips/<uuid:pk>/pdf", api.PayslipPdf.as_view()),
    path("payroll-runs/<uuid:pk>/bank-advice", api.BankAdvice.as_view()),
    path("payroll-runs/<uuid:pk>/bank-advice.csv", api.BankAdviceCsv.as_view()),
    path("payroll-runs/<uuid:pk>/return-files", api.ReturnFiles.as_view()),
    path("payroll-runs/<uuid:pk>/pf-ecr.txt", api.PfEcr.as_view()),
    path("payroll-runs/<uuid:pk>/esi-return.csv", api.EsiReturn.as_view()),
    path("payroll-runs/<uuid:pk>/payslips.pdf", api.RunPayslipsPdf.as_view()),
    path("people/<uuid:person_id>/loans", api.Loans.as_view()),
    path("loans/<uuid:pk>/cancel", api.LoanCancel.as_view()),
    path("payroll-runs/<uuid:pk>/variance", api.Variance.as_view()),
    path("payroll-reports/bonus", api.BonusReport.as_view()),
    path("people/<uuid:person_id>/tax-statement", api.PersonTaxStatement.as_view()),
    path("me/tax-statement", api.MyTaxStatement.as_view()),
    path("people/<uuid:person_id>/tax-declaration", api.PersonTaxDeclaration.as_view()),
    path("me/tax-declaration", api.MyTaxDeclaration.as_view()),
    path("payroll-reports/gratuity", api.GratuityReport.as_view()),
    path("people/<uuid:person_id>/settlement", api.Settlement.as_view()),
    *router.urls,
]
