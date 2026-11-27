from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import TestCase

from club.exceptions import BadRequest
from common.data.ban import BanReason
from users.helpers import calculate_progressive_ban_days, custom_ban_user, extend_membership
from users.models.user import User


def _create_user(slug, membership_days=30, metadata=None):
    return User.objects.create(
        slug=slug,
        email=f"{slug}@test.com",
        full_name=slug,
        membership_started_at=datetime.utcnow() - timedelta(days=30),
        membership_expires_at=datetime.utcnow() + timedelta(days=membership_days),
        moderation_status=User.MODERATION_STATUS_APPROVED,
        is_email_verified=True,
        metadata=metadata,
    )


class TestUserBanHelpers(TestCase):
    def test_calculate_progressive_ban_days_for_first_ban(self):
        user = _create_user("ban_first")

        days = calculate_progressive_ban_days(user, min_days=5)

        self.assertEqual(days, 5)

    def test_calculate_progressive_ban_days_uses_next_step(self):
        user = _create_user("ban_next", metadata={"last_ban": {"days": 3}})

        days = calculate_progressive_ban_days(user, min_days=2)

        self.assertEqual(days, 10)

    @patch("users.helpers.send_banned_email")
    @patch("users.helpers.notify_user_ban")
    @patch("users.helpers.notify_admins_on_ban")
    def test_custom_ban_records_long_ban_and_notifies(
        self,
        mock_admins,
        mock_notify,
        mock_email,
    ):
        user = _create_user("ban_long", membership_days=5)
        reason = BanReason(name="spam", description="spammy")

        result = custom_ban_user(user=user, days=90, reason=reason)

        user.refresh_from_db()
        self.assertTrue(result)
        self.assertEqual(user.metadata["last_ban"]["days"], 90)
        self.assertEqual(user.metadata["last_ban"]["reason"], "spam")
        mock_email.assert_called_once()
        mock_notify.assert_called_once()
        mock_admins.assert_called_once()


class TestExtendMembership(TestCase):
    def test_extension_starts_now_for_expired_member(self):
        user = _create_user("extend_expired", membership_days=-5)

        result = extend_membership(days=10, user=user)

        user.refresh_from_db()
        self.assertEqual(result, user.membership_expires_at)
        self.assertEqual(user.membership_platform_type, User.MEMBERSHIP_PLATFORM_DIRECT)
        self.assertAlmostEqual(result, datetime.utcnow() + timedelta(days=10), delta=timedelta(seconds=2))

    def test_extension_adds_to_existing_membership_without_debiting_others(self):
        user = _create_user("extend_active", membership_days=30)
        other = _create_user("extend_other", membership_days=120)
        user_before = user.membership_expires_at
        other_before = other.membership_expires_at

        extend_membership(days=7, user=user)

        user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(user.membership_expires_at, user_before + timedelta(days=7))
        self.assertEqual(other.membership_expires_at, other_before)

    def test_non_positive_extension_leaves_membership_unchanged(self):
        user = _create_user("extend_invalid", membership_days=30)
        before = user.membership_expires_at

        for days in [0, -1]:
            with self.subTest(days=days):
                with self.assertRaises(BadRequest):
                    extend_membership(days=days, user=user)

                user.refresh_from_db()
                self.assertEqual(user.membership_expires_at, before)
