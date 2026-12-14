from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django import forms
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    Deposit,
    DepositStatus,
    OfferPurchase,
    OfferSettlement,
    PointRedemption,
    ReferralCommission,
    ReferralPointCredit,
    Status,
    User,
    Withdrawal,
)


class AddUserForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ("email", "username", "first_name", "last_name", "phone", "full_name")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = AddUserForm
    ordering = ("-created_at",)
    list_display = ("registered_first_name", "registered_last_name", "email")
    list_per_page = 50
    show_full_result_count = False
    change_list_template = "admin/wallet/user/change_list.html"
    readonly_fields = ("referral_code",)
    search_fields = ("email", "username", "full_name", "phone")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos", {"fields": ("username", "first_name", "last_name", "full_name", "phone", "avatar", "balance", "rvpoints")}),
        ("Referidos", {"fields": ("referral_code", "referred_by")}),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "username", "first_name", "last_name", "phone", "full_name", "password1", "password2")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_staff=False, is_superuser=False)

    @admin.display(description="Nombre", ordering="first_name")
    def registered_first_name(self, obj):
        return obj.first_name or (obj.full_name.split(maxsplit=1)[0] if obj.full_name else "—")

    @admin.display(description="Apellido", ordering="last_name")
    def registered_last_name(self, obj):
        return obj.last_name or (obj.full_name.split(maxsplit=1)[1] if len(obj.full_name.split(maxsplit=1)) > 1 else "—")

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context=extra_context)
        context = getattr(response, "context_data", None)
        if context is not None and context.get("cl") is not None:
            context["total_registered_users"] = context["cl"].result_count
        return response


def _thumb(obj):
    if obj.receipt:
        return format_html(
            '<a href="{}" target="_blank"><img src="{}" style="height:60px;border-radius:6px"></a>',
            obj.receipt.url,
            obj.receipt.url,
        )
    return "—"


_thumb.short_description = "comprobante"


@admin.register(Deposit)
class DepositAdmin(admin.ModelAdmin):
    list_display = ("reference", "user", "amount", "payment_status", "created_at", _thumb)
    list_filter = ("status", "created_at")
    search_fields = ("reference", "user__email", "user__full_name")
    readonly_fields = ("reference", "user", "amount", "receipt_preview", "created_at", "reviewed_at", "reviewed_by")
    fields = ("reference", "user", "amount", "status", "receipt_preview", "rejection_reason", "created_at", "reviewed_at", "reviewed_by")

    class DepositForm(forms.ModelForm):
        class Meta:
            model = Deposit
            fields = "__all__"

        def clean(self):
            cleaned = super().clean()
            status = cleaned.get("status")
            reason = (cleaned.get("rejection_reason") or "").strip()
            if status == DepositStatus.APPROVED and (
                not self.instance.pk or self.instance.status != DepositStatus.PROCESSING
            ):
                self.add_error("status", "Primero la persona debe informar que realizó el pago.")
            if status == DepositStatus.REJECTED and not reason:
                self.add_error("rejection_reason", "Indicá el motivo que verá la persona.")
            if self.instance.pk and self.instance.status in (DepositStatus.APPROVED, DepositStatus.REJECTED) and status != self.instance.status:
                self.add_error("status", "Una solicitud ya resuelta no se puede reabrir ni cambiar de resultado.")
            return cleaned

    form = DepositForm

    @admin.display(description="Estado", ordering="status")
    def payment_status(self, obj):
        if obj.status == DepositStatus.PROCESSING:
            return "Pago informado · revisar cuenta bancaria"
        return obj.get_status_display()

    @admin.display(description="Comprobante adjuntado")
    def receipt_preview(self, obj):
        return _thumb(obj)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        previous_status = None
        if change:
            previous_status = Deposit.objects.select_for_update().get(pk=obj.pk).status
        if obj.status in (DepositStatus.APPROVED, DepositStatus.REJECTED) and previous_status != obj.status:
            obj.reviewed_at = timezone.now()
            obj.reviewed_by = request.user
        if obj.status == DepositStatus.APPROVED and previous_status != DepositStatus.APPROVED:
            User.objects.filter(pk=obj.user_id).update(balance=F("balance") + obj.amount)
        if obj.status == DepositStatus.REJECTED:
            obj.rejection_reason = obj.rejection_reason.strip()
        super().save_model(request, obj, form, change)


