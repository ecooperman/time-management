import enum
from datetime import datetime

from shared_python import owned
from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base

USER_ACTIVE = "active"
USER_REMOVED = "removed"


class User(Base):
    """A person with an account in this app. Accounts are made only by an administrator (default-deny: signing in is
    not enough) or, for an administrator, on first sign-in. Everything below belongs to one User (owned.OwnedMixin),
    and nobody can see or change another's rows."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False, default=USER_ACTIVE, server_default=USER_ACTIVE)
    created_at = Column(DateTime, default=datetime.utcnow)
    # When they last used the app and on how many different (UTC) days: counts only, kept by shared_python.usage for the dashboard's stats pages.
    last_seen_at = Column(DateTime, nullable=True)
    active_days = Column(Integer, nullable=False, default=0, server_default="0")


class TaskStatus(str, enum.Enum):
    open = "open"
    done = "done"
    on_hold = "on_hold"


class Category(Base, owned.OwnedMixin):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_categories_owner_id_name"),)

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)  # unique per person
    color = Column(String, nullable=False)

    tasks = relationship("Task", back_populates="category")


class Person(Base, owned.OwnedMixin):
    """LEGACY (2026-11-20): jobs moved to the resume app, so this table and `jobs` are no longer used by the app; they are kept as a record and as
    the source for the resume app's one-time import. A label jobs can be tagged with (e.g. you and a partner whose job search you track together). Just a name and
    colour to filter by: it is NOT an account and gives nobody access to anything. Each person with an account
    keeps their own list of these."""

    __tablename__ = "people"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_people_owner_id_name"),)

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)  # unique per account
    color = Column(String, nullable=False)
    # The resume app's own Person.slug (see that app's app/models.py) that
    # resume generation should tailor for this person's jobs - e.g. "rach".
    # Null means "use the resume app's default person" - so whoever's
    # already the default there needs zero configuration here; only a
    # second household member needs to set this. See app/resume_gen.py.
    resume_person_slug = Column(String, nullable=True)

    jobs = relationship("Job", back_populates="person")


class Job(Base, owned.OwnedMixin):
    """LEGACY (2026-11-20): see Person above. Jobs live in the resume app now; this table is only a record."""

    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    url = Column(String, nullable=False)
    company = Column(String, nullable=True)
    company_url = Column(String, nullable=True)
    applied = Column(Boolean, nullable=False, default=False)

    # Which Person label this job is tagged with (see Person above; not the account that owns the job, that is
    # owner_id from OwnedMixin). Nullable - jobs imported before this feature existed, or added without picking
    # anyone, are simply untagged rather than defaulted to a guess.
    person_id = Column(Integer, ForeignKey("people.id"), nullable=True)

    # Populated by bulk CSV import from the job-scoring Chrome extension;
    # null for jobs entered by hand. Re-importing a URL that's already here
    # refreshes these fields only - applied and everything else is left
    # alone, since re-scoring shouldn't touch your tracked progress.
    salary = Column(String, nullable=True)
    tier = Column(String, nullable=True)
    summary = Column(String, nullable=True)
    matched = Column(String, nullable=True)
    gaps = Column(String, nullable=True)
    strengths = Column(String, nullable=True)
    scored_at = Column(DateTime, nullable=True)
    jd_text = Column(String, nullable=True)

    # Populated by the "Generate Resume" feature: a tailored copy of
    # resume data (fetched live from the resume app, then tailored to this
    # job's jd_text by Claude) plus a matching cover letter. Rendered to
    # PDF/DOCX on demand via the resume app, not stored as binary here -
    # see app/resume_gen.py. Regenerating overwrites all three together.
    generated_resume_yaml = Column(String, nullable=True)
    generated_cover_letter = Column(String, nullable=True)
    resume_generated_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    tasks = relationship("Task", back_populates="job")
    person = relationship("Person", back_populates="jobs")


class Task(Base, owned.OwnedMixin):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True)  # LEGACY: jobs now live in the resume app; kept only so old data is not lost. Use link_url.
    # A plain web link for the task (for an apply task, the job posting). Set from the old linked job when jobs moved to the resume app (2026-11-20).
    link_url = Column(String, nullable=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    status = Column(Enum(TaskStatus), nullable=False, default=TaskStatus.open)

    # Kept as two distinct columns for a future "due date" feature. For now
    # both are set together whenever a task is placed on the calendar.
    due_date = Column(DateTime, nullable=True)
    scheduled_date = Column(DateTime, nullable=True, index=True)

    estimate_minutes = Column(Integer, nullable=True)
    actual_minutes = Column(Integer, nullable=True)

    # Manual priority ordering within a day (or within the backlog). Lower
    # sorts first; left sparse (multiples of 10) so drags can renumber
    # cheaply without touching every row.
    sort_order = Column(Integer, nullable=False, default=0)
    is_important = Column(Boolean, nullable=False, default=False)

    # A task with repeat_daily=True is the origin of a series: on read,
    # missing days from its scheduled_date through repeat_until (or
    # indefinitely) get lazily materialized as independent Task rows
    # carrying series_id back to this one. Each materialized occurrence is
    # otherwise a normal task - done/edits/drags on it never touch siblings.
    repeat_daily = Column(Boolean, nullable=False, default=False)
    repeat_until = Column(DateTime, nullable=True)
    series_id = Column(Integer, ForeignKey("tasks.id"), nullable=True, index=True)

    # Only meaningful on an origin (repeat_daily=True): comma-separated
    # "YYYY-MM-DD" dates the user has explicitly deleted an occurrence for.
    # materialize_recurring's lazy gap-filling can't otherwise tell "never
    # created yet" apart from "deliberately removed" - without this, deleting
    # a today-or-future occurrence of a still-active series gets silently
    # undone the next time that date is fetched. See crud.delete_task.
    excluded_recurrence_dates = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    # Push-notification reminder plan (see app/reminders.py for the
    # scheduler that acts on these). remind_at is the first nag; if
    # remind_snooze_minutes is also set, it keeps re-nagging on that
    # interval until either the task is done or remind_max_count is hit
    # (null = no cap). remind_count_sent/last_reminded_at are bookkeeping
    # the scheduler owns - editing any of the three plan fields above
    # resets both (see crud.update_task), and reopening a done task does
    # too, so a task's nag cycle always restarts clean.
    remind_at = Column(DateTime, nullable=True)
    remind_snooze_minutes = Column(Integer, nullable=True)
    remind_max_count = Column(Integer, nullable=True)
    remind_count_sent = Column(Integer, nullable=False, default=0)
    last_reminded_at = Column(DateTime, nullable=True)

    category = relationship("Category", back_populates="tasks")
    job = relationship("Job", back_populates="tasks")


class PushSubscription(Base, owned.OwnedMixin):
    """One row per subscribed browser/device (Web Push - see app/push.py). A device belongs to ONE account (the one that
    registered it), and only that account's reminders are sent to it."""

    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True)
    endpoint = Column(String, unique=True, nullable=False)
    p256dh = Column(String, nullable=False)
    auth = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


# Tell the dashboard when someone's access to this app changes (shared_python.access_events), so every menu's list of apps follows.
from shared_python import access_events  # noqa: E402

access_events.install(User)
