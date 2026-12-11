from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

FEE_RATE = Decimal("0.027")
WINDOW_DAY = 0
WINDOW_START = 8
WINDOW_END = 21


def q(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def withdrawals_open(moment=None) -> bool:
    now = timezone.localtime(moment or timezone.now())
    return now.weekday() == WINDOW_DAY and WINDOW_START <= now.hour < WINDOW_END


def commission(amount: Decimal) -> Decimal:
    return q(Decimal(amount) * FEE_RATE)
