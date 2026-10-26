"""API schemas for company choices and manually maintained lead facts."""

import re

from rest_framework import serializers

from core.models import Company, Lead, User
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
    owner_display_name = serializers.SerializerMethodField()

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
            "owner_display_name",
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
            "owner_display_name",
            "stage",
            "created_at",
            "updated_at",
        ]

    def get_owner_display_name(self, lead: Lead) -> str | None:
        if lead.owner is None:
            return None
        return lead.owner.get_full_name().strip() or lead.owner.username

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        instance = self.instance
        contact_name = attrs.get(
            "contact_name", instance.contact_name if instance is not None else ""
        )
        email = attrs.get("business_email", instance.business_email if instance is not None else "")
        phone = attrs.get("phone", instance.phone if instance is not None else "")
        company = attrs.get("company", instance.company if instance is not None else None)

        if not isinstance(contact_name, str) or not normalize_name(contact_name):
            raise serializers.ValidationError({"contact_name": "Contact name is required."})
        if not email and not phone and company is None:
            raise serializers.ValidationError("Provide a business email, phone number, or company.")
        if phone and (
            not isinstance(phone, str)
            or not re.fullmatch(r"\+?[0-9](?:[0-9 ().-]{0,62}[0-9])?", phone.strip())
        ):
            raise serializers.ValidationError(
                {"phone": "Enter a phone number using digits and common separators."}
            )
        return attrs

    def create(self, validated_data: dict[str, object]) -> Lead:
        if not validated_data.get("source"):
            validated_data["source"] = "Manual entry"
        return super().create(validated_data)


class LeadCreateSerializer(LeadSerializer):
    """Allow explicit ownership on creation only for manager/admin views."""

    owner = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True, role=User.Role.CALLER),
        required=False,
        allow_null=True,
    )

    class Meta(LeadSerializer.Meta):
        read_only_fields = [
            field for field in LeadSerializer.Meta.read_only_fields if field != "owner"
        ]
