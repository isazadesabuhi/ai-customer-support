from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError

from accounts.roles import SUPPORT_GROUP_PERMISSIONS, SUPPORT_MANAGER_PERMISSIONS
from config.workspace import workspace_atomic


class Command(BaseCommand):
    help = "Create or synchronize the two support groups and their model permissions."

    @workspace_atomic
    def handle(self, *args, **options):
        codenames = [
            permission.split(".")[1] for permission in SUPPORT_MANAGER_PERMISSIONS
        ]
        permissions = list(
            Permission.objects.filter(
                content_type__app_label="support", codename__in=codenames
            )
        )
        if {permission.codename for permission in permissions} != set(codenames) or len(
            permissions
        ) != len(codenames):
            raise CommandError(
                "Expected support model permissions. Run Django migrate first."
            )

        by_codename = {permission.codename: permission for permission in permissions}
        for name, grants in SUPPORT_GROUP_PERMISSIONS.items():
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set(by_codename[grant.split(".")[1]] for grant in grants)
        self.stdout.write(self.style.SUCCESS("Support roles provisioned."))
