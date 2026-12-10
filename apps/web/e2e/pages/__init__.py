"""Page Object Model (POM) exports for Web product E2E regression tests.

Re-exports shared core Page Objects from `tests/e2e/pages/` without duplicating code,
and exposes web-only regression Page Objects owned under `apps/web/e2e/pages/`.
"""

from tests.e2e.pages import (
    BasePage,
    CoursesPage,
    CourseTeamPage,
    IssuePanelPage,
    LoginPage,
    MyWorkPage,
    ProjectBoardPage,
    ProjectInfoPage,
    TeacherCoursesPage,
)

from .github_integration_page import GitHubIntegrationPage
from .issue_attachments_page import IssueAttachmentsPage
from .notification_center_page import NotificationCenterPage
from .password_recovery_page import PasswordRecoveryPage

__all__ = [
    "BasePage",
    "CourseTeamPage",
    "CoursesPage",
    "GitHubIntegrationPage",
    "IssueAttachmentsPage",
    "IssuePanelPage",
    "LoginPage",
    "MyWorkPage",
    "NotificationCenterPage",
    "PasswordRecoveryPage",
    "ProjectBoardPage",
    "ProjectInfoPage",
    "TeacherCoursesPage",
]
