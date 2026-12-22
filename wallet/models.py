import secrets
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
        if self._state.adding:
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
