from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _

from apps.notifications.models import Notification

NOTIFICATIONS_PER_PAGE = 20


@login_required
def notification_list(request):
    """List all notifications for the current user, paginated."""
    qs = Notification.objects.filter(recipient=request.user).order_by("-created_at")
    unread_count = qs.filter(is_read=False).count()
    paginator = Paginator(qs, NOTIFICATIONS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "notifications/notification_list.html",
        {"notifications": page_obj, "unread_count": unread_count, "page_obj": page_obj},
    )


@login_required
def notification_mark_read(request, pk):
    """Mark a single notification as read."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    if notification.url:
        return redirect(notification.url)
    return redirect("notifications:list")


@login_required
def notification_mark_all_read(request):
    """Mark all notifications as read."""
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return redirect("notifications:list")
