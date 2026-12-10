"""Page Object Model (POM) classes for UTask BTL Web E2E tests."""

from .agent_chat_page import AgentChatPage
from .base_page import BasePage
from .course_team_page import CourseTeamPage
from .courses_page import CoursesPage
from .issue_panel_page import IssuePanelPage
from .login_page import LoginPage
from .my_work_page import MyWorkPage
from .project_board_page import ProjectBoardPage
from .project_info_page import ProjectInfoPage
from .project_workspace_page import ProjectWorkspacePage
from .teacher_courses_page import TeacherCoursesPage

__all__ = [
    "AgentChatPage",
    "BasePage",
    "CourseTeamPage",
    "CoursesPage",
    "IssuePanelPage",
    "LoginPage",
    "MyWorkPage",
    "ProjectBoardPage",
    "ProjectInfoPage",
    "ProjectWorkspacePage",
    "TeacherCoursesPage",
]
