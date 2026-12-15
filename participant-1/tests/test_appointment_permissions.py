from types import SimpleNamespace
from appointments.permissions import IsAdminOrOwnMaster, IsAdminOnly


def request_for(role, master_id=None, authenticated=True):
    user = SimpleNamespace(
        role=role,
        master_id=master_id,
        is_authenticated=authenticated,
    )
    return SimpleNamespace(user=user)


def appointment(master_id):
    return SimpleNamespace(master_id=master_id)


def test_admin_can_access_any_appointment():
    permission = IsAdminOrOwnMaster()
    request = request_for("admin")

    assert permission.has_permission(request, None)
    assert permission.has_object_permission(request, None, appointment(10))
    assert permission.has_object_permission(request, None, appointment(20))


def test_master_can_access_only_own_appointment():
    permission = IsAdminOrOwnMaster()
    request = request_for("master", master_id=10)

    assert permission.has_permission(request, None)
    assert permission.has_object_permission(request, None, appointment(10))
    assert not permission.has_object_permission(request, None, appointment(20))


def test_unauthenticated_user_cannot_access_appointments():
    permission = IsAdminOrOwnMaster()
    request = request_for("master", master_id=10, authenticated=False)

    assert not permission.has_permission(request, None)


def test_only_admin_can_reschedule_or_cancel():
    permission = IsAdminOnly()

    assert permission.has_permission(request_for("admin"), None)
    assert not permission.has_permission(request_for("master", master_id=10), None)
