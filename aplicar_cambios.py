#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Aplica los cambios de comisiones por referido (10%) y Proyectos aeronauticos."""

import datetime
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
VERSION = "20261214-proyectos-ref10pct1"
BACKUP_DIR = os.path.join(ROOT, "_backup_aplicar", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))

# Referencias de estáticos que llevan cache-busting
STATIC_ASSETS = ("wallet/app.css", "wallet/app.js")


def die(msg):
    print("\nERROR: " + msg)
    sys.exit(1)


def read(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def backup(rel):
    src = os.path.join(ROOT, rel)
    if not os.path.isfile(src):
        return
    dst = os.path.join(BACKUP_DIR, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def bump_asset_versions(html_text):
    """Deja siempre ?v=VERSION en app.css y app.js, sin importar la versión previa."""
    for asset in STATIC_ASSETS:
        pattern = re.compile(r"(\{%\s*static\s+'" + re.escape(asset) + r"'\s*%\})(?!\?v=)")
        html_text, added = pattern.subn(lambda m: m.group(1) + "?v=" + VERSION, html_text)
        if not added:
            print("  AVISO  no encontré la referencia a %s en la plantilla" % asset)
    html_text, bumped = re.subn(r"\?v=[0-9A-Za-z._-]+", "?v=" + VERSION, html_text)
    print("  OK  versionado de estáticos normalizado (%d referencias)" % bumped)
    return html_text


if not os.path.isfile(os.path.join(ROOT, "manage.py")) or not os.path.isdir(os.path.join(ROOT, "wallet")):
    die("Poné este script en la raíz del proyecto (donde está manage.py) y volvé a ejecutarlo.")

print("Carpeta: " + ROOT)
print("Copia de seguridad en: " + BACKUP_DIR)

FILES = {}

FILES["wallet/rules.py"] = r'''from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

FEE_RATE = Decimal("0.027")
REFERRAL_RATE = Decimal("0.10")
WINDOW_START = 10
WINDOW_END = 20


def q(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def withdrawals_open(moment=None) -> bool:
    now = timezone.localtime(moment or timezone.now())
    return now.weekday() < 5 and WINDOW_START <= now.hour < WINDOW_END


def commission(amount: Decimal) -> Decimal:
    return q(Decimal(amount) * FEE_RATE)


def referral_commission(amount: Decimal) -> Decimal:
    return q(Decimal(amount) * REFERRAL_RATE)
'''

FILES["wallet/models.py"] = r'''import secrets
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

from .rules import commission, q


def make_referral_code():
    return secrets.token_hex(5).upper()


def avatar_path(instance, filename):
    ext = Path(filename).suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    return f"avatars/{timezone.now():%Y/%m}/{uuid4().hex}{ext}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("El email es obligatorio")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create(email, password, **extra)


class User(AbstractUser):
    username = models.CharField("nombre de usuario", max_length=30, unique=True)
    email = models.EmailField("email", unique=True)
    first_name = models.CharField("nombre", max_length=80, blank=True, default="")
    last_name = models.CharField("apellido", max_length=80, blank=True, default="")
    full_name = models.CharField("nombre completo", max_length=120)
    phone = models.CharField("teléfono celular", max_length=24, blank=True, default="")
    balance = models.DecimalField("saldo", max_digits=14, decimal_places=2, default=Decimal("0.00"))
    rvpoints = models.PositiveBigIntegerField("RVPOINTS disponibles", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    avatar = models.ImageField("foto de perfil", upload_to=avatar_path, blank=True, null=True)
    referral_code = models.CharField("código de invitación", max_length=10, unique=True, default=make_referral_code, editable=False)
    referred_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="referrals")

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "full_name"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"


class Status(models.TextChoices):
    PENDING = "pendiente", "Pendiente"
    APPROVED = "aprobado", "Aprobado"
    REJECTED = "rechazado", "Rechazado"


class DepositStatus(models.TextChoices):
    PENDING = "pendiente", "Pendiente de pago"
    PROCESSING = "procesando", "En revisión"
    APPROVED = "aprobado", "Aprobado"
    REJECTED = "rechazado", "Rechazado"


def receipt_path(instance, filename):
    ext = Path(filename).suffix.lower() or ".jpg"
    return f"comprobantes/{timezone.now():%Y/%m}/{uuid4().hex}{ext}"


def make_deposit_reference():
    return f"RV-{timezone.now():%y%m%d}-{secrets.token_hex(4).upper()}"


class Deposit(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="deposits")
    amount = models.DecimalField("monto", max_digits=14, decimal_places=2)
    reference = models.CharField("referencia", max_length=24, unique=True, default=make_deposit_reference)
    receipt = models.ImageField("comprobante", upload_to=receipt_path, blank=True, null=True)
    status = models.CharField("estado", max_length=12, choices=DepositStatus.choices, default=DepositStatus.PENDING)
    rejection_reason = models.TextField("motivo de rechazo", blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="deposits_reviewed"
    )

    class Meta:
        verbose_name = "depósito"
        verbose_name_plural = "depósitos"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Depósito {self.pk} · ${self.amount}"


class Withdrawal(models.Model):
    class Dest(models.TextChoices):
        CBU = "CBU", "CBU"
        CVU = "CVU", "CVU"
        ALIAS = "Alias", "Alias"

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="withdrawals")
    dest_type = models.CharField("tipo", max_length=8, choices=Dest.choices)
    destination = models.CharField("destino", max_length=40)
    holder = models.CharField("titular", max_length=120)
    contact_email = models.EmailField("correo de contacto", blank=True, default="")
    contact_phone = models.CharField("teléfono de contacto", max_length=24, blank=True, default="")
    dni = models.CharField("DNI", max_length=8, blank=True, default="")
    amount = models.DecimalField("monto", max_digits=14, decimal_places=2)
    fee = models.DecimalField("comisión", max_digits=14, decimal_places=2)
    net = models.DecimalField("neto", max_digits=14, decimal_places=2)
    in_window = models.BooleanField(default=False)
    status = models.CharField("estado", max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="withdrawals_reviewed"
    )

    class Meta:
        verbose_name = "retiro"
        verbose_name_plural = "retiros"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.amount = q(self.amount)
        self.fee = commission(self.amount)
        self.net = q(self.amount - self.fee)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Retiro {self.pk} · ${self.amount}"


class OfferPurchase(models.Model):
    class State(models.TextChoices):
        ACTIVE = "activa", "Activa"
        COMPLETED = "completada", "Completada"

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="offer_purchases")
    offer_code = models.CharField(max_length=32)
    offer_name = models.CharField("oferta", max_length=80)
    investment = models.DecimalField("ingreso invertido", max_digits=14, decimal_places=2)
    gain = models.DecimalField("ganancia", max_digits=14, decimal_places=2)
    daily_gain = models.DecimalField("ganancia diaria", max_digits=14, decimal_places=2, null=True, blank=True)
    cycle_days = models.PositiveSmallIntegerField("ciclo en días")
    daily_credits_count = models.PositiveSmallIntegerField(default=0)
    state = models.CharField(max_length=12, choices=State.choices, default=State.ACTIVE)
    purchased_at = models.DateTimeField(default=timezone.now)
    matures_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "compra de oferta"
        verbose_name_plural = "compras de ofertas"
        ordering = ["-purchased_at"]
        indexes = [models.Index(fields=["user", "state", "matures_at"], name="offer_user_due_idx")]

    @property
    def amount_at_maturity(self):
        return self.investment + self.gain

    def __str__(self):
        return f"{self.offer_name} · {self.user.email}"


class ReferralPointCredit(models.Model):
    referrer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="referral_point_credits")
    referred_user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="referral_point_credit")
    qualifying_purchase = models.ForeignKey(
        OfferPurchase, null=True, blank=True, on_delete=models.SET_NULL, related_name="referral_point_credits"
    )
    points = models.PositiveIntegerField("RVPOINTS acreditados", default=3000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "acreditación de RVPOINTS por referido"
        verbose_name_plural = "acreditaciones de RVPOINTS por referidos"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.points} RVPOINTS · {self.referred_user.email}"


class ReferralCommission(models.Model):
    """10% de la inversión de un referido, acreditado en el saldo real del referente."""

    referrer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="referral_commissions")
    referred_user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="referral_commissions_generated")
    purchase = models.OneToOneField(OfferPurchase, on_delete=models.CASCADE, related_name="referral_commission")
    amount = models.DecimalField("comisión acreditada", max_digits=14, decimal_places=2)
    rate = models.DecimalField("tasa aplicada", max_digits=5, decimal_places=4, default=Decimal("0.1000"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "comisión por referido"
        verbose_name_plural = "comisiones por referido"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.amount} · {self.referrer.email} ← {self.referred_user.email}"


class PointRedemption(models.Model):
    class Reward(models.TextChoices):
        CASH = "efectivo", "Efectivo"
        SMARTPHONE = "celular", "Celular"
        PRODUCT = "producto", "Producto"

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="point_redemptions")
    reward_type = models.CharField("recompensa", max_length=12, choices=Reward.choices, default=Reward.CASH)
    reward_code = models.CharField("código de recompensa", max_length=64, blank=True, default="")
    reward_name = models.CharField("producto o recompensa", max_length=180, blank=True, default="")
    points = models.PositiveIntegerField("RVPOINTS usados", default=500000)
    cash_amount = models.DecimalField("pesos a acreditar", max_digits=14, decimal_places=2, default=Decimal("800000.00"))
    status = models.CharField("estado", max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="point_redemptions_reviewed"
    )

    class Meta:
        verbose_name = "canje de RVPOINTS"
        verbose_name_plural = "canjes de RVPOINTS"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Canje {self.pk} · {self.user.email} · {self.status}"


class OfferSettlement(models.Model):
    class Kind(models.TextChoices):
        DAILY_GAIN = "ganancia_diaria", "Ganancia diaria"
        CYCLE_END = "cierre_ciclo", "Cierre de ciclo"

    purchase = models.ForeignKey(OfferPurchase, on_delete=models.CASCADE, related_name="settlements")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    day_number = models.PositiveSmallIntegerField()
    amount = models.DecimalField("importe acreditado", max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "acreditación de oferta"
        verbose_name_plural = "acreditaciones de ofertas"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["purchase", "day_number"], name="unique_offer_settlement_day")
        ]

    def __str__(self):
        return f"{self.purchase.offer_name} · día {self.day_number} · ${self.amount}"
'''

FILES["wallet/migrations/0010_referral_commission.py"] = r'''import decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("wallet", "0009_deposit_reference_and_review_flow"),
    ]

    operations = [
        migrations.CreateModel(
            name="ReferralCommission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14, verbose_name="comisión acreditada")),
                ("rate", models.DecimalField(decimal_places=4, default=decimal.Decimal("0.1000"), max_digits=5, verbose_name="tasa aplicada")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("purchase", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="referral_commission", to="wallet.offerpurchase")),
                ("referred_user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referral_commissions_generated", to=settings.AUTH_USER_MODEL)),
                ("referrer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referral_commissions", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "comisión por referido",
                "verbose_name_plural": "comisiones por referido",
                "ordering": ["-created_at"],
            },
        ),
    ]
'''

FILES["wallet/offers.py"] = r'''from decimal import Decimal


OFFERS = (
    {"code": "proyecto-01", "category": "proyecto", "name": "Proyecto aeronáutico 1", "image": "comercio-proyecto-diario-preview.jpg", "investment": Decimal("20000.00"), "gain": Decimal("360000.00"), "cycle_days": 180, "daily_gain": Decimal("2000.00")},
    {"code": "proyecto-02", "category": "proyecto", "name": "Proyecto aeronáutico 2", "image": "proyecto-aeronautico-02.jpg", "investment": Decimal("50000.00"), "gain": Decimal("900000.00"), "cycle_days": 180, "daily_gain": Decimal("5000.00")},
    {"code": "proyecto-03", "category": "proyecto", "name": "Proyecto aeronáutico 3", "image": "proyecto-aeronautico-03.jpg", "investment": Decimal("130000.00"), "gain": Decimal("2520000.00"), "cycle_days": 180, "daily_gain": Decimal("14000.00")},
    {"code": "basico-diario-01", "category": "basic", "name": "Ganancia diaria con pago diario", "image": "comercio-inicial-ciclo-diario.jpg", "investment": Decimal("20000.00"), "gain": Decimal("144000.00"), "cycle_days": 80, "daily_gain": Decimal("1800.00")},
    {"code": "comercio-01", "category": "basic", "name": "Comercio inicial", "image": "comercio-01.jpg", "investment": Decimal("14899.00"), "gain": Decimal("22700.00"), "cycle_days": 10, "daily_gain": None},
    {"code": "comercio-02", "category": "basic", "name": "Comercio secundario", "image": "comercio-02.jpg", "investment": Decimal("25000.00"), "gain": Decimal("40900.00"), "cycle_days": 8, "daily_gain": None},
    {"code": "comercio-03", "category": "basic", "name": "Comercio terciario", "image": "comercio-03.jpg", "investment": Decimal("42500.00"), "gain": Decimal("70700.00"), "cycle_days": 6, "daily_gain": None},
    {"code": "comercio-04", "category": "basic", "name": "Comercio cuaternario", "image": "comercio-04.jpg", "investment": Decimal("82000.00"), "gain": Decimal("130000.00"), "cycle_days": 5, "daily_gain": None},
    {"code": "comercio-05", "category": "basic", "name": "Comercio quinario", "image": "comercio-05.jpg", "investment": Decimal("100000.00"), "gain": Decimal("170000.00"), "cycle_days": 4, "daily_gain": None},
    {"code": "comercio-06", "category": "basic", "name": "Comercio senario", "image": "comercio-06.jpg", "investment": Decimal("142800.00"), "gain": Decimal("250000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "comercio-07", "category": "basic", "name": "Comercio septenario", "image": "comercio-07.jpg", "investment": Decimal("200000.00"), "gain": Decimal("430000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "comercio-08", "category": "basic", "name": "Comercio octonario", "image": "comercio-08.jpg", "investment": Decimal("350000.00"), "gain": Decimal("600000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "diario-01", "category": "daily", "name": "Comercio diario 1", "image": "comercio-diario-01.jpg", "investment": Decimal("30000.00"), "gain": Decimal("125000.00"), "cycle_days": 50, "daily_gain": Decimal("2500.00")},
    {"code": "diario-02", "category": "daily", "name": "Comercio diario 2", "image": "comercio-diario-02.jpg", "investment": Decimal("120000.00"), "gain": Decimal("315000.00"), "cycle_days": 70, "daily_gain": Decimal("4500.00")},
    {"code": "diario-03", "category": "daily", "name": "Comercio diario 3", "image": "comercio-diario-03.jpg", "investment": Decimal("500000.00"), "gain": Decimal("920000.00"), "cycle_days": 80, "daily_gain": Decimal("11500.00")},
    {"code": "diario-04", "category": "daily", "name": "Comercio diario 4", "image": "comercio-diario-04.jpg", "investment": Decimal("70000.00"), "gain": Decimal("1050000.00"), "cycle_days": 70, "daily_gain": Decimal("15000.00")},
    {"code": "diario-05", "category": "daily", "name": "Comercio diario 5", "image": "comercio-diario-05.jpg", "investment": Decimal("150000.00"), "gain": Decimal("3000000.00"), "cycle_days": 150, "daily_gain": Decimal("20000.00")},
    {"code": "diario-06", "category": "daily", "name": "Comercio diario 6", "image": "comercio-diario-06.jpg", "investment": Decimal("200000.00"), "gain": Decimal("6282000.00"), "cycle_days": 180, "daily_gain": Decimal("34900.00")},
    {"code": "diario-07", "category": "daily", "name": "Comercio diario 7", "image": "comercio-diario-07.jpg", "investment": Decimal("350000.00"), "gain": Decimal("5000000.00"), "cycle_days": 100, "daily_gain": Decimal("50000.00")},
    {"code": "diario-08", "category": "daily", "name": "Comercio diario 8", "image": "comercio-diario-08.jpg", "investment": Decimal("500000.00"), "gain": Decimal("11700000.00"), "cycle_days": 130, "daily_gain": Decimal("90000.00")},
    {"code": "diario-09", "category": "daily", "name": "Comercio diario 9", "image": "comercio-diario-09.jpg", "investment": Decimal("750000.00"), "gain": Decimal("21750000.00"), "cycle_days": 150, "daily_gain": Decimal("145000.00")},
    {"code": "diario-10", "category": "daily", "name": "Comercio diario 10", "image": "comercio-diario-10.jpg", "investment": Decimal("1500000.00"), "gain": Decimal("63000000.00"), "cycle_days": 210, "daily_gain": Decimal("300000.00")},
    {"code": "hot-01", "category": "hot", "name": "Comercio Hot 1", "image": "comercio-hot-01.jpg", "investment": Decimal("1000000.00"), "gain": Decimal("7500000.00"), "cycle_days": 15, "daily_gain": Decimal("500000.00")},
    {"code": "hot-02", "category": "hot", "name": "Comercio Hot 2", "image": "comercio-hot-02.jpg", "investment": Decimal("1850000.00"), "gain": Decimal("12000000.00"), "cycle_days": 15, "daily_gain": Decimal("800000.00")},
    {"code": "hot-03", "category": "hot", "name": "Comercio Hot 3", "image": "comercio-hot-03.jpg", "investment": Decimal("2500000.00"), "gain": Decimal("32500000.00"), "cycle_days": 25, "daily_gain": Decimal("1300000.00")},
    {"code": "superhot-01", "category": "superhot", "name": "Comercio Super Hot 1", "image": "comercio-superhot-01.jpg", "investment": Decimal("500000.00"), "gain": Decimal("2400000.00"), "cycle_days": 2, "daily_gain": Decimal("1200000.00")},
    {"code": "superhot-02", "category": "superhot", "name": "Comercio Super Hot 2", "image": "comercio-superhot-02.jpg", "investment": Decimal("1700000.00"), "gain": Decimal("7200000.00"), "cycle_days": 2, "daily_gain": Decimal("3600000.00")},
    {"code": "superhot-03", "category": "superhot", "name": "Comercio Super Hot 3", "image": "comercio-superhot-03.jpg", "investment": Decimal("4000000.00"), "gain": Decimal("8900000.00"), "cycle_days": 1, "daily_gain": Decimal("8900000.00")},
)

OFFERS_BY_CODE = {offer["code"]: offer for offer in OFFERS}
'''

FILES["wallet/views.py"] = r'''import json
import mimetypes
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.db import transaction
from django.db.models import Count, F, Sum
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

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
from .offers import OFFERS, OFFERS_BY_CODE
from .rewards import REWARDS, REWARDS_BY_CODE
from .rules import REFERRAL_RATE, commission, referral_commission, withdrawals_open

CBU_RE = re.compile(r"^\d{22}$")
ALIAS_RE = re.compile(r"^[A-Za-z0-9.\-]{6,20}$")
RVPOINTS_PER_QUALIFIED_REFERRAL = 3000
CASH_REDEMPTION_POINTS = 500000
CASH_REDEMPTION_AMOUNT = Decimal("800000.00")


def jerr(msg, code=400):
    return JsonResponse({"error": msg}, status=code)


def payload(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return {}


def api_login_required(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        if not request.user.is_authenticated:
            return jerr("Sesión vencida", 401)
        return view(request, *a, **kw)

    return wrapper


@require_GET
def private_media(request, media_path):
    if not request.user.is_authenticated:
        return jerr("Sesión vencida", 401)

    if media_path.startswith("comprobantes/"):
        deposit = Deposit.objects.filter(receipt=media_path).only("user_id", "receipt").first()
        if not deposit or (not request.user.is_staff and deposit.user_id != request.user.id):
            raise Http404
    elif media_path.startswith("avatars/"):
        owner = User.objects.filter(avatar=media_path).only("id").first()
        if not owner or (not request.user.is_staff and owner.id != request.user.id):
            raise Http404
    else:
        raise Http404

    media_root = settings.MEDIA_ROOT.resolve()
    try:
        file_path = (media_root / media_path).resolve(strict=True)
        file_path.relative_to(media_root)
    except (OSError, ValueError):
        raise Http404
    if not file_path.is_file():
        raise Http404

    response = FileResponse(
        file_path.open("rb"),
        content_type=mimetypes.guess_type(file_path.name)[0] or "application/octet-stream",
    )
    response["Content-Disposition"] = "inline"
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def settle_matured_purchases(user):
    now = timezone.now()
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        active_purchases = list(
            OfferPurchase.objects.select_for_update()
            .filter(user=locked_user, state=OfferPurchase.State.ACTIVE)
            .order_by("purchased_at", "pk")
        )
        total = Decimal("0.00")
        credits_posted = 0
        offers_completed = 0
        for purchase in active_purchases:
            if purchase.daily_gain is None:
                if purchase.matures_at > now:
                    continue
                settlement, created = OfferSettlement.objects.get_or_create(
                    purchase=purchase,
                    day_number=purchase.cycle_days,
                    defaults={
                        "kind": OfferSettlement.Kind.CYCLE_END,
                        "amount": purchase.amount_at_maturity,
                    },
                )
                if created:
                    total += settlement.amount
                    credits_posted += 1
                purchase.state = OfferPurchase.State.COMPLETED
                purchase.completed_at = now
                purchase.save(update_fields=["state", "completed_at"])
                offers_completed += 1
                continue

            while purchase.daily_credits_count < purchase.cycle_days:
                day_number = purchase.daily_credits_count + 1
                if purchase.purchased_at + timedelta(days=day_number) > now:
                    break
                final_day = day_number == purchase.cycle_days
                amount = purchase.daily_gain + (purchase.investment if final_day else Decimal("0.00"))
                settlement, created = OfferSettlement.objects.get_or_create(
                    purchase=purchase,
                    day_number=day_number,
                    defaults={
                        "kind": OfferSettlement.Kind.CYCLE_END if final_day else OfferSettlement.Kind.DAILY_GAIN,
                        "amount": amount,
                    },
                )
                if created:
                    total += settlement.amount
                    credits_posted += 1
                purchase.daily_credits_count = day_number
                if final_day:
                    purchase.state = OfferPurchase.State.COMPLETED
                    purchase.completed_at = now
                    offers_completed += 1
                purchase.save(update_fields=["daily_credits_count", "state", "completed_at"] if final_day else ["daily_credits_count"])
        if total:
            locked_user.balance += total
            locked_user.save(update_fields=["balance"])
    return {"credits": credits_posted, "completed": offers_completed}


def me_json(user, request):
    settlement_summary = settle_matured_purchases(user)
    user.refresh_from_db(fields=["balance", "rvpoints"])
    today = timezone.localdate()
    today_fees = Withdrawal.objects.filter(user=user, created_at__date=today).aggregate(total=Sum("fee"))["total"]
    total_fees = Withdrawal.objects.filter(user=user).aggregate(total=Sum("fee"))["total"]
    total_income = Deposit.objects.filter(user=user, status=DepositStatus.APPROVED).aggregate(total=Sum("amount"))["total"]
    referral_commission_total = ReferralCommission.objects.filter(referrer=user).aggregate(total=Sum("amount"))["total"]
    registered_referral_count = User.objects.filter(referred_by=user).count()
    referral_count = ReferralPointCredit.objects.filter(referrer=user).count()
    if not user.referral_code:
        user.referral_code = User._meta.get_field("referral_code").get_default()
        user.save(update_fields=["referral_code"])
    return {
        "id": user.pk,
        "full_name": user.full_name,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "username": user.username,
        "phone": user.phone,
        "email": user.email,
        "balance": str(user.balance),
        "rvpoints": user.rvpoints,
        "avatar_url": request.build_absolute_uri(user.avatar.url) if user.avatar else "",
        "referral_code": user.referral_code,
        "referral_link": f"{request.build_absolute_uri('/')}?ref={user.referral_code}",
        "referral_count": referral_count,
        "registered_referral_count": registered_referral_count,
        "referral_level": referral_count + 1,
        "referral_rate": str(REFERRAL_RATE),
        "referral_commission_total": str(referral_commission_total or Decimal("0.00")),
        "commission_paid_today": str(today_fees or Decimal("0.00")),
        "commission_paid_total": str(total_fees or Decimal("0.00")),
        "approved_income_total": str(total_income or Decimal("0.00")),
        "earnings_balance": None,
        "benefits_today": None,
        "offer_credits_posted": settlement_summary["credits"],
        "offers_completed": settlement_summary["completed"],
        "withdrawals_open": withdrawals_open(),
    }


def parse_amount(raw, label="monto"):
    try:
        value = Decimal(str(raw).replace(",", "."))
    except (InvalidOperation, TypeError):
        raise ValueError(f"El {label} no es válido")
    if value <= 0:
        raise ValueError(f"El {label} debe ser mayor a cero")
    if value.as_tuple().exponent < -2:
        raise ValueError(f"El {label} admite hasta 2 decimales")
    return value


@ensure_csrf_cookie
def index(request):
    return render(request, "wallet/app.html", {
        "deposit_bank_cbu": settings.DEPOSIT_BANK_CBU,
        "deposit_bank_alias": settings.DEPOSIT_BANK_ALIAS,
        "deposit_account_name": settings.DEPOSIT_ACCOUNT_NAME,
    })


@require_POST
def register(request):
    d = payload(request)
    first_name = (d.get("first_name") or "").strip()
    last_name = (d.get("last_name") or "").strip()
    username = (d.get("username") or "").strip()
    phone = (d.get("phone") or "").strip()
    name = f"{first_name} {last_name}".strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""

    if not first_name or len(first_name) > 80:
        return jerr("Ingresá un nombre válido")
    if not last_name or len(last_name) > 80:
        return jerr("Ingresá un apellido válido")
    if len(name) > 120:
        return jerr("El nombre y apellido son demasiado largos")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
        return jerr("El nombre de usuario debe tener entre 3 y 30 caracteres (letras, números, punto, guion o guion bajo)")
    if User.objects.filter(username__iexact=username).exists():
        return jerr("Ese nombre de usuario ya está en uso")
    if len(phone) > 24 or len(re.sub(r"\D", "", phone)) < 8:
        return jerr("Ingresá un teléfono celular válido")
    if not re.fullmatch(r"\S+@\S+\.\S+", email):
        return jerr("Email inválido")
    if User.objects.filter(email=email).exists():
        return jerr("Ese email ya está registrado")
    try:
        validate_password(password)
    except ValidationError as e:
        return jerr(" ".join(e.messages))

    referral_code = (d.get("referral_code") or "").strip()
    referrer = None
    if referral_code:
        referrer = User.objects.filter(referral_code__iexact=referral_code).first()
        if not referrer:
            return jerr("El enlace de invitación no es válido")

    user = User.objects.create_user(
        email=email, password=password, username=username, first_name=first_name,
        last_name=last_name, phone=phone, full_name=name, referred_by=referrer, rvpoints=1000,
    )
    login(request, user)
    return JsonResponse(me_json(user, request), status=201)


@require_POST
def login_view(request):
    d = payload(request)
    user = authenticate(
        request,
        email=(d.get("email") or "").strip().lower(),
        password=d.get("password") or "",
    )
    if not user:
        return jerr("Email o contraseña incorrectos", 401)
    login(request, user)
    return JsonResponse(me_json(user, request))


@require_POST
def logout_view(request):
    logout(request)
    return JsonResponse({"ok": True})


@require_GET
@api_login_required
def me(request):
    return JsonResponse(me_json(request.user, request))


@require_POST
@api_login_required
def update_avatar(request):
    upload = request.FILES.get("avatar")
    if not upload:
        return jerr("Elegí una imagen para tu perfil")
    if upload.size > settings.MAX_UPLOAD_SIZE:
        return jerr("La foto supera el límite de 6 MB")
    if upload.content_type not in settings.ALLOWED_IMAGE_TYPES:
        return jerr("Formato no válido. Usá JPG, PNG o WebP")
    try:
        dimensions = get_image_dimensions(upload)
    except Exception:
        dimensions = None
    if not dimensions:
        return jerr("El archivo no es una imagen válida")
    upload.seek(0)
    old_avatar = request.user.avatar
    request.user.avatar = upload
    request.user.save(update_fields=["avatar"])
    if old_avatar and old_avatar.name != request.user.avatar.name:
        old_avatar.delete(save=False)
    return JsonResponse(me_json(request.user, request))


@require_POST
@api_login_required
def change_password(request):
    data = payload(request)
    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""
    if not authenticate(request, email=request.user.email, password=current_password):
        return jerr("La contraseña actual no es correcta", 403)
    try:
        validate_password(new_password, user=request.user)
    except ValidationError as e:
        return jerr(" ".join(e.messages))
    request.user.set_password(new_password)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)
    return JsonResponse({"ok": True})


@require_GET
@api_login_required
def referrals(request):
    rows = list(
        User.objects.filter(referred_by=request.user)
        .annotate(qualified_count=Count("referral_point_credits", distinct=True))
        .order_by("-created_at")[:100]
    )
    credits = {
        credit.referred_user_id: credit
        for credit in ReferralPointCredit.objects.filter(
            referrer=request.user, referred_user_id__in=[row.pk for row in rows]
        )
    }
    commission_totals = dict(
        ReferralCommission.objects.filter(referrer=request.user)
        .values_list("referred_user_id")
        .annotate(total=Sum("amount"))
    )
    items = []
    for user in rows:
        local, sep, domain = user.email.partition("@")
        masked_email = (local[:1] + "•••@" + domain) if sep else ""
        items.append({
            "full_name": user.full_name,
            "email": masked_email,
            "created_at": user.created_at.isoformat(),
            "qualified": user.pk in credits,
            "points_awarded": credits[user.pk].points if user.pk in credits else 0,
            "qualified_at": credits[user.pk].created_at.isoformat() if user.pk in credits else None,
            "commission_generated": str(commission_totals.get(user.pk, Decimal("0.00"))),
            "referral_count": user.qualified_count,
            "referral_level": user.qualified_count + 1,
        })
    total = ReferralPointCredit.objects.filter(referrer=request.user).count()
    registered = User.objects.filter(referred_by=request.user).count()
    commission_total = ReferralCommission.objects.filter(referrer=request.user).aggregate(total=Sum("amount"))["total"]
    return JsonResponse({
        "count": total,
        "registered_count": registered,
        "level": total + 1,
        "referral_rate": str(REFERRAL_RATE),
        "commission_total": str(commission_total or Decimal("0.00")),
        "items": items,
    })


def award_referral_points(user, purchase):
    if not user.referred_by_id:
        return False
    _, created = ReferralPointCredit.objects.get_or_create(
        referred_user_id=user.pk,
        defaults={
            "referrer_id": user.referred_by_id,
            "qualifying_purchase": purchase,
            "points": RVPOINTS_PER_QUALIFIED_REFERRAL,
        },
    )
    if created:
        User.objects.filter(pk=user.referred_by_id).update(rvpoints=F("rvpoints") + RVPOINTS_PER_QUALIFIED_REFERRAL)
    return created


def award_referral_commission(user, purchase):
    """Acredita el 10% de la inversión al referente. Una sola vez por compra."""
    if not user.referred_by_id:
        return None
    amount = referral_commission(purchase.investment)
    if amount <= 0:
        return None
    record, created = ReferralCommission.objects.get_or_create(
        purchase=purchase,
        defaults={
            "referrer_id": user.referred_by_id,
            "referred_user_id": user.pk,
            "amount": amount,
            "rate": REFERRAL_RATE,
        },
    )
    if created:
        User.objects.filter(pk=user.referred_by_id).update(balance=F("balance") + amount)
    return record


@require_GET
@api_login_required
def point_redemptions(request):
    request.user.refresh_from_db(fields=["rvpoints"])
    rows = PointRedemption.objects.filter(user=request.user)[:50]
    return JsonResponse({
        "rvpoints": request.user.rvpoints,
        "cash_option": {"points": CASH_REDEMPTION_POINTS, "amount": str(CASH_REDEMPTION_AMOUNT)},
        "rewards": REWARDS,
        "items": [
            {
                "id": row.pk,
                "reward_type": row.reward_type,
                "reward_code": row.reward_code,
                "reward_name": row.reward_name or ("Efectivo · $800.000" if row.reward_type == PointRedemption.Reward.CASH else "iPhone 16 Pro (256 GB) - Titanio"),
                "points": row.points,
                "amount": str(row.cash_amount),
                "status": row.status,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    })


@require_POST
@api_login_required
def redeem_points(request):
    data = payload(request)
    reward_code = (data.get("reward_code") or "").strip()
    if reward_code == "efectivo":
        reward_code = "cash-800000"
    elif reward_code == "celular":
        reward_code = "iphone-16-pro-titanio"
    is_cash = reward_code == "cash-800000"
    product = REWARDS_BY_CODE.get(reward_code)
    if not is_cash and not product:
        return jerr("Elegí una recompensa válida")
    reward_points = CASH_REDEMPTION_POINTS if is_cash else product["points"]
    reward_name = "Efectivo · $800.000 al saldo real" if is_cash else product["name"]
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if user.rvpoints < reward_points:
            return jerr(f"Necesitás {reward_points:,} RVPOINTS para solicitar este canje.".replace(",", "."))
        user.rvpoints -= reward_points
        user.save(update_fields=["rvpoints"])
        redemption = PointRedemption.objects.create(
            user=user,
            reward_type=PointRedemption.Reward.CASH if is_cash else (PointRedemption.Reward.SMARTPHONE if reward_code == "iphone-16-pro-titanio" else PointRedemption.Reward.PRODUCT),
            reward_code=reward_code,
            reward_name=reward_name,
            points=reward_points,
            cash_amount=CASH_REDEMPTION_AMOUNT if is_cash else Decimal("0.00"),
        )
    return JsonResponse({
        "id": redemption.pk,
        "reward_type": redemption.reward_type,
        "reward_code": redemption.reward_code,
        "reward_name": redemption.reward_name,
        "rvpoints": user.rvpoints,
        "points": redemption.points,
        "amount": str(redemption.cash_amount),
        "status": redemption.status,
    }, status=201)


@require_GET
@api_login_required
def movements(request):
    settle_matured_purchases(request.user)
    deps = Deposit.objects.filter(user=request.user).values("id", "amount", "status", "created_at")
    wits = Withdrawal.objects.filter(user=request.user).values("id", "amount", "status", "created_at")
    rows = [
        {
            "id": d["id"],
            "kind": "dep",
            "amount": str(d["amount"]),
            "status": d["status"],
            "created_at": d["created_at"].isoformat(),
        }
        for d in deps
    ]
    rows += [
        {
            "id": w["id"],
            "kind": "wit",
            "amount": str(w["amount"]),
            "status": w["status"],
            "created_at": w["created_at"].isoformat(),
        }
        for w in wits
    ]
    purchases = OfferPurchase.objects.filter(user=request.user)
    rows += [
        {
            "id": p.id,
            "kind": "offer_buy",
            "offer_name": p.offer_name,
            "amount": str(p.investment),
            "status": p.state,
            "created_at": p.purchased_at.isoformat(),
        }
        for p in purchases
    ]
    rows += [
        {
            "id": settlement.id,
            "kind": "offer_maturity" if settlement.kind == OfferSettlement.Kind.CYCLE_END else "offer_daily_credit",
            "offer_name": settlement.purchase.offer_name,
            "amount": str(settlement.amount),
            "day_number": settlement.day_number,
            "daily": settlement.purchase.daily_gain is not None,
            "status": settlement.purchase.state,
            "created_at": settlement.created_at.isoformat(),
        }
        for settlement in OfferSettlement.objects.filter(purchase__user=request.user).select_related("purchase")
    ]
    rows += [
        {
            "id": commission_row.id,
            "kind": "referral_commission",
            "offer_name": commission_row.purchase.offer_name,
            "referred_name": commission_row.referred_user.full_name,
            "amount": str(commission_row.amount),
            "status": "aprobado",
            "created_at": commission_row.created_at.isoformat(),
        }
        for commission_row in ReferralCommission.objects.filter(referrer=request.user).select_related("purchase", "referred_user")
    ]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    return JsonResponse({"items": rows})


@require_GET
@api_login_required
def offers(request):
    settle_matured_purchases(request.user)
    request.user.refresh_from_db(fields=["balance"])
    items = [
        {
            "code": offer["code"],
            "category": offer["category"],
            "name": offer["name"],
            "image": f"/static/wallet/{offer['image']}",
            "investment": str(offer["investment"]),
            "gain": str(offer["gain"]),
            "daily_gain": str(offer["daily_gain"]) if offer["daily_gain"] is not None else None,
            "cycle_days": offer["cycle_days"],
        }
        for offer in OFFERS
    ]
    purchases = [
        {
            "id": purchase.id,
            "name": purchase.offer_name,
            "investment": str(purchase.investment),
            "gain": str(purchase.gain),
            "daily_gain": str(purchase.daily_gain) if purchase.daily_gain is not None else None,
            "daily_credits_count": purchase.daily_credits_count,
            "amount_at_maturity": str(purchase.amount_at_maturity),
            "cycle_days": purchase.cycle_days,
            "state": purchase.state,
            "purchased_at": purchase.purchased_at.isoformat(),
            "matures_at": purchase.matures_at.isoformat(),
        }
        for purchase in OfferPurchase.objects.filter(user=request.user)[:50]
    ]
    return JsonResponse({"items": items, "purchases": purchases, "balance": str(request.user.balance)})


@require_POST
@api_login_required
def buy_offer(request, offer_code):
    offer = OFFERS_BY_CODE.get(offer_code)
    if not offer:
        return jerr("La oferta no existe", 404)
    settle_matured_purchases(request.user)
    now = timezone.now()
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if user.balance < offer["investment"]:
            return jerr(f"Saldo insuficiente. Necesitás {offer['investment']} y tenés {user.balance}.", 400)
        user.balance -= offer["investment"]
        user.save(update_fields=["balance"])
        purchase = OfferPurchase.objects.create(
            user=user,
            offer_code=offer["code"],
            offer_name=offer["name"],
            investment=offer["investment"],
            gain=offer["gain"],
            daily_gain=offer["daily_gain"],
            cycle_days=offer["cycle_days"],
            purchased_at=now,
            matures_at=now + timedelta(days=offer["cycle_days"]),
        )
        referral_points_awarded = award_referral_points(user, purchase)
        referral_commission_record = award_referral_commission(user, purchase)
    return JsonResponse(
        {
            "id": purchase.id,
            "balance": str(user.balance),
            "matures_at": purchase.matures_at.isoformat(),
            "amount_at_maturity": str(purchase.amount_at_maturity),
            "referral_points_awarded": referral_points_awarded,
            "referral_commission_awarded": str(referral_commission_record.amount) if referral_commission_record else None,
        },
        status=201,
    )


@require_GET
@api_login_required
def deposits(request):
    rows = [
        {
            "id": d.id,
            "reference": d.reference,
            "amount": str(d.amount),
            "status": d.status,
            "receipt": d.receipt.url if d.receipt else "",
            "rejection_reason": d.rejection_reason,
            "created_at": d.created_at.isoformat(),
        }
        for d in Deposit.objects.filter(user=request.user)[:50]
    ]
    return JsonResponse({"items": rows})


@require_POST
@api_login_required
def create_deposit(request):
    try:
        amount = parse_amount(request.POST.get("amount"))
    except ValueError as e:
        return jerr(str(e))

    dep = Deposit.objects.create(user=request.user, amount=amount)
    return JsonResponse({"id": dep.id, "reference": dep.reference, "amount": str(dep.amount), "status": dep.status}, status=201)


@require_POST
@api_login_required
def inform_deposit_payment(request, deposit_id):
    try:
        dep = Deposit.objects.get(pk=deposit_id, user=request.user)
    except Deposit.DoesNotExist:
        return jerr("No encontramos esa solicitud", 404)
    if dep.status == DepositStatus.PROCESSING:
        return jerr("Ya recibimos tu aviso y estamos revisando el pago")
    if dep.status != DepositStatus.PENDING:
        return jerr("Esta solicitud ya fue resuelta")
    dep.status = DepositStatus.PROCESSING
    dep.save(update_fields=["status"])
    return JsonResponse({"id": dep.id, "reference": dep.reference, "status": dep.status})


@require_GET
@api_login_required
def withdrawals(request):
    rows = [
        {
            "id": w.id,
            "amount": str(w.amount),
            "fee": str(w.fee),
            "net": str(w.net),
            "dest_type": w.dest_type,
            "holder": w.holder,
            "status": w.status,
            "created_at": w.created_at.isoformat(),
        }
        for w in Withdrawal.objects.filter(user=request.user)[:50]
    ]
    return JsonResponse({"items": rows})


@require_POST
@api_login_required
def create_withdrawal(request):
    settle_matured_purchases(request.user)
    d = payload(request)
    dest_type = d.get("dest_type") or ""
    destination = (d.get("destination") or "").strip()
    holder = (d.get("holder") or "").strip()
    contact_email = (d.get("contact_email") or "").strip().lower()
    contact_phone = (d.get("contact_phone") or "").strip()
    phone_digits = re.sub(r"\D", "", contact_phone)
    dni = re.sub(r"\D", "", str(d.get("dni") or ""))

    if dest_type not in dict(Withdrawal.Dest.choices):
        return jerr("Tipo de destino inválido")
    if dest_type == Withdrawal.Dest.ALIAS:
        if not ALIAS_RE.fullmatch(destination):
            return jerr("Alias inválido")
    elif not CBU_RE.fullmatch(destination):
        return jerr(f"El {dest_type} debe tener 22 dígitos")
    if len(holder) < 3:
        return jerr("Ingresá el nombre completo")
    if not re.fullmatch(r"\S+@\S+\.\S+", contact_email):
        return jerr("Ingresá un correo electrónico válido")
    if not 8 <= len(phone_digits) <= 15 or not re.fullmatch(r"\+?[\d\s().-]{8,24}", contact_phone):
        return jerr("Ingresá un teléfono válido con código de área")
    if not re.fullmatch(r"\d{7,8}", dni):
        return jerr("Ingresá un DNI válido de 7 u 8 dígitos")

    try:
        amount = parse_amount(d.get("amount"))
    except ValueError as e:
        return jerr(str(e))

    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if amount > user.balance:
            return jerr(f"Saldo insuficiente. Disponible: ${user.balance}")
        fee = commission(amount)
        user.balance = user.balance - amount
        user.save(update_fields=["balance"])
        w = Withdrawal.objects.create(
            user=user,
            dest_type=dest_type,
            destination=destination,
            holder=holder,
            contact_email=contact_email,
            contact_phone=contact_phone,
            dni=dni,
            amount=amount,
            fee=fee,
            net=amount - fee,
            in_window=withdrawals_open(),
        )
    return JsonResponse({"id": w.id, "balance": str(user.balance), "in_window": w.in_window}, status=201)
'''

FILES["wallet/admin.py"] = r'''from django.contrib import admin, messages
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
'''

FILES["wallet/static/wallet/app.js"] = r'''let state = { user: null, hide: false, offers: [], rewards: [], selectedOffer: null, referralCode: new URLSearchParams(window.location.search).get('ref') || '', deposit: null, depositPollTimer: null };

const money = n => '$ ' + Number(n || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const $ = id => document.getElementById(id);
const csrf = () => document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';

function toast(msg, kind) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'on ' + (kind || '');
  clearTimeout(t._t);
  t._t = setTimeout(() => (t.className = ''), 2800);
}

async function api(path, { method = 'GET', json = null, form = null } = {}) {
  const opts = { method, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() } };
  if (json) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(json);
  }
  if (form) opts.body = form;
  const r = await fetch('/api/' + path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Ocurrió un error');
  return data;
}

function go(id) {
  clearTimeout(state.depositPollTimer);
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('on'));
  $(id).classList.add('on');
  const tabScreen = ['s-team', 's-security', 's-missions'].includes(id) ? 's-profile' : ['s-offer-detail', 's-redemptions'].includes(id) ? 's-home' : id === 's-deposit-status' ? 's-deposit' : id;
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.dataset.s === tabScreen));
  window.scrollTo(0, 0);
  if (id === 's-home') renderHome();
  if (id === 's-deposit') renderDeposits();
  if (id === 's-deposit-status') renderDepositStatus();
  if (id === 's-withdraw') renderWithdraws();
  if (id === 's-activity') renderActivity();
  if (id === 's-profile') renderProfile();
  if (id === 's-team') renderTeam();
  if (id === 's-redemptions') renderRedemptions();
  if (id === 's-offer-detail') renderOfferDetail();
}

function authSwitch(v) {
  $('auth-login').style.display = v === 'login' ? 'block' : 'none';
  $('auth-reg').style.display = v === 'reg' ? 'block' : 'none';
  $('auth-brand').style.display = v === 'reg' ? 'none' : 'block';
  $('register-title').style.display = v === 'reg' ? 'block' : 'none';
  if (v === 'reg' && !$('r-referral').value) $('r-referral').value = state.referralCode;
}

async function doLogin() {
  try {
    state.user = await api('login', { method: 'POST', json: { email: $('l-email').value, password: $('l-pass').value } });
    enter();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

async function doRegister() {
  try {
    state.user = await api('register', { method: 'POST', json: {
      first_name: $('r-first-name').value,
      last_name: $('r-last-name').value,
      username: $('r-username').value,
      email: $('r-email').value,
      phone: $('r-phone').value,
      password: $('r-pass').value,
      referral_code: $('r-referral').value
    } });
    enter();
    toast('¡Bienvenido! Recibiste 1.000 RVPOINTS.', 'ok');
  } catch (e) {
    toast(e.message, 'bad');
  }
}

async function doLogout() {
  try { await api('logout', { method: 'POST' }); } catch (e) {}
  state.user = null;
  $('tabbar').style.display = 'none';
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('on'));
  $('s-auth').classList.add('on');
  authSwitch('login');
}

function enter() {
  $('tabbar').style.display = 'flex';
  $('hello-name').textContent = state.user.full_name.split(' ')[0];
  go('s-home');
  if (!showReferralPromo()) showDailyNews();
}

/* ---------- Cartel del 10% por referidos ---------- */

let referralPromoKey = '';

function referralDayKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function showReferralPromo() {
  if (!state.user) return false;
  referralPromoKey = `revelt-refpromo-${state.user.id}-${referralDayKey()}`;
  try { if (localStorage.getItem(referralPromoKey) === '1') return false; } catch (e) {}
  const earned = Number(state.user.referral_commission_total || 0);
  const box = $('referral-earned');
  if (box) {
    box.hidden = !(earned > 0);
    if (earned > 0) box.textContent = `Ya cobraste ${money(earned)} por tus referidos.`;
  }
  $('referral-promo').hidden = false;
  return true;
}

function dismissReferralPromo() {
  $('referral-promo').hidden = true;
  try { localStorage.setItem(referralPromoKey, '1'); } catch (e) {}
  showDailyNews();
}

function openReferralPromo() {
  if (!state.user) return;
  referralPromoKey = `revelt-refpromo-${state.user.id}-${referralDayKey()}`;
  try { localStorage.removeItem(referralPromoKey); } catch (e) {}
  showReferralPromo();
}

async function shareReferralPromo() {
  await shareReferral();
  dismissReferralPromo();
}

/* ---------- Novedades diarias ---------- */

const dailyNews = [
  {kind:'hot', kicker:'NOVEDADES · LÍNEA HOT', title:'Descubrí la Línea Hot', copy:'Conocé los comercios de esta sección y revisá sus condiciones antes de elegir.', image:'/static/wallet/comercio-hot-01.jpg', cta:'Ver Línea Hot', destination:'hot'},
  {kind:'points', kicker:'RECOMPENSAS · RVPOINTS', title:'Invitá amigos y canjeá premios', copy:'Al registrarse y realizar su primera compra, cada amigo te suma 3.000 RVPOINTS. Canjeá 500.000 por $800.000 o llegá a 950.000 para solicitar el iPhone 17 Pro Max.', image:'/static/wallet/rewards/iphone-17-pro-max.webp', cta:'Ver premios RVPOINTS', destination:'points'},
];
let dailyNewsIndex = 0;
let dailyNewsStorageKey = '';

function showDailyNews() {
  if (!state.user) return;
  const date = new Date();
  const dayKey = `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
  dailyNewsStorageKey = `revelt-news-${state.user.id}-${dayKey}`;
  try { dailyNewsIndex = Math.min(2, Math.max(0, Number(localStorage.getItem(dailyNewsStorageKey) || 0))); }
  catch (e) { dailyNewsIndex = 0; }
  if (dailyNewsIndex >= dailyNews.length) return;
  paintDailyNews();
  $('daily-news').hidden = false;
}

function paintDailyNews() {
  const item = dailyNews[dailyNewsIndex];
  if (!item) return;
  const art = $('daily-news-art');
  art.className = `news-art news-art-${item.kind}`;
  art.innerHTML = `<img src="${item.image}" alt="" loading="eager">${item.kind === 'points' ? '<div class="news-reward-stamp"><b>950.000</b><span>RVPOINTS</span><small>iPhone 17 Pro Max<br>$800.000 desde 500.000</small></div>' : '<span class="news-hot-tag">🔥 LÍNEA HOT</span>'}`;
  $('daily-news-kicker').textContent = item.kicker;
  $('daily-news-title').textContent = item.title;
  $('daily-news-copy').textContent = item.copy;
  $('daily-news-cta').textContent = item.cta;
  $('daily-news-cta').onclick = () => openNewsDestination(item.destination);
  $('daily-news-dots').innerHTML = dailyNews.map((_, i) => `<i class="${i === dailyNewsIndex ? 'on' : ''}"></i>`).join('');
  $('daily-news-dots').setAttribute('aria-label', `Novedad ${dailyNewsIndex + 1} de ${dailyNews.length}`);
}

function dismissDailyNews() {
  dailyNewsIndex += 1;
  try { localStorage.setItem(dailyNewsStorageKey, String(dailyNewsIndex)); } catch (e) {}
  if (dailyNewsIndex < dailyNews.length) paintDailyNews();
  else $('daily-news').hidden = true;
}

function openNewsDestination(destination) {
  try { localStorage.setItem(dailyNewsStorageKey, String(dailyNews.length)); } catch (e) {}
  $('daily-news').hidden = true;
  if (destination === 'points') return go('s-redemptions');
  go('s-home');
  let attempts = 0;
  const revealHot = () => {
    const section = document.querySelector('.offer-group-hot');
    if (section) section.scrollIntoView({behavior:'smooth', block:'start'});
    else if (attempts++ < 12) setTimeout(revealHot, 250);
  };
  setTimeout(revealHot, 150);
}

document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (!$('referral-promo').hidden) return dismissReferralPromo();
  if (!$('daily-news').hidden) dismissDailyNews();
});

function toggleBal() {
  state.hide = !state.hide;
  $('eye').textContent = state.hide ? '🙈' : '👁';
  renderHome();
}

const LABEL = { pendiente: 'Pendiente de pago', procesando: 'Pago informado', aprobado: 'Aprobado', rechazado: 'Rechazado' };
const CLS = { pendiente: 'p', aprobado: 'a', rechazado: 'r' };

function row(m) {
  if (m.kind === 'referral_commission') {
    return `<div class="item"><div class="between"><div><div class="t">Comisión por referido · 10%</div><div class="s">${escapeHtml(m.offer_name)} · ${new Date(m.created_at).toLocaleString('es-AR')}</div></div><div class="m" style="color:var(--acc)">+ ${money(m.amount)}</div></div></div>`;
  }
  if (['offer_buy', 'offer_maturity', 'offer_daily_credit'].includes(m.kind)) {
    const maturity = m.kind === 'offer_maturity';
    const dailyCredit = m.kind === 'offer_daily_credit';
    const title = dailyCredit ? 'Ganancia diaria' : maturity ? 'Cierre de ciclo' : 'Compra';
    const subtitle = dailyCredit ? `Día ${m.day_number} del ciclo` : maturity ? (m.daily ? 'Ingreso + ganancia del último día' : 'Ingreso + ganancia acreditados') : `Ingreso invertido · ${m.status === 'activa' ? 'ciclo en curso' : 'ciclo finalizado'}`;
    const positive = dailyCredit || maturity;
    return `<div class="item"><div class="between"><div><div class="t">${title} · ${escapeHtml(m.offer_name)}</div><div class="s">${subtitle} · ${new Date(m.created_at).toLocaleString('es-AR')}</div></div><div class="m">${positive ? '+' : '−'} ${money(m.amount)}</div></div></div>`;
  }
  const dep = m.kind === 'dep';
  return `<div class="item"><div class="between">
    <div><div class="t">${dep ? 'Ingreso' : 'Retiro de dinero'}</div><div class="s">${new Date(m.created_at).toLocaleString('es-AR')}</div></div>
    <div class="m">${dep ? '+' : '−'} ${money(m.amount)}</div></div>
    <div style="margin-top:8px"><span class="badge ${CLS[m.status]}">${LABEL[m.status]}</span></div></div>`;
}

function renderHome() {
  if (!state.user) return;
  $('balance').textContent = state.hide ? '••••••' : money(state.user.balance);
  $('rvpoints-home-balance').textContent = `${rvpointNum(state.user.rvpoints)} RVPOINTS`;
  renderOffers();
  api('movements').then(d => {
    const rows = d.items.slice(0, 3);
    $('home-moves').innerHTML = rows.length ? rows.map(row).join('') : '<div class="empty">Sin movimientos</div>';
  });
}

function renderOffers() {
  api('offers').then(data => {
    state.offers = data.items;
    state.user.balance = data.balance;
    $('balance').textContent = state.hide ? '••••••' : money(data.balance);
    renderOfferSections(data.items);
    $('my-offers-list').innerHTML = data.purchases.length ? data.purchases.map(p => {
      const active = p.state === 'activa';
      const due = new Date(p.matures_at).toLocaleString('es-AR');
      const isDaily = p.daily_gain != null;
      const paidGain = isDaily ? Number(p.daily_gain) * Number(p.daily_credits_count) : 0;
      const detail = isDaily
        ? `Acreditado ${money(paidGain)} de ${money(p.gain)} · ${p.daily_credits_count}/${p.cycle_days} días`
        : `Ingreso ${money(p.investment)} · Ganancia ${money(p.gain)} · Al cierre ${money(p.amount_at_maturity)}`;
      return `<div class="item"><div class="between"><div><div class="t">${escapeHtml(p.name)}</div><div class="s">${detail}${active ? `<br>Finaliza: ${due}` : ''}</div></div><span class="badge ${active ? 'p' : 'a'}">${active ? 'En ciclo' : 'Completada'}</span></div></div>`;
    }).join('') : '<div class="empty">Todavía no compraste ofertas.</div>';
  }).catch(e => toast(e.message, 'bad'));
}

function renderOfferSections(offers) {
  const groups = [
    { key: 'proyecto', title: 'Proyectos aeronáuticos', intro: 'Revelt describe su actividad como tradeo de boletos de avión y participación en el sector aeronáutico.', disclaimer: 'Aportes y ciclos de referencia. Los resultados dependen de operaciones reales, pueden variar y no están garantizados.' },
    { key: 'basic', title: 'Básicos', intro: 'Cada comercio indica el plazo y cuándo se acreditan sus ganancias.' },
    { key: 'daily', title: 'Ganancias por ciclo diario', intro: 'La ganancia se acredita cada día. El último día también se devuelve el ingreso inicial.' },
    { key: 'hot', title: '🔥 Línea Hot', intro: 'Ganancia diaria durante el ciclo y devolución del ingreso al cierre.', badge: 'badge-hot.jpg', badgeAlt: 'Línea Hot' },
    { key: 'superhot', title: '🔥 Línea Súper Hot', intro: 'Ganancia diaria durante el ciclo y devolución del ingreso al cierre.', badge: 'badge-superhot.jpg', badgeAlt: 'Línea Súper Hot' },
  ];
  $('offers-count').textContent = `${offers.length} ofertas`;
  $('offers-list').innerHTML = groups.map(group => {
    const items = offers.filter(offer => offer.category === group.key);
    const cardTheme = { daily: 'offer-card-daily', hot: 'offer-card-hot', superhot: 'offer-card-superhot' }[group.key] || '';
    const cards = items.map((offer, index) => {
      const amountAtMaturity = Number(offer.investment) + Number(offer.gain);
      const daily = offer.daily_gain != null;
      const art = `<div class="commerce-art"><img src="${offer.image}" alt="${escapeHtml(offer.name)}" loading="lazy"><span class="commerce-index">${String(index + 1).padStart(2, '0')}</span></div>`;
      if (group.key === 'proyecto') {
        return `<article class="commerce-card offer-card offer-preview-card">
        ${art}
        <div class="commerce-caption"><i class="commerce-accent" aria-hidden="true"></i><span>${escapeHtml(offer.name)}</span></div>
        <div class="offer-metrics"><div><small>Aporte de referencia</small><b>${money(offer.investment)}</b></div><div><small>Ciclo de referencia</small><b>${offer.cycle_days} días</b></div></div>
        <p class="offer-preview-disclaimer">Proyecto relacionado con operaciones de compraventa de boletos aéreos.</p>
        <div class="offer-preview-estimate"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div>
        <div class="offer-preview-estimate"><span>Total al cierre</span><b>${money(amountAtMaturity)}</b></div>
        <button class="btn btn-sm offer-open" type="button" onclick="openOffer('${offer.code}')">Ver proyecto</button>
      </article>`;
      }
      return `<article class="commerce-card offer-card${cardTheme ? ` ${cardTheme}` : ''}">
        ${art}
        <div class="commerce-caption"><i class="commerce-accent" aria-hidden="true"></i><span>${escapeHtml(offer.name)}</span></div>
        <div class="offer-metrics"><div><small>Ingreso</small><b>${money(offer.investment)}</b></div><div><small>Ciclo</small><b>${offer.cycle_days} días</b></div></div>
        ${daily ? `<div class="offer-daily-rate"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div><div class="offer-gain"><span>Ganancia total · ${offer.cycle_days} días</span><b>+ ${money(offer.gain)}</b></div>` : `<div class="offer-gain"><span>Ganancia fija</span><b>+ ${money(offer.gain)}</b></div>`}
        <div class="offer-total-glow${daily ? ' daily-glow' : ''}"><small>${daily ? 'Total de créditos del ciclo' : 'Total al vencimiento'}</small><b>${money(amountAtMaturity)}</b><span>${daily ? 'Ganancias diarias + ingreso al cierre' : 'Ingreso + ganancia'}</span></div>
        <button class="btn btn-sm offer-open" onclick="openOffer('${offer.code}')">Comprar oferta</button>
      </article>`;
    }).join('');
    return `<section class="offer-group offer-group-${group.key}" aria-labelledby="offers-${group.key}-title">
      <div class="offer-group-heading"><h4 id="offers-${group.key}-title">${group.title}</h4><span>${items.length} ${group.key === 'proyecto' ? 'proyectos' : 'comercios'}</span></div>
      <p class="offer-group-intro">${group.intro}</p>
      ${group.disclaimer ? `<p class="offer-group-disclaimer">${group.disclaimer}</p>` : ''}
      ${group.badge ? `<div class="category-promo"><img src="/static/wallet/${group.badge}" alt="${group.badgeAlt}" loading="lazy"></div>` : ''}
      <div class="commerce-grid">${cards || '<div class="empty offers-empty">No hay ofertas en esta sección.</div>'}</div>
    </section>`;
  }).join('');
}

function openOffer(code) {
  state.selectedOffer = state.offers.find(offer => offer.code === code) || null;
  if (!state.selectedOffer) return toast('No se pudo cargar la oferta', 'bad');
  go('s-offer-detail');
}

function renderOfferDetail() {
  const offer = state.selectedOffer;
  if (!offer) return go('s-home');
  const maturityAmount = Number(offer.investment) + Number(offer.gain);
  const daily = offer.daily_gain != null;
  const cardTheme = { proyecto: 'offer-detail-proyecto', daily: 'offer-detail-daily', hot: 'offer-detail-hot', superhot: 'offer-detail-superhot' }[offer.category] || '';
  $('offer-detail').innerHTML = `<article class="offer-detail-card">
    <img class="offer-detail-image" src="${offer.image}" alt="${escapeHtml(offer.name)}">
    <div class="offer-detail-body ${cardTheme}">
      <span class="team-kicker">OFERTA DE COMERCIO</span>
      <h1>${escapeHtml(offer.name)}</h1>
      <p class="mut">${daily ? `La ganancia fija de ${money(offer.daily_gain)} se acredita cada día durante ${offer.cycle_days} días. El último día se acredita también el ingreso inicial.` : `Invertí en esta oferta durante ${offer.cycle_days} días. Al finalizar, se acreditan juntos el ingreso inicial y la ganancia fija.`}</p>
      <div class="offer-detail-line"><span>Ingreso de la oferta</span><b>${money(offer.investment)}</b></div>
      <div class="offer-detail-line"><span>Duración del ciclo</span><b>${offer.cycle_days} días</b></div>
      ${daily ? `<div class="offer-detail-line gain"><span>Ganancia diaria</span><b>+ ${money(offer.daily_gain)}</b></div><div class="offer-detail-line gain"><span>Ganancia total del ciclo</span><b>+ ${money(offer.gain)}</b></div>` : `<div class="offer-detail-line gain"><span>Ganancia fija al cierre</span><b>+ ${money(offer.gain)}</b></div>`}
      <div class="offer-maturity-total${daily ? ' daily-glow' : ''}"><span>${daily ? 'Total acreditado durante el ciclo' : 'Se acreditará al finalizar'}</span><b>${money(maturityAmount)}</b><small>${daily ? 'Ganancias diarias + ingreso inicial' : 'Ingreso invertido + ganancia'}</small></div>
      <div class="note" style="margin:14px 0">Saldo disponible: <b>${money(state.user.balance)}</b>. La compra descuenta ${money(offer.investment)} ahora.</div>
      <button class="btn" onclick="buyOffer()">Comprar oferta</button>
    </div>
  </article>`;
}

async function buyOffer() {
  const offer = state.selectedOffer;
  if (!offer) return;
  try {
    const result = await api(`offers/${encodeURIComponent(offer.code)}/buy`, { method: 'POST', json: {} });
    state.user.balance = result.balance;
    let msg = offer.daily_gain != null
      ? `Oferta comprada. Ganancia diaria: ${money(offer.daily_gain)}. Total del ciclo: ${money(result.amount_at_maturity)}.`
      : `Oferta comprada. Al finalizar se acreditará ${money(result.amount_at_maturity)}.`;
    if (result.referral_commission_awarded) msg += ` Tu referente cobró ${money(result.referral_commission_awarded)}.`;
    toast(msg, 'ok');
    go('s-home');
    renderActivity();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

function renderActivity() {
  api('movements').then(d => {
    $('a-list').innerHTML = d.items.length ? d.items.map(row).join('') : '<div class="empty">Sin movimientos</div>';
  });
}

function renderDeposits() {
  api('deposits').then(d => {
    $('d-list').innerHTML = d.items.length
      ? d.items.map(x => `<button class="item deposit-history-item" onclick="viewDeposit(${Number(x.id)})"><span class="between">
          <span><span class="t">${money(x.amount)}</span><span class="s">${escapeHtml(x.reference)} · ${new Date(x.created_at).toLocaleString('es-AR')}</span></span>
          <span class="badge ${CLS[x.status] || 'p'}">${LABEL[x.status] || escapeHtml(x.status)}</span></span>${x.status === 'rechazado' && x.rejection_reason ? `<span class="deposit-rejection-inline">Motivo: ${escapeHtml(x.rejection_reason)}</span>` : ''}</button>`).join('')
      : '<div class="empty">Sin depósitos</div>';
    if (state.deposit) {
      const refreshed = d.items.find(x => x.id === state.deposit.id);
      if (refreshed) {
        state.deposit = refreshed;
        if (refreshed.status !== 'pendiente') {
          $('d-ticket-panel').style.display = 'none';
          $('d-create-panel').style.display = 'block';
        }
      }
    }
  });
}

async function viewDeposit(id) {
  try {
    const data = await api('deposits');
    state.deposit = data.items.find(x => x.id === id);
    if (!state.deposit) return toast('No encontramos esa solicitud', 'bad');
    if (state.deposit.status === 'procesando' || state.deposit.status === 'aprobado' || state.deposit.status === 'rechazado') go('s-deposit-status');
    else { showDepositTicket(state.deposit); window.scrollTo(0, 0); }
  } catch (e) { toast(e.message, 'bad'); }
}

function showDepositTicket(deposit) {
  state.deposit = deposit;
  $('d-create-panel').style.display = 'none';
  $('d-ticket-panel').style.display = 'block';
  $('d-ticket-ref').textContent = `Referencia ${deposit.reference}`;
  $('d-ticket-ref-copy').textContent = deposit.reference;
  $('d-ticket-amount').textContent = money(deposit.amount);
  const issueText = `Hola, quiero informar un problema con mi pago de la recarga ${deposit.reference} por ${money(deposit.amount)}.`;
  $('d-cbu-link').href = `https://wa.me/12722271359?text=${encodeURIComponent(issueText)}`;
}

function resetDepositForm() {
  state.deposit = null;
  $('d-amount').value = '';
  $('d-ticket-panel').style.display = 'none';
  $('d-create-panel').style.display = 'block';
}

async function createDepositTicket() {
  const fd = new FormData();
  fd.append('amount', $('d-amount').value);
  try {
    const data = await api('deposits/create', { method: 'POST', form: fd });
    data.created_at = new Date().toISOString();
    data.receipt = '';
    data.rejection_reason = '';
    showDepositTicket(data);
    $('d-amount').value = '';
    renderDeposits();
    toast('Solicitud creada. Transferí y luego informá el pago.', 'ok');
  } catch (e) { toast(e.message, 'bad'); }
}

async function copyDepositReference() {
  try { await navigator.clipboard.writeText(state.deposit.reference); toast('Referencia copiada', 'ok'); }
  catch (e) { toast('No se pudo copiar la referencia', 'bad'); }
}

async function copyDepositValue(id, label) {
  const value = $(id)?.dataset.copy || '';
  if (!value) return toast(`${label} no configurado`, 'bad');
  try { await navigator.clipboard.writeText(value); toast(`${label} copiado`, 'ok'); }
  catch (e) { toast(`No se pudo copiar el ${label.toLowerCase()}`, 'bad'); }
}

function renderDepositStatus() {
  if (!state.deposit) return go('s-deposit');
  const d = state.deposit;
  const approved = d.status === 'aprobado';
  const rejected = d.status === 'rechazado';
  $('d-status-logos').style.display = approved || rejected ? 'none' : 'flex';
  $('d-spinner').style.display = approved || rejected ? 'none' : 'block';
  $('d-status-title').textContent = approved ? '¡Recarga acreditada!' : rejected ? 'No pudimos aprobar la recarga' : 'Estamos procesando tu pago';
  $('d-status-copy').textContent = approved ? 'El pago fue verificado y el importe ya está acreditado en tu saldo.' : rejected ? 'La solicitud fue rechazada. Revisá el motivo y, si necesitás ayuda, contactanos.' : 'Esto puede demorar algunos minutos. Te avisaremos en esta pantalla cuando termine la verificación.';
  $('d-status-ref').textContent = `Referencia ${d.reference}`;
  $('d-status-amount').textContent = money(d.amount);
  $('d-rejection').style.display = rejected ? 'block' : 'none';
  $('d-rejection').innerHTML = rejected ? `<b>Motivo del rechazo</b><br>${escapeHtml(d.rejection_reason || 'Contactanos para más información.')}` : '';
  const steps = ['Solicitud creada', 'Pago informado', rejected ? 'Solicitud rechazada' : 'Revisión de la cuenta bancaria', 'Saldo acreditado'];
  const doneCount = approved ? 4 : rejected ? 2 : 2;
  $('d-timeline').innerHTML = steps.map((step, i) => `<li class="${i < doneCount ? 'done' : ''} ${rejected && i === 2 ? 'failed' : ''} ${!approved && !rejected && i === 2 ? 'current' : ''}"><span class="timeline-dot">${i < doneCount ? '✓' : i === 2 && rejected ? '!' : i + 1}</span><span>${escapeHtml(step)}${i === 2 && !approved && !rejected ? '<small>Estamos verificando la transferencia</small>' : ''}</span></li>`).join('');
  if (d.status === 'procesando') state.depositPollTimer = setTimeout(pollDepositStatus, 7000);
}

async function pollDepositStatus() {
  if (!$('s-deposit-status').classList.contains('on') || !state.deposit) return;
  try {
    const data = await api('deposits');
    const updated = data.items.find(x => x.id === state.deposit.id);
    if (updated) {
      const changed = state.deposit.status !== updated.status || state.deposit.rejection_reason !== updated.rejection_reason;
      state.deposit = updated;
      if (changed) renderDepositStatus();
      else state.depositPollTimer = setTimeout(pollDepositStatus, 7000);
    }
  } catch (e) { state.depositPollTimer = setTimeout(pollDepositStatus, 10000); }
}

function renderWithdraws() {
  api('withdrawals').then(d => {
    $('w-list').innerHTML = d.items.length
      ? d.items.map(x => `<div class="item"><div class="between">
          <div><div class="t">${money(x.amount)}</div>
          <div class="s">${x.dest_type} · ${x.holder}<br>comisión ${money(x.fee)}</div></div>
          <span class="badge ${CLS[x.status]}">${LABEL[x.status]}</span></div></div>`).join('')
      : '<div class="empty">Sin retiros</div>';
  });
  const open = state.user.withdrawals_open;
  $('w-status').className = open ? 'note' : 'note warn';
  $('w-status').innerHTML = open
    ? '<b>Retiros habilitados</b><br>Estás dentro del horario de lunes a viernes (10:00 a 20:00 hs).'
    : '<b>Fuera de horario</b><br>Los retiros se habilitan de lunes a viernes, de 10:00 a 20:00 hs. El pedido queda registrado para el próximo horario hábil.';
}

function renderProfile() {
  api('me').then(user => {
    state.user = user;
    $('p-name').textContent = user.full_name;
    $('p-email').textContent = user.email;
    $('p-id').textContent = `ID: ${user.id}`;
    $('p-level').textContent = `Nivel VIP ${user.referral_level}`;
    $('p-bal').textContent = money(user.balance);
    $('p-earnings').textContent = user.earnings_balance == null ? 'Sin registros' : money(user.earnings_balance);
    $('p-fee-today').textContent = money(user.commission_paid_today);
    $('p-fee-total').textContent = money(user.commission_paid_total);
    $('p-benefits').textContent = user.benefits_today == null ? '—' : money(user.benefits_today);
    $('p-income-total').textContent = money(user.approved_income_total);
    $('team-count').textContent = user.referral_count;
    $('team-level').textContent = `Nivel VIP ${user.referral_level}`;
    $('team-code').textContent = user.referral_code;
    const image = $('p-avatar');
    image.hidden = !user.avatar_url;
    image.src = user.avatar_url || '';
    $('p-avatar-fallback').hidden = !!user.avatar_url;
    $('p-avatar-fallback').textContent = (user.full_name || 'R').trim().charAt(0).toUpperCase();
    $('home-avatar').hidden = !user.avatar_url;
    $('home-avatar').src = user.avatar_url || '';
    $('home-avatar-fallback').hidden = !!user.avatar_url;
  }).catch(e => toast(e.message, 'bad'));
}

function renderTeam() {
  api('referrals').then(data => {
    $('team-count').textContent = data.count;
    $('team-qualified-caption').textContent = `${data.count} con primera compra · ${data.registered_count} registrados`;
    $('team-level').textContent = `Nivel VIP ${data.level}`;
    $('team-code').textContent = state.user.referral_code;
    $('team-list').innerHTML = data.items.length ? data.items.map(x => {
      const cobrado = Number(x.commission_generated || 0);
      const estado = x.qualified ? 'Calificado · +3.000 RVPOINTS' : 'Pendiente · requiere su primera compra';
      return `<div class="item"><div class="between"><div><div class="t">${escapeHtml(x.full_name)}</div><div class="s">${escapeHtml(x.email)} · ${new Date(x.created_at).toLocaleDateString('es-AR')}<br>${estado}${cobrado > 0 ? `<br>Comisión generada: ${money(cobrado)}` : ''}</div></div><span class="badge ${x.qualified ? 'a' : 'p'}">${x.qualified ? 'Calificado' : 'Pendiente'}</span></div></div>`;
    }).join('') : '<div class="empty">Todavía no hay registros por tu enlace.</div>';
  }).catch(e => toast(e.message, 'bad'));
}

const rvpointNum = n => Number(n || 0).toLocaleString('es-AR');
const redemptionStatus = status => ({pendiente:'En revisión',aprobado:'Aprobado',rechazado:'Rechazado · puntos reintegrados'}[status] || status);

async function renderRedemptions() {
  try {
    const data = await api('point-redemptions');
    state.user.rvpoints = data.rvpoints;
    $('rvpoints-home-balance').textContent = `${rvpointNum(data.rvpoints)} RVPOINTS`;
    $('rvpoints-page-balance').textContent = `${rvpointNum(data.rvpoints)} RVPOINTS`;
    state.rewards = data.rewards;
    const catalog = $('rvpoints-catalog');
    catalog.innerHTML = data.rewards.map(reward => {
      const eligible = Number(data.rvpoints) >= Number(reward.points);
      const featured = reward.featured ? ' rv-product-featured' : '';
      const kind = reward.kind === 'digital' ? 'DIGITAL' : 'FÍSICO';
      return `<article class="rv-product-card${featured}"><div class="rv-product-art"><img src="/static/wallet/rewards/${encodeURIComponent(reward.image)}" alt="${escapeHtml(reward.name)}" loading="lazy"></div><div class="rv-product-copy"><span>${kind}${reward.featured ? ' · PREMIO PRINCIPAL' : ''}</span><b${reward.featured ? ' class="rv-featured-phone-title"' : ''}>${escapeHtml(reward.name)}</b>${reward.description ? `<small>${escapeHtml(reward.description)}</small>` : ''}<strong>${rvpointNum(reward.points)} <small>RVPOINTS</small></strong><button class="btn btn-sm" ${eligible ? '' : 'disabled'} title="${eligible ? 'Solicitar canje' : `Necesitás ${rvpointNum(reward.points)} RVPOINTS`}" onclick="requestPointRedemption('${escapeHtml(reward.code)}')">Canjear</button></div></article>`;
    }).join('');
    document.querySelectorAll('#s-redemptions .rv-reward-cash [data-reward-code]').forEach(button => {
      const eligible = Number(data.rvpoints) >= Number(data.cash_option.points);
      button.disabled = !eligible;
      button.title = eligible ? 'Solicitar canje' : `Necesitás ${rvpointNum(data.cash_option.points)} RVPOINTS`;
    });
    $('rvpoints-redemption-list').innerHTML = data.items.length ? data.items.map(item => `<div class="item"><div class="between"><div><div class="t">${escapeHtml(item.reward_name || item.reward_code || 'Canje de RVPOINTS')}</div><div class="s">${rvpointNum(item.points)} RVPOINTS · ${new Date(item.created_at).toLocaleString('es-AR')}</div></div><span class="badge ${CLS[item.status] || 'p'}">${escapeHtml(redemptionStatus(item.status))}</span></div></div>`).join('') : '<div class="empty">Todavía no tenés solicitudes de canje.</div>';
  } catch (e) { toast(e.message, 'bad'); }
}

async function requestPointRedemption(rewardCode) {
  const reward = rewardCode === 'cash-800000' ? {name:'$800.000 al saldo real', points:500000} : stateRedemptionReward(rewardCode);
  if (!reward) return toast('No se encontró ese premio', 'bad');
  if (!window.confirm(`Vas a solicitar ${reward.name} por ${rvpointNum(reward.points)} RVPOINTS. Si se rechaza, se te reintegran los puntos. ¿Continuar?`)) return;
  const buttons = [...document.querySelectorAll('#s-redemptions .rv-reward-card .btn, #s-redemptions .rv-product-card .btn')];
  buttons.forEach(button => button.disabled = true);
  try {
    const result = await api('point-redemptions/request', {method:'POST', json:{reward_code:rewardCode}});
    state.user.rvpoints = result.rvpoints;
    toast(rewardCode === 'cash-800000' ? 'Solicitud registrada; los $800.000 se acreditan al aprobarla.' : 'Solicitud registrada; se coordinará la entrega o activación al aprobarla.', 'ok');
    await renderRedemptions();
    renderHome();
  } catch (e) {
    toast(e.message, 'bad');
    buttons.forEach(button => button.disabled = false);
  }
}

function stateRedemptionReward(code) {
  return state.rewards.find(reward => reward.code === code) || null;
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}

async function shareReferral() {
  if (!state.user?.referral_link) return toast('No se pudo cargar tu enlace', 'bad');
  try {
    if (navigator.share) await navigator.share({ title: 'Revelt Sucursal', text: 'Sumate a Revelt con mi enlace', url: state.user.referral_link });
    else { await navigator.clipboard.writeText(state.user.referral_link); toast('Enlace copiado', 'ok'); }
  } catch (e) {
    if (e.name !== 'AbortError') toast('No se pudo compartir el enlace', 'bad');
  }
}

async function uploadAvatar(input) {
  const file = input.files?.[0];
  if (!file) return;
  const form = new FormData();
  form.append('avatar', file);
  try {
    state.user = await api('profile/avatar', { method: 'POST', form });
    renderProfile();
    toast('Foto de perfil actualizada', 'ok');
  } catch (e) {
    input.value = '';
    toast(e.message, 'bad');
  }
}

async function changePassword() {
  const current = $('pw-current').value;
  const password = $('pw-new').value;
  const confirm = $('pw-confirm').value;
  if (password !== confirm) return toast('Las nuevas contraseñas no coinciden', 'bad');
  try {
    await api('profile/password', { method: 'POST', json: { current_password: current, new_password: password } });
    $('pw-current').value = $('pw-new').value = $('pw-confirm').value = '';
    toast('Contraseña actualizada', 'ok');
    go('s-profile');
  } catch (e) { toast(e.message, 'bad'); }
}

async function sendDeposit() {
  if (!state.deposit?.id) return toast('Primero creá una solicitud de recarga', 'bad');
  try {
    const data = await api(`deposits/${state.deposit.id}/inform`, { method: 'POST' });
    state.deposit.status = data.status;
    toast('Pago informado. Estamos revisando la transferencia.', 'ok');
    renderDeposits();
    go('s-deposit-status');
  } catch (e) {
    toast(e.message, 'bad');
  }
}

function typeChange() {
  const t = $('w-type').value;
  $('w-dest-label').textContent = t;
  $('w-dest').inputMode = t === 'Alias' ? 'text' : 'numeric';
}

function calcFee() {
  const a = Number($('w-amount').value) || 0;
  $('w-fee').textContent = money(a * 0.027);
  $('w-net').textContent = money(Math.max(a - a * 0.027, 0));
}

async function sendWithdraw() {
  try {
    const r = await api('withdrawals/create', {
      method: 'POST',
      json: {
        dest_type: $('w-type').value,
        destination: $('w-dest').value,
        holder: $('w-name').value,
        contact_email: $('w-email').value,
        contact_phone: $('w-phone').value,
        dni: $('w-dni').value,
        amount: $('w-amount').value,
      },
    });
    state.user.balance = r.balance;
    $('w-dest').value = '';
    $('w-name').value = '';
    $('w-email').value = '';
    $('w-phone').value = '';
    $('w-dni').value = '';
    $('w-amount').value = '';
    calcFee();
    toast(r.in_window ? 'Retiro solicitado' : 'Registrado. Se procesa en el próximo horario hábil', 'ok');
    renderWithdraws();
    renderHome();
  } catch (e) {
    toast(e.message, 'bad');
  }
}

(async () => {
  try {
    state.user = await api('me');
    enter();
  } catch (e) {}
})();

setInterval(async () => {
  if (!state.user) return;
  try {
    const previous = state.user;
    const updated = await api('me');
    state.user = updated;
    const credited = Number(updated.offer_credits_posted || 0);
    if (credited) {
      const completed = Number(updated.offers_completed || 0);
      toast(completed ? `${completed} oferta(s) completada(s); se acreditó el cierre de ciclo.` : 'Se acreditó la ganancia diaria de una oferta.', 'ok');
    }
    const walletChanged = Number(previous.balance) !== Number(updated.balance) || Number(previous.rvpoints) !== Number(updated.rvpoints);
    if (!credited && !walletChanged) return;
    if ($('s-home').classList.contains('on')) renderHome();
    if ($('s-profile').classList.contains('on')) renderProfile();
    if ($('s-team').classList.contains('on')) renderTeam();
    if ($('s-redemptions').classList.contains('on')) renderRedemptions();
    if ($('s-activity').classList.contains('on')) renderActivity();
    if ($('s-offer-detail').classList.contains('on')) renderOfferDetail();
  } catch (e) {}
}, 60000);
'''

CSS_APPEND = r'''
/* ===== Referidos: cartel del 10% y barra del inicio ===== */
.referral-overlay[hidden]{display:none!important}
.referral-overlay{position:fixed;inset:0;z-index:1001;display:grid;place-items:center;padding:20px;background:rgba(3,6,20,.78);backdrop-filter:blur(9px);animation:news-overlay-in .25s ease both}
.referral-modal{position:relative;width:min(100%,392px);overflow:hidden;border:1px solid rgba(39,245,181,.5);border-radius:24px;background:linear-gradient(150deg,#0d1a33,#0e2438 55%,#0a2f2b);box-shadow:0 22px 70px rgba(0,0,0,.58),0 0 34px rgba(39,245,181,.18);animation:news-modal-in .42s cubic-bezier(.18,.8,.25,1) both}
.referral-modal::before{content:"";position:absolute;inset:-45% -35%;z-index:0;pointer-events:none;background:linear-gradient(110deg,transparent 38%,rgba(39,245,181,.16) 49%,rgba(61,235,255,.12) 54%,transparent 66%);transform:translateX(-45%);animation:rvpoints-sweep 5.4s ease-in-out infinite}
.referral-modal>*{position:relative;z-index:1}
.referral-close{position:absolute;top:10px;right:10px;z-index:4;width:34px;height:34px;display:grid;place-items:center;border:1px solid rgba(255,255,255,.55);border-radius:50%;background:rgba(5,10,28,.72);color:#fff;font-size:25px;line-height:1;cursor:pointer}
.referral-top{padding:26px 20px 4px;text-align:center}
.referral-pct{display:block;font-size:64px;line-height:1;font-weight:900;letter-spacing:-3px;color:#A9FFE2;text-shadow:0 0 22px rgba(39,245,181,.6),0 0 44px rgba(61,235,255,.32);animation:referral-pct-pulse 2.6s ease-in-out infinite}
.referral-pct small{font-size:26px;letter-spacing:-1px}
.referral-kicker{display:block;margin-top:6px;color:#7FF3D2;font-size:10px;font-weight:850;letter-spacing:1.6px}
.referral-body{padding:14px 20px 20px;text-align:center}
.referral-body h2{margin:0 0 8px;color:#fff;font-size:20px;line-height:1.2}
.referral-body p{margin:0 0 15px;color:#C3CDDF;font-size:12.5px;line-height:1.55}
.referral-body p b{color:#fff}
.referral-steps{display:grid;gap:7px;margin:0 0 16px;padding:12px;border:1px solid rgba(61,235,255,.24);border-radius:14px;background:rgba(6,14,32,.55);text-align:left}
.referral-steps span{display:flex;gap:8px;color:#C7D2E6;font-size:11px;line-height:1.45}
.referral-steps i{flex:none;width:17px;height:17px;display:grid;place-items:center;border-radius:50%;background:rgba(39,245,181,.18);color:#9CFFDF;font-size:9px;font-style:normal;font-weight:900}
.referral-earned{margin:0 0 14px;padding:9px;border:1px dashed rgba(39,245,181,.4);border-radius:12px;color:#9CFFDF;font-size:11px;font-weight:700}
.referral-earned[hidden]{display:none}
.referral-cta{width:100%;padding:14px;border:1px solid rgba(39,245,181,.55);background:linear-gradient(100deg,#27F5B5,#3DEBFF);color:#062018;font-weight:900;font-size:14px;box-shadow:0 12px 26px -14px rgba(39,245,181,.9)}
.referral-later{display:block;width:100%;margin-top:9px;padding:9px;border:0;background:none;color:var(--dim);font:inherit;font-size:11.5px;font-weight:700;cursor:pointer}

.referral-bar{display:flex;align-items:center;gap:10px;width:100%;margin:0 0 14px;padding:12px 13px;border:1px solid rgba(39,245,181,.42);border-radius:16px;background:linear-gradient(115deg,rgba(16,40,44,.94),rgba(14,26,52,.94));color:#D8FFF2;font:inherit;text-align:left;cursor:pointer;box-shadow:0 0 16px rgba(39,245,181,.1);animation:referral-bar-pulse 4s ease-in-out infinite}
.referral-bar-badge{flex:none;display:grid;place-items:center;width:42px;height:42px;border-radius:13px;background:rgba(39,245,181,.16);border:1px solid rgba(39,245,181,.5);color:#A9FFE2;font-size:15px;font-weight:900;text-shadow:0 0 12px rgba(39,245,181,.8)}
.referral-bar-txt{min-width:0;display:flex;flex-direction:column;gap:2px}
.referral-bar-txt b{font-size:12.5px;color:#fff;line-height:1.25}
.referral-bar-txt small{font-size:10px;color:#8FEFD2;line-height:1.3}
.referral-bar-arrow{margin-left:auto;flex:none;color:#8FEFD2;font-size:16px}
@keyframes referral-pct-pulse{0%,100%{filter:brightness(1);transform:scale(1)}50%{filter:brightness(1.35);transform:scale(1.045)}}
@keyframes referral-bar-pulse{0%,100%{box-shadow:0 0 10px rgba(39,245,181,.08)}50%{box-shadow:0 0 20px rgba(39,245,181,.2)}}

/* ===== Sección Proyectos aeronáuticos ===== */
.offer-group-proyecto{border-bottom-color:rgba(61,235,255,.3)}
.offer-group-proyecto::after{background:linear-gradient(90deg,transparent,rgba(61,235,255,.62),rgba(118,87,255,.4),transparent);filter:drop-shadow(0 0 6px rgba(61,235,255,.5))}
.offer-group-proyecto .offer-group-heading h4{color:#D6F6FF;text-shadow:0 0 12px rgba(61,235,255,.3)}
.offer-group-proyecto .offer-group-heading>span{color:#8FE6FF}
.offer-group-disclaimer{margin:0 2px 12px;color:var(--dim);font-size:10px;line-height:1.45}
.offer-preview-card{background:linear-gradient(155deg,rgba(22,32,64,.94),rgba(8,18,36,.96))}
.offer-preview-card .offer-preview-estimate+.offer-preview-estimate{margin-top:7px}
.offer-preview-card .offer-open{margin-top:11px}
.offer-preview-card .offer-preview-estimate b{color:#BEF3FF}
.offer-detail-proyecto .offer-maturity-total{border-color:rgba(61,235,255,.5);background:linear-gradient(135deg,rgba(61,235,255,.14),rgba(118,87,255,.1))}
.offer-detail-proyecto .offer-maturity-total b{color:#BEF3FF}
.offer-detail-proyecto .offer-detail-line.gain b{color:#8FE6FF}

@media(prefers-reduced-motion:reduce){.referral-modal,.referral-modal::before,.referral-pct,.referral-bar{animation:none!important}}
'''

OVERLAY = '''  <div class="referral-overlay" id="referral-promo" hidden role="dialog" aria-modal="true" aria-labelledby="referral-promo-title">
    <article class="referral-modal">
      <button class="referral-close" type="button" onclick="dismissReferralPromo()" aria-label="Cerrar">×</button>
      <div class="referral-top">
        <span class="referral-pct">10<small>%</small></span>
        <span class="referral-kicker">POR CADA PERSONA QUE INVITÁS</span>
      </div>
      <div class="referral-body">
        <h2 id="referral-promo-title">Ganá el 10% de cada inversión de tus referidos</h2>
        <p>Cada vez que alguien que invitaste con tu enlace invierte en un comercio, <b>te acreditamos el 10% de ese monto en tu saldo real</b>, al instante.</p>
        <div class="referral-steps">
          <span><i>1</i>Compartí tu enlace de invitación.</span>
          <span><i>2</i>Tu amigo se registra con ese enlace.</span>
          <span><i>3</i>Cuando invierte, el 10% cae en tu saldo.</span>
        </div>
        <div class="referral-earned" id="referral-earned" hidden></div>
        <button class="btn referral-cta" type="button" onclick="shareReferralPromo()">Compartir mi enlace</button>
        <button class="referral-later" type="button" onclick="dismissReferralPromo()">Después</button>
      </div>
    </article>
  </div>'''

BAR = '''    <button class="referral-bar" type="button" onclick="openReferralPromo()">
      <span class="referral-bar-badge" aria-hidden="true">10%</span>
      <span class="referral-bar-txt"><b>Ganá el 10% de lo que invierten tus referidos</b><small>Compartí tu enlace y cobrá al instante</small></span>
      <span class="referral-bar-arrow" aria-hidden="true">→</span>
    </button>
'''

# ---------------------------------------------------------------------------
# Validación previa: se chequean los anclajes ANTES de escribir ningún archivo,
# así el script nunca deja el árbol a medio aplicar.
# ---------------------------------------------------------------------------
css_path = os.path.join(ROOT, "wallet", "static", "wallet", "app.css")
html_path = os.path.join(ROOT, "wallet", "templates", "wallet", "app.html")

if not os.path.isfile(css_path):
    die("No encontré wallet/static/wallet/app.css. Restaurá el archivo y volvé a intentar.")
if not os.path.isfile(html_path):
    die("No encontré wallet/templates/wallet/app.html. Restaurá el archivo y volvé a intentar.")

html_text = read(html_path)

needs_overlay = 'id="referral-promo"' not in html_text
needs_bar = 'class="referral-bar"' not in html_text
rvpoints_anchor = re.compile(r'^[ \t]*<section class="rvpoints-home"', re.MULTILINE)

if needs_overlay and '<div id="toast"></div>' not in html_text:
    die('No encontré <div id="toast"></div> en app.html. Restaurá el archivo y volvé a intentar.')
if needs_bar and not rvpoints_anchor.search(html_text):
    die('No encontré la sección de RVPOINTS en app.html. Restaurá el archivo y volvé a intentar.')

# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------
print("\n--- Archivos ---")
for rel, content in FILES.items():
    target = os.path.join(ROOT, rel)
    backup(rel)
    write(target, content)
    print("  OK  " + rel)

print("\n--- CSS (se agrega al final) ---")
backup("wallet/static/wallet/app.css")
css_text = read(css_path)
if ".referral-overlay[hidden]" in css_text:
    print("  =   app.css ya tenía el bloque, se omite")
else:
    write(css_path, css_text.rstrip("\n") + "\n" + CSS_APPEND)
    print("  OK  wallet/static/wallet/app.css")

print("\n--- Plantilla ---")
backup("wallet/templates/wallet/app.html")
html_text = bump_asset_versions(html_text)

if needs_overlay:
    anchor = '<div id="toast"></div>'
    html_text = html_text.replace(anchor, anchor + "\n" + OVERLAY, 1)
    print("  OK  overlay del cartel insertado")
else:
    print("  =   overlay del cartel ya presente, se omite")

if needs_bar:
    match = rvpoints_anchor.search(html_text)
    html_text = html_text[:match.start()] + BAR + html_text[match.start():]
    print("  OK  barra del inicio insertada")
else:
    print("  =   barra del inicio ya presente, se omite")

write(html_path, html_text)
print("  OK  wallet/templates/wallet/app.html")

print("""
Listo. Todo aplicado.

Ahora ejecutá, en este orden:
  1) python manage.py makemigrations --check --dry-run
  2) python manage.py migrate
  3) python manage.py runserver

En produccion, ademas:
  python manage.py collectstatic --noinput
  systemctl restart gunicorn

Si algo sale mal, la copia de seguridad esta en:
  """ + BACKUP_DIR)