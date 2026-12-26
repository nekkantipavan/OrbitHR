from django.db import IntegrityError, transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from . import selectors, services
from .serializers import ChangeEmploymentSerializer, PersonSerializer


class PersonViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PersonSerializer

    def get_queryset(self):
        return selectors.people_with_current_job(self.request.query_params.get("search", ""))

    def perform_create(self, serializer):
        # The serializer already rejects a used code; this covers two people saving the same code at once.
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as error:
            raise ValidationError({"employee_code": "This employee code is already in use."}) from error

    @action(detail=True, methods=["post"], url_path="employment")
    def change_employment(self, request, pk=None):
        person = self.get_object()
        data = ChangeEmploymentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        fields = dict(data.validated_data)
        try:
            services.change_employment(person, effective_from=fields.pop("effective_from"), **fields)
        except services.EmploymentError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PersonSerializer(self.get_queryset().get(pk=person.pk)).data, status=status.HTTP_201_CREATED)