@admin.register(Withdrawal)
class WithdrawalAdmin(admin.ModelAdmin):
    list_display = (
        "id", "user", "amount", "fee", "net", "dest_type",
        "destination", "holder", "contact_email", "contact_phone", "dni", "in_window", "status", "created_at",
    )
    list_filter = ("status", "dest_type", "created_at")
    search_fields = ("user__email", "holder", "contact_email", "contact_phone", "dni", "destination")
    readonly_fields = ("user", "amount", "fee", "net", "in_window", "created_at", "reviewed_at", "reviewed_by")
    actions = ["aprobar", "rechazar"]

    @admin.action(description="Aprobar retiros seleccionados")
    def aprobar(self, request, queryset):
        n = queryset.filter(status=Status.PENDING).update(
            status=Status.APPROVED, reviewed_at=timezone.now(), reviewed_by=request.user
        )
        self.message_user(request, f"{n} retiro(s) aprobado(s).", messages.SUCCESS)

    @admin.action(description="Rechazar retiros y devolver saldo")
    def rechazar(self, request, queryset):
        done = 0
        for pk in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                w = Withdrawal.objects.select_for_update().get(pk=pk)
                if w.status != Status.PENDING:
                    continue
                User.objects.filter(pk=w.user_id).update(balance=F("balance") + w.amount)
                w.status = Status.REJECTED
                w.reviewed_at = timezone.now()
                w.reviewed_by = request.user
                w.save(update_fields=["status", "reviewed_at", "reviewed_by"])
                done += 1
        self.message_user(request, f"{done} retiro(s) rechazado(s) y saldo devuelto.", messages.WARNING)


@admin.register(OfferPurchase)
class OfferPurchaseAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "offer_name", "investment", "gain", "daily_gain", "daily_credits_count", "cycle_days", "state", "purchased_at", "matures_at", "completed_at")
    list_filter = ("state", "offer_code", "purchased_at")
    search_fields = ("user__email", "offer_name")
    readonly_fields = ("user", "offer_code", "offer_name", "investment", "gain", "daily_gain", "daily_credits_count", "cycle_days", "state", "purchased_at", "matures_at", "completed_at")


@admin.register(OfferSettlement)
class OfferSettlementAdmin(admin.ModelAdmin):
    list_display = ("id", "purchase", "kind", "day_number", "amount", "created_at")
    list_filter = ("kind", "created_at")
    search_fields = ("purchase__user__email", "purchase__offer_name")
    readonly_fields = ("purchase", "kind", "day_number", "amount", "created_at")


@admin.register(ReferralPointCredit)
class ReferralPointCreditAdmin(admin.ModelAdmin):
    list_display = ("id", "referrer", "referred_user", "points", "qualifying_purchase", "created_at")
    list_filter = ("created_at",)
    search_fields = ("referrer__email", "referred_user__email", "referred_user__full_name")
    readonly_fields = ("referrer", "referred_user", "qualifying_purchase", "points", "created_at")


@admin.register(ReferralCommission)
class ReferralCommissionAdmin(admin.ModelAdmin):
    list_display = ("id", "referrer", "referred_user", "purchase", "amount", "rate", "created_at")
    list_filter = ("created_at",)
    search_fields = ("referrer__email", "referred_user__email", "referred_user__full_name")
    readonly_fields = ("referrer", "referred_user", "purchase", "amount", "rate", "created_at")


@admin.register(PointRedemption)
class PointRedemptionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "reward_name", "reward_code", "points", "cash_amount", "status", "created_at", "reviewed_at", "reviewed_by")
    list_filter = ("status", "created_at")
    search_fields = ("user__email", "user__full_name")
    readonly_fields = ("user", "reward_type", "reward_code", "reward_name", "points", "cash_amount", "created_at", "reviewed_at", "reviewed_by")
    actions = ("approve_and_credit", "reject_and_refund")

    @admin.action(description="Aprobar canjes (efectivo acredita saldo; productos requieren gestionar entrega)")
    def approve_and_credit(self, request, queryset):
        done = 0
        for pk in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                redemption = PointRedemption.objects.select_for_update().get(pk=pk)
                if redemption.status != Status.PENDING:
                    continue
                if redemption.reward_type == PointRedemption.Reward.CASH:
                    user = User.objects.select_for_update().get(pk=redemption.user_id)
                    user.balance += redemption.cash_amount
                    user.save(update_fields=("balance",))
                redemption.status = Status.APPROVED
                redemption.reviewed_at = timezone.now()
                redemption.reviewed_by = request.user
                redemption.save(update_fields=("status", "reviewed_at", "reviewed_by"))
                done += 1
        self.message_user(request, f"{done} canje(s) aprobado(s). Efectivo acreditado al saldo real; gestionar la entrega de productos y códigos.", messages.SUCCESS)

    @admin.action(description="Rechazar canjes y devolver RVPOINTS")
    def reject_and_refund(self, request, queryset):
        done = 0
        for pk in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                redemption = PointRedemption.objects.select_for_update().get(pk=pk)
                if redemption.status != Status.PENDING:
                    continue
                user = User.objects.select_for_update().get(pk=redemption.user_id)
                user.rvpoints += redemption.points
                user.save(update_fields=("rvpoints",))
                redemption.status = Status.REJECTED
                redemption.reviewed_at = timezone.now()
                redemption.reviewed_by = request.user
                redemption.save(update_fields=("status", "reviewed_at", "reviewed_by"))
                done += 1
        self.message_user(request, f"{done} canje(s) rechazado(s); RVPOINTS devueltos.", messages.WARNING)
