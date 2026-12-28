from django.urls import path

from . import api

urlpatterns = [
    path("me/tickets", api.MyTickets.as_view()),
    path("me/tickets/<uuid:pk>", api.MyTicket.as_view()),
    path("me/tickets/<uuid:pk>/notes", api.MyTicketNotes.as_view()),
    path("me/document-requests", api.MyDocumentRequests.as_view()),
    path("document-requests", api.DocumentRequestList.as_view()),
    path("document-requests/<uuid:pk>", api.DocumentRequestDetail.as_view()),
    path("tickets", api.TicketList.as_view()),
    path("tickets/<uuid:pk>", api.TicketDetail.as_view()),
    path("tickets/<uuid:pk>/notes", api.TicketNotes.as_view()),
    path("announcements", api.AnnouncementList.as_view()),
    path("announcements/<uuid:pk>", api.AnnouncementDetail.as_view()),
]
