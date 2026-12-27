from django.urls import path

from . import api

urlpatterns = [
    path("assets", api.AssetList.as_view()),
    path("assets/<uuid:pk>", api.AssetDetail.as_view()),
    path("people/<uuid:person_id>/assets", api.PersonAssets.as_view()),
    path("asset-issues/<uuid:pk>/return", api.ReturnAsset.as_view()),
]
