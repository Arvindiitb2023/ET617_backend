# learning/views.py
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import Prefetch, Max,Count
from rest_framework import viewsets, status, mixins
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny

from .models import (
    Category, Course, Module, Video, Quiz, Question, Option, Exercise,
    Profile, Enrollment, Certificate, QuizAttempt,ClickEvent
)
from .serializers import (
    SignupSerializer, ProfileSerializer, CategorySerializer, CourseSerializer,
    QuizSerializer, QuizLiteSerializer, EnrollmentSerializer, CertificateSerializer,
    QuizAttemptSerializer, CourseGradesSerializer,ClickEventInSerializer, ClickEventSummarySerializer,VideoSerializer, VideoCreateSerializer
)
from django.utils import timezone


# ---------- AUTH ----------
class SignupAPIView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        s.save()
        return Response({"message": "Account created successfully"}, status=status.HTTP_201_CREATED)


# ---------- CATALOG ----------
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all().order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]

class VideoViewSet(viewsets.ModelViewSet):
    queryset = Video.objects.all().select_related("module")
    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return VideoCreateSerializer
        return VideoSerializer

class CourseViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CourseSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return (
            Course.objects.filter(published=True)
            .select_related("category")
            .prefetch_related(
                Prefetch("modules", queryset=Module.objects.order_by("order").prefetch_related("videos", "exercises"))
            )
            .order_by("-created_at")
        )

    # Legacy single-quiz getter (kept if you already use it somewhere)
    @action(detail=True, methods=["get"], permission_classes=[AllowAny])
    def quiz(self, request, pk=None):
        quiz = Quiz.objects.filter(module__course_id=pk).order_by('module__order', 'order', 'id').first()
        if not quiz:
            return Response({"detail": "No quiz for this course"}, status=404)
        return Response(QuizSerializer(quiz).data)

    # Enroll action you already added
    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def enroll(self, request, pk=None):
        try:
            course = Course.objects.get(pk=pk)
        except Course.DoesNotExist:
            return Response({"detail": "Course not found"}, status=404)
        try:
            enr, created = Enrollment.objects.get_or_create(user=request.user, course=course)
        except IntegrityError:
            enr = Enrollment.objects.get(user=request.user, course=course)
            created = False
        return Response({"created": created, "enrollment": EnrollmentSerializer(enr).data},
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    # NEW: quizzes list with locking + best attempt
    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def quizzes(self, request, pk=None):
        quizzes = (Quiz.objects
                   .filter(module__course_id=pk)
                   .select_related("module")
                   .order_by("module__order", "order", "id"))
        if not quizzes.exists():
            return Response({"results": []}, status=200)

        attempts = (QuizAttempt.objects
                    .filter(user=request.user, quiz__in=quizzes)
                    .order_by("-score")
                    .values("quiz_id")
                    .annotate(best_score=Max("score"), any_passed=Max("passed")))
        best_by_quiz = {a["quiz_id"]: {"best_score": a["best_score"] or 0.0, "passed": bool(a["any_passed"])}
                        for a in attempts}

        results, unlock = [], True  # first unlocked
        for q in quizzes:
            info = best_by_quiz.get(q.id, {"best_score": 0.0, "passed": False})
            results.append({
                "quiz": QuizLiteSerializer(q).data,
                "best_score": info["best_score"],
                "passed": info["passed"],
                "locked": not unlock,
            })
            unlock = info["passed"]  # next unlocks only if current passed
        return Response({"results": results}, status=200)

    # NEW: grades summary per course
    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def grades(self, request, pk=None):
        course = Course.objects.get(pk=pk)
        quizzes = (Quiz.objects
                   .filter(module__course_id=pk)
                   .select_related("module")
                   .order_by("module__order", "order", "id"))
        total_quizzes = quizzes.count()
        if total_quizzes == 0:
            return Response({
                "course_id": course.id, "course_title": course.title,
                "total_quizzes": 0, "passed_quizzes": 0,
                "overall_score": 0.0, "per_quiz": []
            }, status=200)

        attempts = (QuizAttempt.objects
                    .filter(user=request.user, quiz__in=quizzes)
                    .order_by("-score")
                    .values("quiz_id")
                    .annotate(best_score=Max("score"), any_passed=Max("passed")))
        best_by_quiz = {a["quiz_id"]: (a["best_score"] or 0.0, bool(a["any_passed"])) for a in attempts}

        per_quiz, sum_scores, passed_quizzes = [], 0.0, 0
        for q in quizzes:
            best, passed = best_by_quiz.get(q.id, (0.0, False))
            sum_scores += best
            if passed: passed_quizzes += 1
            per_quiz.append({"quiz_id": q.id, "title": q.title, "best_score": best, "passed": passed})
        overall = (sum_scores / total_quizzes) if total_quizzes else 0.0

        # Update enrollment progress based on passed quizzes
        enrollment, _ = Enrollment.objects.get_or_create(user=request.user, course=course)
        if total_quizzes:
            enrollment.progress = passed_quizzes / total_quizzes
        if passed_quizzes == total_quizzes and total_quizzes > 0:
            enrollment.completed = True
            Certificate.objects.get_or_create(
                user=request.user, course=course,
                defaults={"certificate_data": {"overall_score": overall}}
            )
        enrollment.save()

        return Response({
            "course_id": course.id,
            "course_title": course.title,
            "total_quizzes": total_quizzes,
            "passed_quizzes": passed_quizzes,
            "overall_score": overall,
            "per_quiz": per_quiz
        }, status=200)


# ---------- PROFILE ----------
class ProfileViewSet(mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    def get_queryset(self): return Profile.objects.filter(user=self.request.user)
    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def me(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return Response(ProfileSerializer(profile).data)
    def get_object(self):
        obj = Profile.objects.get(pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, obj)
        if obj.user != self.request.user:
            self.permission_denied(self.request, message="Not your profile")
        return obj


# ---------- ENROLLMENTS ----------
class EnrollmentViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = EnrollmentSerializer
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return Enrollment.objects.filter(user=self.request.user).select_related("course").order_by("-enrolled_at")
    def perform_create(self, serializer):
        serializer.save(user=self.request.user, progress=0.0, completed=False)


# ---------- CERTIFICATES ----------
class CertificateViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = CertificateSerializer
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return Certificate.objects.filter(user=self.request.user).select_related("course").order_by("-issued_at")


# ---------- QUIZ: get single quiz + submit ----------
class QuizViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /quiz/<id>/ -> full quiz with questions & options
    """
    queryset = Quiz.objects.all().select_related("module").prefetch_related("questions__options")
    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated]  # user must be logged in


class SubmitQuizAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, quiz_id: int):
        try:
            quiz = Quiz.objects.get(pk=quiz_id)
        except Quiz.DoesNotExist:
            return Response({"detail": "Quiz not found"}, status=404)

        answers = request.data.get("answers") or {}
        if not isinstance(answers, dict) or not answers:
            return Response({"detail": "answers must be a non-empty object"}, status=400)

        questions = list(quiz.questions.all().prefetch_related("options"))
        total = len(questions)
        correct = 0
        option_map = {opt.id: opt for q in questions for opt in q.options.all()}
        for q in questions:
            chosen_id = answers.get(str(q.id)) or answers.get(int(q.id))
            chosen = option_map.get(int(chosen_id)) if chosen_id else None
            if chosen and chosen.is_correct:
                correct += 1

        score_fraction = (correct / total) if total else 0.0
        passed = score_fraction >= float(quiz.passing_score)

        # Save attempt
        QuizAttempt.objects.create(
            user=request.user, quiz=quiz,
            total=total, correct=correct, score=score_fraction, passed=passed
        )

        # Recompute enrollment progress on distinct passed quizzes
        course = quiz.module.course
        total_quizzes = Quiz.objects.filter(module__course=course).count()
        passed_count = (QuizAttempt.objects
                        .filter(user=request.user, quiz__module__course=course, passed=True)
                        .values("quiz_id").distinct().count())
        enrollment, _ = Enrollment.objects.get_or_create(user=request.user, course=course)
        if total_quizzes:
            enrollment.progress = passed_count / total_quizzes
        if passed_count == total_quizzes and total_quizzes > 0:
            enrollment.completed = True
            Certificate.objects.get_or_create(
                user=request.user, course=course,
                defaults={"certificate_data": {"overall_score": enrollment.progress}}
            )
        enrollment.save()

        return Response({"total": total, "correct": correct, "score": score_fraction, "passed": passed}, status=200)

class ClickEventsIngestAPIView(APIView):
    """
    POST /analytics/events/
    Accepts one event object or a list of events. Uses JWT auth if present;
    otherwise stores as anonymous (user=None). Good for sendBeacon() too.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        payload = request.data
        many = isinstance(payload, list)
        serializer = ClickEventInSerializer(data=payload, many=many, context={"request": request})
        serializer.is_valid(raise_exception=True)

        # Attach user (if authenticated)
        user = request.user if request.user and request.user.is_authenticated else None
        objs = []
        now = timezone.now()

        def make_obj(item):
            def to_int_or_none(val):
                try:
                    # If it's a model instance, get its PK
                    if hasattr(val, "pk"):
                        return val.pk
                    return int(val)
                except (TypeError, ValueError):
                    return None

            return ClickEvent(
                user=user,
                session_id=item.get("session_id", ""),
                ts=item.get("ts") or now,
                event_type=item["event_type"],
                route=item.get("route", "")[:256],
                referrer=item.get("referrer", "")[:256],
                course_id=to_int_or_none(item.get("course")),
                module_id=to_int_or_none(item.get("module")),
                video_id=to_int_or_none(item.get("video")),
                quiz_id=to_int_or_none(item.get("quiz")),
                meta=item.get("meta"),
            )

        if many:
            objs = [make_obj(item) for item in serializer.validated_data]
        else:
            objs = [make_obj(serializer.validated_data)]

        ClickEvent.objects.bulk_create(objs, ignore_conflicts=True)
        return Response({"stored": len(objs)}, status=201)


class MyAnalyticsSummaryAPIView(APIView):
    """
    GET /analytics/me/summary/?days=7
    Returns per-user simple stats for the last N days (default 7).
    Requires auth.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        days = int(request.query_params.get("days", 7))
        since = timezone.now() - timezone.timedelta(days=days)

        qs = ClickEvent.objects.filter(user=request.user, ts__gte=since)
        total = qs.count()
        by_event = dict(qs.values_list("event_type").annotate(c=Count("id")).values_list("event_type", "c"))
        data = {"total": total, "by_event": by_event}
        return Response(ClickEventSummarySerializer(data).data)