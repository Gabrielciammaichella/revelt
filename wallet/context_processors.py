from .models import Deposit, DepositStatus, Status, Withdrawal


def admin_queues(request):
    """Load only a small queue on the protected Django admin home page."""
    if not request.user.is_authenticated or not request.user.is_staff or request.path != "/admin/":
        return {}

    return {
        "admin_pending_deposits": list(
            Deposit.objects.filter(status=DepositStatus.PROCESSING)
            .select_related("user")
            .order_by("-created_at")[:10]
        ),
        "admin_pending_withdrawals": list(
            Withdrawal.objects.filter(status=Status.PENDING)
            .select_related("user")
            .order_by("-created_at")[:10]
        ),
    }
