from datetime import date

from rest_framework import serializers

from .models import PersonDocument

MAX_BYTES = 5 * 1024 * 1024

# extension -> (content type, a check on the first bytes of the file)
KINDS = {
    ".pdf": ("application/pdf", lambda head: head.startswith(b"%PDF-")),
    ".png": ("image/png", lambda head: head.startswith(b"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", lambda head: head.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda head: head.startswith(b"\xff\xd8\xff")),
}


def detect(upload):
    """Returns the content type if the name and the real file content agree, else raises."""
    name = upload.name.lower()
    ext = name[name.rfind(".") :] if "." in name else ""
    if ext not in KINDS:
        raise serializers.ValidationError("Upload a PDF, PNG or JPG file.")
    content_type, matches = KINDS[ext]
    head = upload.read(16)
    upload.seek(0)
    if not matches(head):
        raise serializers.ValidationError(f"This file is not a real {ext.lstrip('.').upper()} file.")
    return content_type


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = PersonDocument
        fields = [
            "id",
            "doc_type",
            "title",
            "file",
            "original_name",
            "content_type",
            "size",
            "expires_on",
            "is_expired",
            "review_status",
            "review_note",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "original_name",
            "content_type",
            "size",
            "review_status",
            "review_note",
            "reviewed_at",
            "created_at",
        ]

    def validate_file(self, upload):
        if upload.size > MAX_BYTES:
            raise serializers.ValidationError("The file is larger than 5 MB.")
        self.context["detected_type"] = detect(upload)
        return upload

    def get_is_expired(self, obj):
        return bool(obj.expires_on and obj.expires_on < date.today())

    def create(self, validated):
        upload = validated["file"]
        return super().create(
            validated
            | {"original_name": upload.name[:255], "content_type": self.context["detected_type"], "size": upload.size}
        )
