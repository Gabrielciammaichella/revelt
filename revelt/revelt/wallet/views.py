import json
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
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import Deposit, OfferPurchase, OfferSettlement, Status, User, Withdrawal
from .offers import OFFERS, OFFERS_BY_CODE
from .rules import commission, withdrawals_open

CBU_RE = re.compile(r"^\d{22}$")
ALIAS_RE = re.compile(r"^[A-Za-z0-9.\-]{6,20}$")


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
    user.refresh_from_db(fields=["balance"])
    today = timezone.localdate()
    today_fees = Withdrawal.objects.filter(user=user, created_at__date=today).aggregate(total=Sum("fee"))["total"]
    total_fees = Withdrawal.objects.filter(user=user).aggregate(total=Sum("fee"))["total"]
    total_income = Deposit.objects.filter(user=user, status=Status.APPROVED).aggregate(total=Sum("amount"))["total"]
    referral_count = User.objects.filter(referred_by=user).count()
    if not user.referral_code:
        user.referral_code = User._meta.get_field("referral_code").get_default()
        user.save(update_fields=["referral_code"])
    return {
        "id": user.pk,
        "full_name": user.full_name,
        "email": user.email,
        "balance": str(user.balance),
        "avatar_url": request.build_absolute_uri(user.avatar.url) if user.avatar else "",
        "referral_code": user.referral_code,
        "referral_link": f"{request.build_absolute_uri('/')}?ref={user.referral_code}",
        "referral_count": referral_count,
        "referral_level": referral_count + 1,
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
    return render(request, "wallet/app.html")


@require_POST
def register(request):
    d = payload(request)
    name = (d.get("full_name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""

    if len(name) < 3:
        return jerr("Ingresá tu nombre completo")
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

    user = User.objects.create_user(email=email, password=password, full_name=name, referred_by=referrer)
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
    rows = User.objects.filter(referred_by=request.user).annotate(team_count=Count("referrals")).order_by("-created_at")[:100]
    items = []
    for user in rows:
        local, sep, domain = user.email.partition("@")
        masked_email = (local[:1] + "•••@" + domain) if sep else ""
        items.append({
            "full_name": user.full_name,
            "email": masked_email,
            "created_at": user.created_at.isoformat(),
            "referral_count": user.team_count,
            "referral_level": user.team_count + 1,
        })
    total = User.objects.filter(referred_by=request.user).count()
    return JsonResponse({"count": total, "level": total + 1, "items": items})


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
    return JsonResponse(
        {
            "id": purchase.id,
            "balance": str(user.balance),
            "matures_at": purchase.matures_at.isoformat(),
            "amount_at_maturity": str(purchase.amount_at_maturity),
        },
        status=201,
    )


@require_GET
@api_login_required
def deposits(request):
    rows = [
        {
            "id": d.id,
            "amount": str(d.amount),
            "status": d.status,
            "receipt": d.receipt.url if d.receipt else "",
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

    file = request.FILES.get("receipt")
    if not file:
        return jerr("Adjuntá el comprobante")
    if file.size > settings.MAX_UPLOAD_SIZE:
        return jerr("El comprobante supera los 6 MB")
    if file.content_type not in settings.ALLOWED_IMAGE_TYPES:
        return jerr("Formato no válido. Usá JPG, PNG o WebP")
    if not get_image_dimensions(file):
        return jerr("El archivo no es una imagen válida")
    file.seek(0)

    dep = Deposit.objects.create(user=request.user, amount=amount, receipt=file)
    return JsonResponse({"id": dep.id, "status": dep.status}, status=201)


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
