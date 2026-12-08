"""Page Object Model (POM) classes for UTask BTL Web E2E tests."""

from .base_page import BasePage
from .course_team_page import CourseTeamPage
from .courses_page import CoursesPage
from .issue_panel_page import IssuePanelPage
from .login_page import LoginPage
from .my_work_page import MyWorkPage
from .project_board_page import ProjectBoardPage
from .project_info_page import ProjectInfoPage
from .teacher_courses_page import TeacherCoursesPage

__all__ = [
    "BasePage",
    "CourseTeamPage",
    "CoursesPage",
    "IssuePanelPage",
    "LoginPage",
    "MyWorkPage",
    "ProjectBoardPage",
    "ProjectInfoPage",
    "TeacherCoursesPage",
]
