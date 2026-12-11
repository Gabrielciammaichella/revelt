from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("media/<path:media_path>", views.private_media, name="private_media"),
    path("api/register", views.register),
    path("api/login", views.login_view),
    path("api/logout", views.logout_view),
    path("api/me", views.me),
    path("api/offers", views.offers),
    path("api/offers/<slug:offer_code>/buy", views.buy_offer),
    path("api/profile/avatar", views.update_avatar),
    path("api/referrals", views.referrals),
    path("api/point-redemptions", views.point_redemptions),
    path("api/point-redemptions/request", views.redeem_points),
    path("api/profile/password", views.change_password),
    path("api/movements", views.movements),
    path("api/deposits", views.deposits),
    path("api/deposits/create", views.create_deposit),
    path("api/deposits/<int:deposit_id>/inform", views.inform_deposit_payment),
    path("api/withdrawals", views.withdrawals),
    path("api/withdrawals/create", views.create_withdrawal),
]
