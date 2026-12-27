from django.urls import path

from . import api

urlpatterns = [
    path("expense-claims", api.ClaimList.as_view()),
    path("expense-claims/<uuid:pk>/decide", api.ClaimDecide.as_view()),
    path("expense-claims/<uuid:pk>/receipt", api.ClaimReceipt.as_view()),
    path("expense-claims/<uuid:pk>/paid", api.ClaimPaid.as_view()),
]
