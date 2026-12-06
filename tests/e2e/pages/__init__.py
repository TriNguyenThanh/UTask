"""Page Object Model (POM) classes for UTask Web E2E tests."""

from .base_page import BasePage
from .course_team_page import CourseTeamPage
from .github_integration_page import GitHubIntegrationPage
from .issue_attachments_page import IssueAttachmentsPage
from .issue_panel_page import IssuePanelPage
from .login_page import LoginPage
from .my_work_page import MyWorkPage
from .notification_center_page import NotificationCenterPage
from .password_recovery_page import PasswordRecoveryPage
from .project_backlog_page import ProjectBacklogPage
from .project_board_page import ProjectBoardPage
from .project_info_page import ProjectInfoPage

__all__ = [
    "BasePage",
    "CourseTeamPage",
    "GitHubIntegrationPage",
    "IssueAttachmentsPage",
    "IssuePanelPage",
    "LoginPage",
    "MyWorkPage",
    "NotificationCenterPage",
    "PasswordRecoveryPage",
    "ProjectBacklogPage",
    "ProjectBoardPage",
    "ProjectInfoPage",
]
