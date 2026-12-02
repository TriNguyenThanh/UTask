"""Page Object Model (POM) classes for UTask Web E2E tests."""

from .base_page import BasePage
from .course_team_page import CourseTeamPage
from .issue_panel_page import IssuePanelPage
from .login_page import LoginPage
from .project_backlog_page import ProjectBacklogPage
from .project_board_page import ProjectBoardPage

__all__ = [
    "BasePage",
    "CourseTeamPage",
    "IssuePanelPage",
    "LoginPage",
    "ProjectBacklogPage",
    "ProjectBoardPage",
]
