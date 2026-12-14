from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_phone, name="login"),
    path("login/code/", views.login_code, name="login_code"),
    path("logout/", views.logout_view, name="logout"),
    path("welcome/", views.welcome, name="welcome"),
    path("quests/", views.quest_list, name="quest_list"),
    path("quests/<int:pk>/", views.quest_detail, name="quest_detail"),
    path("tasks/<int:pk>/", views.task_detail, name="task_detail"),
    path("rating/", views.rating, name="rating"),
    path("rewards/", views.rewards, name="rewards"),
    path("review/", views.review, name="review"),
    path("review/<int:pk>/", views.review_decide, name="review_decide"),
    path("media/<path:path>", views.protected_media, name="protected_media"),
]
