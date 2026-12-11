from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.html import format_html

from .models import Deposit, OfferPurchase, OfferSettlement, Status, User, Withdrawal


class AddUserForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ("email", "full_name")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = AddUserForm
    ordering = ("-created_at",)
    list_display = ("email", "full_name", "balance", "referral_code", "is_staff", "created_at")
    readonly_fields = ("referral_code",)
    search_fields = ("email", "full_name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos", {"fields": ("full_name", "avatar", "balance")}),
        ("Referidos", {"fields": ("referral_code", "referred_by")}),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "full_name", "password1", "password2")}),
    )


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
    list_display = ("id", "user", "amount", "status", "created_at", _thumb)
    list_filter = ("status", "created_at")
    search_fields = ("user__email", "user__full_name")
    readonly_fields = ("user", "amount", "receipt", "created_at", "reviewed_at", "reviewed_by")
    actions = ["aprobar", "rechazar"]

    @admin.action(description="Aprobar depósitos seleccionados")
    def aprobar(self, request, queryset):
        done = 0
        for pk in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                dep = Deposit.objects.select_for_update().get(pk=pk)
                if dep.status != Status.PENDING:
                    continue
                User.objects.filter(pk=dep.user_id).update(balance=F("balance") + dep.amount)
                dep.status = Status.APPROVED
                dep.reviewed_at = timezone.now()
                dep.reviewed_by = request.user
                dep.save(update_fields=["status", "reviewed_at", "reviewed_by"])
                done += 1
        self.message_user(request, f"{done} depósito(s) acreditado(s).", messages.SUCCESS)

    @admin.action(description="Rechazar depósitos seleccionados")
    def rechazar(self, request, queryset):
        n = queryset.filter(status=Status.PENDING).update(
            status=Status.REJECTED, reviewed_at=timezone.now(), reviewed_by=request.user
        )
        self.message_user(request, f"{n} depósito(s) rechazado(s).", messages.WARNING)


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
