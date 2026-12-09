from django.urls import path
from . import views

app_name = "rachais"

urlpatterns = [
    path("", views.group_list, name="group_list"),
    path("home/", views.group_list, name="home"),
    path("groups/", views.group_list, name="group_list"),
    path("groups/create/", views.create_group, name="create_group"),
    path("groups/<int:group_id>/", views.group_detail, name="group_detail"),
    path("groups/<int:group_id>/delete/", views.delete_group, name="delete_group"),
    path("groups/<int:group_id>/add-participant/", views.add_participant, name="add_participant"),
    path(
        "groups/<int:group_id>/participants/<int:participant_id>/remove/",
        views.remove_participant,
        name="remove_participant",
    ),
    path("groups/<int:group_id>/invite/regenerate/", views.regenerate_invite, name="regenerate_invite"),
    path("convite/<str:token>/", views.join_group, name="join_group"),
    path("ver/<str:token>/", views.shared_group, name="shared_group"),
    path("groups/<int:group_id>/share/regenerate/", views.regenerate_share, name="regenerate_share"),
    path("groups/<int:group_id>/expenses/add/", views.add_expense, name="add_expense"),
    path(
        "groups/<int:group_id>/incluir-nas-antigas/",
        views.include_in_expenses,
        name="include_in_expenses",
    ),
    path("groups/<int:group_id>/expenses/<int:expense_id>/edit/", views.edit_expense, name="edit_expense"),
    path("groups/<int:group_id>/expenses/<int:expense_id>/delete/", views.delete_expense, name="delete_expense"),
    path(
        "groups/<int:group_id>/expenses/<int:expense_id>/anexos/<int:attachment_id>/",
        views.expense_attachment,
        name="expense_attachment",
    ),
    path("ver/<str:token>/anexos/<int:attachment_id>/", views.shared_attachment, name="shared_attachment"),
    path("debts/pay/", views.pay_debt, name="pay_debt"),
    path("groups/<int:group_id>/payments/<int:payment_id>/undo/", views.undo_payment, name="undo_payment"),
    path("groups/<int:group_id>/pagamentos/novo/", views.register_payment, name="register_payment"),
]
