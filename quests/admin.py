from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import Quest, Submission, SubmissionPhoto, Task, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["-date_joined"]
    list_display = ["phone", "name", "is_staff", "approved_count", "pending_count", "date_joined"]
    list_filter = ["is_staff", "is_active"]
    search_fields = ["phone", "name"]
    fieldsets = [
        (None, {"fields": ["phone", "name", "password"]}),
        ("Доступ", {"fields": ["is_active", "is_staff", "is_superuser"]}),
        ("Дати", {"fields": ["date_joined", "last_login"]}),
    ]
    add_fieldsets = [(None, {"classes": ["wide"], "fields": ["phone", "name", "is_staff"]})]
    filter_horizontal = []
    actions = ["reset_pin"]

    @admin.action(description="🔑 Скинути PIN (дитина придумає новий при вході)")
    def reset_pin(self, request, queryset):
        n = 0
        for user in queryset:
            user.set_unusable_password()
            user.save(update_fields=["password"])
            n += 1
        self.message_user(request, f"PIN скинуто: {n}. Хай дитина увійде зі своїм номером і придумає новий PIN.")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _approved=Count("submissions", filter=Q(submissions__status="approved")),
            _pending=Count("submissions", filter=Q(submissions__status="pending")),
        )

    @admin.display(description="виконано", ordering="_approved")
    def approved_count(self, obj):
        return obj._approved

    @admin.display(description="на перевірці", ordering="_pending")
    def pending_count(self, obj):
        return obj._pending


class TaskInline(admin.StackedInline):
    model = Task
    extra = 1
    fields = ["position", "title", "description", "proof_type", "answers"]
    ordering = ["position"]


@admin.register(Quest)
class QuestAdmin(admin.ModelAdmin):
    list_display = ["title", "is_published", "sequential", "task_count", "reward_title", "order"]
    list_editable = ["is_published", "sequential", "order"]
    inlines = [TaskInline]
    readonly_fields = ["reward_preview"]
    fieldsets = [
        (None, {"fields": ["title", "description", "is_published", "sequential", "order"]}),
        (
            "🎁 Нагорода за проходження",
            {"fields": ["reward_title", "reward_description", "reward_image", "reward_preview"]},
        ),
    ]

    @admin.display(description="поточне фото")
    def reward_preview(self, obj):
        if not obj or not obj.reward_image:
            return "—"
        url = reverse("protected_media", args=[obj.reward_image.name])
        return format_html('<img src="{}" style="max-height:200px;border-radius:8px">', url)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_tasks=Count("tasks"))

    @admin.display(description="завдань")
    def task_count(self, obj):
        return obj._tasks

    def save_formset(self, request, form, formset, change):
        """Нові завдання без номера кроку ставимо в кінець."""
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()
        for task in instances:
            if not task.position:
                last = Task.objects.filter(quest=task.quest).order_by("-position").first()
                task.position = (last.position if last else 0) + 1
            task.save()
        formset.save_m2m()


class SubmissionPhotoInline(admin.TabularInline):
    model = SubmissionPhoto
    extra = 0
    can_delete = False
    fields = ["preview"]
    readonly_fields = ["preview"]

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="фото")
    def preview(self, obj):
        url = reverse("protected_media", args=[obj.image.name])
        return format_html('<a href="{}" target="_blank"><img src="{}" style="max-height:240px"></a>', url, url)


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ["created_at", "child", "task", "status", "photo_count"]
    list_filter = ["status", "task__quest"]
    search_fields = ["child__phone", "child__name", "task__title"]
    readonly_fields = ["child", "task", "text", "created_at", "reviewed_at"]
    fields = ["child", "task", "text", "created_at", "status", "admin_comment", "reviewed_at"]
    inlines = [SubmissionPhotoInline]
    actions = ["approve"]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("child", "task", "task__quest").annotate(
            _photos=Count("photos")
        )

    @admin.display(description="фото")
    def photo_count(self, obj):
        return obj._photos

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if "status" in form.changed_data and obj.status != Submission.PENDING:
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)

    @admin.action(description="✅ Прийняти вибрані")
    def approve(self, request, queryset):
        n = queryset.filter(status=Submission.PENDING).update(status=Submission.APPROVED, reviewed_at=timezone.now())
        self.message_user(request, f"Прийнято: {n}")
