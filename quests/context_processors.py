from .models import Submission


def review_counter(request):
    user = getattr(request, "user", None)
    if user and user.is_authenticated and user.is_staff:
        return {"pending_count": Submission.objects.filter(status=Submission.PENDING).count()}
    return {}
