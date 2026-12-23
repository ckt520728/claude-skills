from .auth import client_ip
from .models import AuditLog


def log(request, action, target="", detail="", user=None):
    actor = user or (request.user if request.user.is_authenticated else None)
    AuditLog.objects.create(user=actor, action=action, target=str(target)[:80], detail=detail[:300], ip=client_ip(request))
