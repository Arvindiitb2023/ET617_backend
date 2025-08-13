# learning/serializers.py
from django.contrib.auth.models import User
from rest_framework import serializers
from .models import (
    Category, Course, Module, Video, Quiz, Question, Option, Exercise,
    Profile, Enrollment, Certificate, QuizAttempt,ClickEvent
)

# ---------- Auth / Profile ----------
class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=6)
    full_name = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email already registered.")
        return value

    def create(self, validated_data):
        email = validated_data["email"].lower()
        password = validated_data["password"]
        full_name = validated_data.get("full_name", "")
        user = User.objects.create_user(username=email, email=email, password=password)
        Profile.objects.create(user=user, full_name=full_name)
        return user


class ProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Profile
        fields = ["id", "email", "username", "full_name", "interests", "domain", "created_at"]


# ---------- Catalog ----------
class VideoSerializer(serializers.ModelSerializer):
    # expose a unified "url" for the player
    url = serializers.SerializerMethodField()

    class Meta:
        model = Video
        fields = ["id", "title", "url", "duration_seconds", "module"]

    def get_url(self, obj):
        return obj.url  # from @property above


class VideoCreateSerializer(serializers.ModelSerializer):
    """Use this for create/update so we can accept either 'file' or 'external_url'."""
    class Meta:
        model = Video
        fields = ["id", "title", "file", "external_url", "duration_seconds", "module"]

    def validate(self, attrs):
        file = attrs.get("file")
        url = attrs.get("external_url")
        if not file and not url:
            raise serializers.ValidationError("Provide either a video file or an external_url.")
        if file and url:
            raise serializers.ValidationError("Provide only one: file OR external_url.")
        return attrs


class ExerciseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exercise
        fields = ["id", "title", "instructions", "payload"]


class ModuleSerializer(serializers.ModelSerializer):
    videos = VideoSerializer(many=True, read_only=True)
    exercises = ExerciseSerializer(many=True, read_only=True)

    class Meta:
        model = Module
        fields = ["id", "title", "order", "videos", "exercises"]


class CourseSerializer(serializers.ModelSerializer):
    modules = ModuleSerializer(many=True, read_only=True)
    category = serializers.StringRelatedField()

    class Meta:
        model = Course
        fields = ["id", "title", "slug", "description", "category", "created_at", "published", "modules"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]


# ---------- Quiz ----------
class OptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = ["id", "text", "is_correct"]  # keep is_correct visible for demo


class QuestionSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ["id", "text", "order", "options"]


class QuizSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)
    module_title = serializers.CharField(source="module.title", read_only=True)

    class Meta:
        model = Quiz
        fields = ["id", "title", "passing_score", "order", "module_title", "questions"]


class QuizLiteSerializer(serializers.ModelSerializer):
    module_title = serializers.CharField(source="module.title", read_only=True)

    class Meta:
        model = Quiz
        fields = ["id", "title", "order", "passing_score", "module_title"]


# ---------- Enrollment / Certificate ----------
class EnrollmentSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = Enrollment
        fields = ["id", "course", "course_title", "enrolled_at", "completed", "progress"]


class CertificateSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = Certificate
        fields = ["id", "course", "course_title", "issued_at", "certificate_data"]


# ---------- Attempts / Grades ----------
class QuizAttemptSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)

    class Meta:
        model = QuizAttempt
        fields = ["id", "quiz", "quiz_title", "submitted_at", "total", "correct", "score", "passed"]


class CourseGradesSerializer(serializers.Serializer):
    course_id = serializers.IntegerField()
    course_title = serializers.CharField()
    total_quizzes = serializers.IntegerField()
    passed_quizzes = serializers.IntegerField()
    overall_score = serializers.FloatField()  # 0..1
    per_quiz = serializers.ListField()        # [{quiz_id, title, best_score, passed}, ...]


class ClickEventInSerializer(serializers.ModelSerializer):
    # allow anonymous; user is taken from request if available
    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = ClickEvent
        fields = [
            "user", "session_id", "ts", "event_type", "route", "referrer",
            "course", "module", "video", "quiz", "meta"
        ]
        extra_kwargs = {
            "ts": {"required": False},  # backend will default if omitted
        }

class ClickEventSummarySerializer(serializers.Serializer):
    # used by summary endpoint
    total = serializers.IntegerField()
    by_event = serializers.DictField(child=serializers.IntegerField())