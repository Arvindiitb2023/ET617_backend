# learning/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    SignupAPIView, CategoryViewSet, CourseViewSet, ProfileViewSet,VideoViewSet,
    EnrollmentViewSet, CertificateViewSet, SubmitQuizAPIView,QuizViewSet,ClickEventsIngestAPIView,MyAnalyticsSummaryAPIView
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'courses', CourseViewSet, basename='course')
router.register(r'profile', ProfileViewSet, basename='profile')
router.register(r'enrollments', EnrollmentViewSet, basename='enrollment')
router.register(r'certificates', CertificateViewSet, basename='certificate')
router.register(r'quiz', QuizViewSet, basename='quiz') 
router.register(r"videos", VideoViewSet, basename="video")

urlpatterns = [
    path('auth/signup/', SignupAPIView.as_view(), name='signup'),
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('quiz/<int:quiz_id>/submit/', SubmitQuizAPIView.as_view(), name='submit_quiz'),
    path("analytics/events/", ClickEventsIngestAPIView.as_view(), name="analytics-events"),
    path("analytics/me/summary/", MyAnalyticsSummaryAPIView.as_view(), name="analytics-me-summary"),
    path('', include(router.urls)),
]
