# learning/models.py
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.exceptions import ValidationError


class Category(models.Model):
    """
    Domain / category for courses (e.g. 'Web', 'ML', 'Control Systems').
    """
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Course(models.Model):
    """
    Core course object.
    """
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, related_name='courses', on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    published = models.BooleanField(default=True)

    def __str__(self):
        return self.title


class Module(models.Model):
    """
    Modules are ordered sections inside a course (e.g., Module 1: HTML Basics).
    """
    course = models.ForeignKey(Course, related_name='modules', on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"{self.course.title} - {self.title}"


class Video(models.Model):
    module = models.ForeignKey(Module, related_name='videos', on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    # EITHER upload a file...
    file = models.FileField(upload_to="course_videos/", null=True, blank=True)
    # ...OR use an external URL (YouTube, etc.)
    external_url = models.URLField(blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)

    def clean(self):
        if not self.file and not self.external_url:
            raise ValidationError("Provide either a video file or an external_url.")
        if self.file and self.external_url:
            raise ValidationError("Provide only one: video file OR external_url.")

    @property
    def url(self):
        # Keep the same key name your frontend already expects: "url"
        return self.file.url if self.file else self.external_url

    def __str__(self):
        return self.title


class Quiz(models.Model):
    module = models.ForeignKey(Module, related_name='quizzes', on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    passing_score = models.FloatField(default=0.6)  # fraction of correct answers
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['module__order', 'order', 'id']

    def __str__(self):
        return f"{self.module} - {self.title}"


class QuizAttempt(models.Model):
    user = models.ForeignKey(User, related_name='quiz_attempts', on_delete=models.CASCADE)
    quiz = models.ForeignKey(Quiz, related_name='attempts', on_delete=models.CASCADE)
    submitted_at = models.DateTimeField(default=timezone.now)
    total = models.PositiveIntegerField(default=0)
    correct = models.PositiveIntegerField(default=0)
    score = models.FloatField(default=0.0)  # 0..1
    passed = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=['user', 'quiz', 'submitted_at'])]

    def __str__(self):
        return f"{self.user.username} - {self.quiz.title} ({self.score*100:.1f}%)"


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, related_name='questions', on_delete=models.CASCADE)
    text = models.TextField()
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return self.text[:80]


class Option(models.Model):
    question = models.ForeignKey(Question, related_name='options', on_delete=models.CASCADE)
    text = models.CharField(max_length=400)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return self.text[:80]


class Exercise(models.Model):
    module = models.ForeignKey(Module, related_name='exercises', on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    instructions = models.TextField(blank=True)
    payload = models.JSONField(null=True, blank=True)  # e.g. items, steps

    def __str__(self):
        return self.title


class Profile(models.Model):
    """
    User profile for storing name, interests, domain, etc.
    """
    user = models.OneToOneField(User, related_name='profile', on_delete=models.CASCADE)
    full_name = models.CharField(max_length=255, blank=True)
    interests = models.TextField(blank=True)
    domain = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"Profile of {self.user.username}"


class Enrollment(models.Model):
    """
    Tracks which courses a user enrolled in and progress metadata.
    """
    user = models.ForeignKey(User, related_name='enrollments', on_delete=models.CASCADE)
    course = models.ForeignKey(Course, related_name='enrollments', on_delete=models.CASCADE)
    enrolled_at = models.DateTimeField(default=timezone.now)
    completed = models.BooleanField(default=False)
    progress = models.FloatField(default=0.0)  # fraction 0..1

    class Meta:
        unique_together = ('user', 'course')

    def __str__(self):
        return f"{self.user.username} -> {self.course.title}"


class Certificate(models.Model):
    user = models.ForeignKey(User, related_name='certificates', on_delete=models.CASCADE)
    course = models.ForeignKey(Course, related_name='certificates', on_delete=models.CASCADE)
    issued_at = models.DateTimeField(default=timezone.now)
    certificate_data = models.JSONField(null=True, blank=True)  # store path, metadata, signature

    class Meta:
        unique_together = ('user', 'course')

    def __str__(self):
        return f"Certificate: {self.user.username} - {self.course.title}"

class ClickEvent(models.Model):
    class EventType(models.TextChoices):
        PAGE_VIEW     = "page_view", "Page view"
        ENROLL        = "enroll", "Enroll"
        VIDEO_PLAY    = "video_play", "Video play"
        VIDEO_PROGRESS= "video_progress", "Video progress"
        VIDEO_PAUSE   = "video_pause", "Video pause"
        QUIZ_OPEN     = "quiz_open", "Quiz open"
        QUIZ_ANSWER   = "quiz_answer", "Quiz answer"
        QUIZ_SUBMIT   = "quiz_submit", "Quiz submit"
        CTA_CLICK     = "cta_click", "CTA click"
        OTHER         = "other", "Other"

    # who/when
    user        = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="click_events")
    session_id  = models.CharField(max_length=64, db_index=True)  # from frontend (uuid)
    ts          = models.DateTimeField(default=timezone.now, db_index=True)

    # what
    event_type  = models.CharField(max_length=32, choices=EventType.choices)
    route       = models.CharField(max_length=256, blank=True)       # e.g. /course/12
    referrer    = models.CharField(max_length=256, blank=True)       # previous route

    # optional context
    course      = models.ForeignKey('Course', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    module      = models.ForeignKey('Module', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    video       = models.ForeignKey('Video',  null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    quiz        = models.ForeignKey('Quiz',   null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    # details (duration, percent, label, etc.)
    meta        = models.JSONField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["ts"]),
            models.Index(fields=["event_type", "ts"]),
            models.Index(fields=["user", "ts"]),
            models.Index(fields=["course", "ts"]),
        ]

    def __str__(self):
        return f"{self.ts.isoformat()} [{self.event_type}] user={self.user_id} route={self.route}"