# learning/admin.py
from django.contrib import admin
from .models import Category, Course, Module, Video, Quiz, Question, Option, Exercise, Profile, Enrollment, Certificate,ClickEvent

admin.site.register(Category)
admin.site.register(Course)
admin.site.register(Module)
admin.site.register(Quiz)
admin.site.register(Question)
admin.site.register(Option)
admin.site.register(Exercise)
admin.site.register(Profile)
admin.site.register(Enrollment)
admin.site.register(Certificate)

@admin.register(ClickEvent)
class ClickEventAdmin(admin.ModelAdmin):
    list_display = ("ts","event_type","user","route","course","quiz")
    list_filter  = ("event_type","course","quiz")
    search_fields = ("route","referrer","session_id")

@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "has_file", "has_external")
    list_filter  = ("module",)
    search_fields = ("title",)

    def has_file(self, obj): return bool(obj.file)
    def has_external(self, obj): return bool(obj.external_url)