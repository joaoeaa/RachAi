from django.contrib import admin

from rachais.models import Expense, ExpenseAttachment, Group, Participant, Profile

# Register your models here.
admin.site.register(Group)
admin.site.register(Participant)
admin.site.register(Expense)
admin.site.register(Profile)


@admin.register(ExpenseAttachment)
class ExpenseAttachmentAdmin(admin.ModelAdmin):
    # Sem a coluna dos bytes: a listagem não puxa as imagens do banco.
    list_display = ("id", "expense", "content_type", "size", "uploaded_by", "created_at")

    def get_queryset(self, request):
        return super().get_queryset(request).defer("content").select_related("expense", "uploaded_by")
