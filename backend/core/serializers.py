"""Stable API schemas for company and lead facts; workflows arrive in S07+."""

from rest_framework import serializers

from core.models import Company, Lead
from core.normalization import normalize_name


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "normalized_name",
            "domain",
            "website",
            "industry",
            "city",
            "country",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "normalized_name", "created_at", "updated_at"]

    def validate_name(self, value: str) -> str:
        if not normalize_name(value):
            raise serializers.ValidationError("Company name cannot be blank.")
        return " ".join(value.split())


class LeadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lead
        fields = [
            "id",
            "contact_name",
            "normalized_contact_name",
            "designation",
            "company",
            "business_email",
            "normalized_email",
            "phone",
            "normalized_phone",
            "city",
            "country",
            "industry",
            "source",
            "logistics_needs",
            "trade_lanes",
            "owner",
            "stage",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "normalized_contact_name",
            "normalized_email",
            "normalized_phone",
            "owner",
            "stage",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        instance = self.instance
        contact_name = attrs.get(
            "contact_name", instance.contact_name if instance is not None else ""
        )
        email = attrs.get(
            "business_email", instance.business_email if instance is not None else ""
        )
        phone = attrs.get("phone", instance.phone if instance is not None else "")
        company = attrs.get("company", instance.company if instance is not None else None)

        if not isinstance(contact_name, str) or not normalize_name(contact_name):
            raise serializers.ValidationError(
                {"contact_name": "Contact name is required."}
            )
        if not email and not phone and company is None:
            raise serializers.ValidationError(
                "Provide a business email, phone number, or company."
            )
        return attrs
