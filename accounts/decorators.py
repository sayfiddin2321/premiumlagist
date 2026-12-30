from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


staff_required = role_required("admin", "branch_admin", "teacher")
manager_required = role_required("admin", "branch_admin")
admin_required = role_required("admin")
student_required = role_required("student")
