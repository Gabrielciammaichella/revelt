import json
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
