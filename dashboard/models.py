"""Data model for the Eagle translation-workflow dashboard (Phase 1)."""

import re
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings as dj_settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from .clock import window12


# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------

class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    OPERATION = "operation", "Operation"
    TEAM_LEAD = "team_lead", "Team Leader"
    TRANSLATOR = "translator", "Translator"
    #: Added with the HR module. "Manager" in the spec is the team leader we
    #: already had, so it is not repeated here.
    HR = "hr", "HR"
    REVIEWER = "reviewer", "Reviewer"
    ACCOUNTING = "accounting", "Accounting"
    #: Added with the B2B identity-masking requirements. Researches and
    #: contacts companies; sees a client's real identity only when the admin
    #: has granted it to this person (``User.client_identity_access``).
    SALES = "sales", "Sales"
    #: The owner's own technical-support account: it can watch the tasks (and nothing of them but who and where) to check that all
    #: is well, and talk to everybody, but it has no work schedule, no leave, no pay and no client's identity.
    SUPPORT = "support", "Technical support"
    #: The real-estate branch's sales team (09/11/2026): nothing to do with the translation side, the B2B or the B2C sheets.
    #: Its people work the CRM sheets (``crm.py``) and talk to their leads from the WhatsApp number the owner gives them; the
    #: CRM manager (``User.crm_manager``) makes the sheets and hands each to one of them.
    CRM = "crm", "CRM"


#: The only roles the admin may grant the real client identity to. Everyone
#: else - operation, team leader, translator, HR, reviewer - executes on the
#: client code, and a flag left ticked on them is ignored, not honoured.
IDENTITY_GRANTABLE_ROLES = (Role.SALES, Role.ACCOUNTING)
#: Who may hold an address on the company mailbox (``User.mail_alias``): the
#: people who answer clients by mail. The admin sets it for each of them
#: (29/09/2026); the admin needs none - they read every line.
MAIL_ALIAS_ROLES = (Role.SALES, Role.OPERATION)
#: Who may hold a WhatsApp number of their own (``User.wa_phone_number_id``): the same people, by the same rule (11/10/2026:
#: the operation too, set by the admin on the staff page). A client who writes to it is theirs and the admin's.
#: CRM too (09/11/2026): the real-estate sales people answer their leads on the number the owner gives them, and have no mail.
WA_LINE_ROLES = (*MAIL_ALIAS_ROLES, Role.CRM)
#: Who has an agreed price of 250 words (``User.cost_per_250``): the people who translate.
COST_RATE_ROLES = (Role.TRANSLATOR, Role.TEAM_LEAD)


class SalesTrack(models.TextChoices):
    """What a Sales person sells, as the owner sets it on their file (15/10/2026): no new role. B2B is the companies abroad
    on the company sheets; B2C is the companies inside Egypt, reached online (calls, messages) or in the field (the Sales
    person goes to the company and proves it with their location, ``b2c.py``)."""

    B2B = "b2b", "B2B"
    B2C_ONLINE = "b2c_online", "B2C online"
    B2C_FIELD = "b2c_field", "B2C field"


#: The tracks of the B2C team.
B2C_TRACKS = (SalesTrack.B2C_ONLINE, SalesTrack.B2C_FIELD)


class Market(models.TextChoices):
    """Whose a company sheet is: the B2B team's (companies abroad) or the B2C team's (companies inside Egypt)."""

    B2B = "b2b", "B2B"
    B2C = "b2c", "B2C"


class Channel(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    MANUAL = "manual", "Manual"


class TaskStatus(models.TextChoices):
    NEW = "new", "New"
    AWAITING_LEAD = "awaiting_lead", "Awaiting team leader"
    LEAD_ACCEPTED = "lead_accepted", "Team leader accepted"
    AWAITING_TRANSLATOR = "awaiting_translator", "Awaiting translator"
    IN_PROGRESS = "in_progress", "In progress"
    UNDER_REVIEW = "under_review", "Under review"
    #: The review is done and the files are with the operation: what is left is delivering them to the client.
    REVIEWED = "reviewed", "Awaiting delivery to the client"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"


#: Statuses that mean the task is still occupying the people working on it.
ACTIVE_TASK_STATUSES = (
    TaskStatus.AWAITING_LEAD,
    TaskStatus.LEAD_ACCEPTED,
    TaskStatus.AWAITING_TRANSLATOR,
    TaskStatus.IN_PROGRESS,
    TaskStatus.UNDER_REVIEW,
    TaskStatus.REVIEWED,
)

#: The statuses in which a translator is still the one holding the task. Once the files are handed in the work is with the
#: leader and the operation, so the translator is free for the next one; a send-back returns it to IN_PROGRESS and busy again.
TRANSLATOR_HOLDING_STATUSES = (
    TaskStatus.AWAITING_LEAD,
    TaskStatus.LEAD_ACCEPTED,
    TaskStatus.AWAITING_TRANSLATOR,
    TaskStatus.IN_PROGRESS,
)


class AssignmentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    EXPIRED = "expired", "Expired"
    CANCELLED = "cancelled", "Cancelled"


class Priority(models.TextChoices):
    LOW = "low", "Low"
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"
    URGENT = "urgent", "Urgent"


class WordCountState(models.TextChoices):
    """Where a task's word count came from, and whether it can be trusted."""

    EMPTY = "empty", "Not counted yet"
    #: Read from the files and cross-checked - it may go straight to payroll.
    AUTO = "auto", "Counted from the files"
    #: Counted, but the two sides disagree or only one could be read.
    REVIEW = "review", "Needs a human to confirm"
    #: Nothing readable - a PDF or a scan. Somebody has to type it.
    MANUAL_NEEDED = "manual_needed", "Must be entered by hand"
    CONFIRMED = "confirmed", "Confirmed by a person"


class RoomKind(models.TextChoices):
    OPS_LEAD = "ops_lead", "Operation + Team leader"
    GROUP = "group", "Operation + Team leader + Translator"
    #: Two employees, one to one. No client anywhere near it, so nothing here
    #: is ever relayed; ``pair_key`` is what keeps a pair to a single room.
    STAFF = "staff", "Two employees, one to one"
    #: A work group somebody opened by hand, with a name and the people they
    #: picked. Not bound to a task and never relayed - the internal room a
    #: team leader opens for a translator lives here.
    TEAM = "team", "Internal work group"
    #: The team on one side, the client's WhatsApp on the other. Eagle relays
    #: between them, so the team gets a group chat without the client ever
    #: leaving WhatsApp — and without anyone's phone number being exposed.
    CLIENT = "client", "Team + Client (relayed to WhatsApp)"


class EmploymentType(models.TextChoices):
    FULL_TIME = "full_time", "Full time"
    PART_TIME = "part_time", "Part time"
    FREELANCE = "freelance", "Freelancer / contractor"


class TranslatorLevel(models.TextChoices):
    """A translator's ladder: trainee, then up through the four grades as the owner promotes them.

    The grades are names and nothing more: no pay or rule reads them, the owner works each person's accounts by hand. The first
    rung is the exception: a trainee has no accounts (``User.is_trainee``) until they are promoted off it.
    """

    TRAINEE = "trainee", "Trainee"
    JUNIOR = "junior", "Junior Translator"
    TRANSLATOR = "translator", "Translator"
    SENIOR = "senior", "Senior Translator"
    EXPERT = "expert", "Expert Translator"


class WorkMode(models.TextChoices):
    OFFICE = "office", "From the office"
    REMOTE = "remote", "Remote"
    HYBRID = "hybrid", "Hybrid"


#: A *day* is worked either at a desk or away from one. "Hybrid" describes the
#: contract, never a single day - which is why the roster carries the day's
#: mode and the profile only carries the default.
DAY_WORK_MODES = (
    (WorkMode.OFFICE, "From the office"),
    (WorkMode.REMOTE, "Remote"),
)


class ScheduleKind(models.TextChoices):
    FIXED = "fixed", "Fixed shift"
    FLEXIBLE = "flexible", "Flexible shift"
    CUSTOM = "custom", "Custom schedule"


class PunchKind(models.TextChoices):
    CHECK_IN = "check_in", "Check in"
    CHECK_OUT = "check_out", "Check out"
    BREAK_START = "break_start", "Break start"
    BREAK_END = "break_end", "Break end"
    #: Pressed after the shift ends by somebody staying on. Only time after
    #: this punch is overtime - staying late without pressing it is not.
    EXTRA_START = "extra_start", "Extra time start"


class OffSitePolicy(models.TextChoices):
    """What happens when a punch fails a check it was supposed to pass."""

    REVIEW = "review", "Record it and flag it for review"
    REJECT = "reject", "Refuse the punch"


# ---------------------------------------------------------------------------
# HR / recruitment choices
# ---------------------------------------------------------------------------

class EmploymentStatus(models.TextChoices):
    PROBATION = "probation", "On probation"
    ACTIVE = "active", "Confirmed"
    NOTICE = "notice", "Serving notice"
    LEFT = "left", "Left the company"


class VacancyStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    OPEN = "open", "Open"
    CLOSED = "closed", "Closed"


class CandidateStatus(models.TextChoices):
    """Section 13, in order. ``REJECTED`` can happen from any of them."""

    NEW = "new", "New"
    SCREENING = "screening", "HR screening"
    INTERVIEW = "interview", "Interview"
    TEST = "test", "Test"
    FINAL_REVIEW = "final_review", "Final review"
    OWNER_APPROVAL = "owner_approval", "Waiting for the owner"
    APPROVED = "approved", "Approved"
    HIRED = "hired", "Hired"
    REJECTED = "rejected", "Rejected"


#: Stages before a person has agreed to work here. Everything the system says
#: to a candidate in one of these is anonymous unless HR has said otherwise.
EARLY_CANDIDATE_STAGES = (
    CandidateStatus.NEW,
    CandidateStatus.SCREENING,
    CandidateStatus.INTERVIEW,
    CandidateStatus.TEST,
)


class CandidateSource(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    WEBSITE = "website", "Website"
    LINKEDIN = "linkedin", "LinkedIn"
    ADVERT = "advert", "Job advertisement"
    REFERRAL = "referral", "Referral"
    OTHER = "other", "Other"


class QuestionKind(models.TextChoices):
    TEXT = "text", "Text"
    CHOICE = "choice", "Multiple choice (one)"
    MULTI = "multi", "Multiple select"
    YES_NO = "yes_no", "Yes / No"
    NUMBER = "number", "Number"
    DATE = "date", "Date"
    FILE = "file", "File upload"
    DROPDOWN = "dropdown", "Dropdown"


#: Kinds the candidate answers by picking from a list the bot prints.
CHOICE_KINDS = (QuestionKind.CHOICE, QuestionKind.MULTI, QuestionKind.DROPDOWN)


class AnswerTarget(models.TextChoices):
    """Which profile field an answer fills in, if any.

    Without this the bot would need to know that "What is your name?" is the
    name question, which is exactly the hard-coding section 11 rules out. HR
    tags the question instead, and any wording works.
    """

    NONE = "", "Just an answer"
    FULL_NAME = "full_name", "Candidate name"
    EMAIL = "email", "E-mail"
    EXPERIENCE = "experience_years", "Years of experience"
    LANGUAGES = "languages", "Languages"
    SKILLS = "skills", "Skills"
    EXPECTED_SALARY = "expected_salary", "Expected salary"
    CV = "cv", "CV"


class InterviewKind(models.TextChoices):
    ONLINE = "online", "Online"
    OFFICE = "office", "At the office"


class ProbationStage(models.TextChoices):
    DAY_30 = "day_30", "30-day review"
    DAY_60 = "day_60", "60-day review"
    FINAL = "final", "Final probation review"


class ProbationOutcome(models.TextChoices):
    PENDING = "pending", "Not decided yet"
    CONFIRMED = "confirmed", "Confirmed"
    EXTENDED = "extended", "Probation extended"
    TERMINATED = "terminated", "Terminated"


class LeaveKind(models.TextChoices):
    ANNUAL = "annual", "Annual leave"
    EMERGENCY = "emergency", "Emergency leave"
    PERMISSION = "permission", "Permission (hours)"
    UNPAID = "unpaid", "Unpaid leave"
    OTHER = "other", "Other"


#: Which attendance status each kind writes onto the days it covers. A leave
#: nobody records as a day is a leave the payroll cannot see, so approving one
#: writes real `WorkDay` rows - that is the whole point of the integration.
LEAVE_DAY_STATUS = {
    LeaveKind.ANNUAL: "leave",
    LeaveKind.EMERGENCY: "leave",
    LeaveKind.UNPAID: "excused",
    LeaveKind.OTHER: "excused",
}


class LeaveStatus(models.TextChoices):
    PENDING = "pending", "Waiting"
    MANAGER_OK = "manager_ok", "Manager approved, waiting for HR"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Withdrawn"


class ComplaintSeverity(models.TextChoices):
    LOW = "low", "Minor"
    MEDIUM = "medium", "Needs attention"
    HIGH = "high", "Serious"


class SessionState(models.TextChoices):
    PICKING = "picking", "Choosing a vacancy"
    ASKING = "asking", "Answering the questions"
    DONE = "done", "Handed to HR"
    ABANDONED = "abandoned", "Went quiet"


WEEKDAYS = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def rule_followers(queryset, prefix=""):
    """The people the company's attendance and pay rules apply to: everybody but the owner (the admin), who has neither.

    ``prefix`` is the way from the rows to the person (``"user__"`` for a person's reviews), when the queryset is not of people.
    """
    return queryset.exclude(**{f"{prefix}role": Role.ADMIN}).exclude(**{f"{prefix}is_superuser": True})


def span_minutes(start, end):
    """Minutes from ``start`` to ``end``, counting midnight as a crossing.

    A shift that ends at or before it starts - 17:00 to 01:00 - is one shift
    running into the next day, so it is 480 minutes and not a negative number.
    This single line is why the overnight shift works everywhere downstream.
    """
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return minutes if minutes > 0 else minutes + 24 * 60


def next_code(model, field, prefix, width=4):
    """Return the next sequential human code, e.g. ``CL-0007``."""
    last = model.objects.order_by("-id").values_list(field, flat=True).first()
    number = 0
    if last:
        tail = str(last).rsplit("-", 1)[-1]
        if tail.isdigit():
            number = int(tail)
    candidate = number + 1
    while model.objects.filter(**{field: f"{prefix}-{candidate:0{width}d}"}).exists():
        candidate += 1
    return f"{prefix}-{candidate:0{width}d}"


# Client-facing files are stored under a random name: the name the client
# gave a file ("ABC Translation - contract.pdf") must not end up in a URL.
# The name shown in the dashboard lives in ``original_name`` - see files.py.

def upload_inbound(instance, filename):
    from .files import storage_name

    return storage_name("inbound", instance, filename)


def upload_chat(instance, filename):
    from .files import storage_name

    return storage_name("chat", instance, filename)


def upload_outbound(instance, filename):
    from .files import storage_name

    return storage_name("outbound", instance, filename)


# A candidate's CV, an answer's file and a test's files are stored under a name that says nothing: the name people give
# their own files is mostly their own name. The name it came with is kept on the row (``cv_name``, ``file_name``,
# ``assignment_name``, ``submission_name``), and a name that tries to leave the folder never reaches the path at all.

def upload_cv(instance, filename):
    from .files import storage_name

    return storage_name("recruitment/cv", instance, filename)


def upload_test(instance, filename):
    from .files import storage_name

    return storage_name("recruitment/tests", instance, filename)


def upload_avatar(instance, filename):
    # A random name, always ``.jpg``: avatars.py keeps only a JPEG and the person's own file name is never used.
    from .files import storage_name

    return storage_name("avatars", instance, filename)


def upload_hr_doc(instance, filename):
    # Contracts and IDs. `media/` is git-ignored, which is where these belong.
    return f"hr/{timezone.now():%Y/%m}/{filename}"


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

class User(AbstractUser):
    """Single user model for the four Eagle roles."""

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TRANSLATOR)
    team_lead = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="team_members",
        limit_choices_to={"role": Role.TEAM_LEAD},
        help_text="Only used for translators: which team leader they report to.",
    )
    display_name_ar = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    languages = models.CharField(max_length=160, blank=True, help_text="e.g. EN, AR, FR")
    rating = models.DecimalField(max_digits=5, decimal_places=3, default=Decimal("5.000"))
    #: The month (its first day) ``rating`` belongs to. A new month starts everybody at the company maximum again and the month
    #: that ended is kept in ``RatingMonth`` (``ratings.roll``). Null until the first roll.
    rating_month = models.DateField(null=True, blank=True)
    force_offline = models.BooleanField(default=False)
    #: When the admin deleted this person from the staff (``services.delete_employee``). The row stays, switched off, so the
    #: tasks they worked keep their name (drawn in the "deleted" colour); the register leaves them out and nobody can pick them.
    deleted_at = models.DateTimeField(null=True, blank=True, help_text="Deleted from the staff: kept so their tasks keep their name.")
    last_seen = models.DateTimeField(null=True, blank=True)
    ui_lang = models.CharField(max_length=5, default="ar")
    ui_theme = models.CharField(max_length=10, default="dark")
    #: The person's own profile picture, put there and taken off by them (``avatars.py``). Shown to the staff, never to a client.
    avatar = models.FileField(upload_to=upload_avatar, blank=True, null=True)

    # -- workforce ---------------------------------------------------------
    # These three describe the contract, not any one day. The day's own shape
    # comes from the roster (`Shift`) and, when somebody moved a single day,
    # from `ScheduleOverride`.
    employment_type = models.CharField(
        max_length=12, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    work_mode = models.CharField(
        max_length=8, choices=WorkMode.choices, default=WorkMode.OFFICE,
        help_text="Hybrid means the roster decides each day.",
    )
    schedule_kind = models.CharField(
        max_length=10, choices=ScheduleKind.choices, default=ScheduleKind.FIXED
    )
    attendance_enabled = models.BooleanField(
        default=True, help_text="Turn off for somebody who does not clock in at all."
    )
    attendance_manager = models.BooleanField(
        default=False,
        help_text="May run the attendance board and correct other people's days (HR).",
    )
    #: The explicit exception the masking requirements allow: a Sales or
    #: Accounting person who needs the real company name and contacts. Off by
    #: default, granted by the admin, logged when it changes and whenever it
    #: is used. Ignored for every other role - see ``can_see_client_identity``.
    client_identity_access = models.BooleanField(
        default=False,
        help_text="Sales / Accounting only: may see the real client name and contacts.",
    )

    # -- a person's own client line (Sales 27/09/2026, the operation too 11/10/2026) ----
    #: The Phone number ID Meta gave this person's WhatsApp Business number,
    #: on the company's own business account. A client who writes to it lands
    #: in this person's chats only, and the replies leave from it.
    wa_phone_number_id = models.CharField(
        max_length=40, blank=True, db_index=True,
        help_text="Sales / Operation: Phone number ID of their own WhatsApp Business number.",
    )
    #: The number itself, as people dial it - shown, never used to send.
    wa_display_number = models.CharField(max_length=30, blank=True)
    #: The admin's own choice on the chats page: which line the client list shows (11/10/2026). "" = every line, "company" =
    #: the company's, a person's id = that person's (``lines.view_q``). The list only: a chat opened by its address is whole.
    line_view = models.CharField(max_length=20, blank=True, default="")
    #: Their address on the company mailbox (operation1@..., sales1@...). Mail
    #: sent to it is theirs; their replies go out from it. Chosen by the admin
    #: on the staff page, one address per person, one person per address.
    mail_alias = models.CharField(
        max_length=254, blank=True, db_index=True,
        help_text="Sales / Operation: the company-mailbox address this person receives.",
    )
    #: The Sales manager (10/10/2026): a Sales person who also makes the B2B company sheets, hands each one to a Sales person
    #: and reads every one of them (``b2b.py``). A mark on a Sales account, not a role of its own: everything else about the
    #: person (their line, their mail, their attendance) stays a Sales person's. Ignored for every other role.
    is_sales_manager = models.BooleanField(
        default=False,
        help_text="Sales only: makes the company sheets of their own team (B2B or B2C), gives each to a Sales person and reads all of them.",
    )
    #: The CRM manager (09/11/2026): a CRM person who also makes the CRM sheets, hands each to a CRM person and reads all of
    #: them (``crm.py``). Its own mark, not ``is_sales_manager``: the real-estate team runs nothing of the translation side's
    #: sheets, prices or commissions. Ignored for every other role.
    crm_manager = models.BooleanField(
        default=False,
        help_text="CRM only: makes the CRM sheets, gives each to a CRM person and reads all of them.",
    )
    #: B2B, B2C online or B2C field (15/10/2026): which team's sheets the person holds, and - for a manager - which team
    #: they run. Ignored for every other role.
    sales_track = models.CharField(
        max_length=12, choices=SalesTrack.choices, default=SalesTrack.B2B,
        help_text="Sales only: B2B (companies abroad), B2C online, or B2C field (visits the companies in Egypt).",
    )
    #: What the company pays this translator for 250 words, by the agreement made with them (EGP; part 5, 11/10/2026). It
    #: prices their share of a project for the project's profit (``finance.py``); payroll does not read it. Empty = not agreed:
    #: the profit of a project they worked on reads "not measured" until it is set.
    #: This Sales person's commission, in percent of a deal's value (part 3, 15/10/2026): set by the owner on the commissions
    #: page, what a deal's line starts from. Empty = the company's rate (``AppSettings.commission_rate``).
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    cost_per_250 = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Translators and team leaders: the agreed price of 250 words, in EGP. Used for project profit only.",
    )

    # -- employee profile --------------------------------------------------
    # Section 18 asks for an "Employee Profile". It is these fields on the
    # person, not a second table: splitting somebody into a User *and* an
    # Employee is how the two drift apart and how a hire ends up with two
    # identities in the same system.
    employee_code = models.CharField(max_length=20, blank=True, db_index=True)
    job_title = models.CharField(max_length=120, blank=True)
    department = models.ForeignKey(
        "Department", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="members",
    )
    joining_date = models.DateField(null=True, blank=True)
    employment_status = models.CharField(
        max_length=12, choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE, db_index=True,
    )
    probation_start = models.DateField(null=True, blank=True)
    probation_end = models.DateField(null=True, blank=True)
    #: Translators only; empty means not graded. Shown beside the name; the only rung anything reads is ``trainee`` (see
    #: ``is_trainee``). Pay is the owner's, by hand.
    translator_level = models.CharField(max_length=10, choices=TranslatorLevel.choices, blank=True, default="")
    contract = models.FileField(upload_to=upload_hr_doc, blank=True, null=True)
    #: Optional. Nobody needs one: a person without a plan is priced by the
    #: company rules exactly as before this field existed.
    salary_plan = models.ForeignKey(
        "SalaryPlan", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="members",
    )
    #: Typed by the owner by hand: a flat sum added to this person's pay every month until he changes it. No rule
    #: earns it and none takes it away (that is what the plan's bonuses are for); the month's line keeps what it was.
    incentive = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ("role", "username")

    def save(self, *args, **kwargs):
        # `createsuperuser` cannot ask for a role, so it would land on the
        # default (translator) and show up in translator assignment lists.
        if self._state.adding and self.is_superuser and self.role == Role.TRANSLATOR:
            self.role = Role.ADMIN
        # A grant never outlives the role it was given for: moved to any
        # role that may not hold it, the person loses it, whichever screen
        # (ours, Django's admin, a script) made the move.
        if self.client_identity_access and self.role not in IDENTITY_GRANTABLE_ROLES:
            self.client_identity_access = False
        # Same for a WhatsApp line: whoever stops answering clients stops receiving on it,
        # or clients would keep landing in the chats of someone who moved on.
        if self.role not in WA_LINE_ROLES:
            self.wa_phone_number_id = ""
            self.wa_display_number = ""
        if self.role != Role.SALES:
            self.is_sales_manager = False
            self.sales_track = SalesTrack.B2B
        if self.role != Role.CRM:
            self.crm_manager = False
        if not self.is_admin_role:
            self.line_view = ""
        # The price of 250 words is a translator's (a team leader translates too): nobody else is priced by the word.
        if self.role not in COST_RATE_ROLES:
            self.cost_per_250 = None
        # A grade is a translator's: whoever stops being one stops carrying it.
        if self.role != Role.TRANSLATOR:
            self.translator_level = ""
        # And the mail address, for anyone who no longer answers clients.
        if self.role not in MAIL_ALIAS_ROLES:
            self.mail_alias = ""
        # The owner has no attendance and no pay: those rules are for the people who work for the company, whichever screen (ours,
        # Django's admin, a script) made this person an admin. A bulk ``update()`` does not come through here; the migration did it once.
        if self.is_admin_role or self.role == Role.SUPPORT:
            self.attendance_enabled = False
        super().save(*args, **kwargs)

    def __str__(self):
        return self.get_full_name() or self.username

    # -- role helpers ------------------------------------------------------
    @property
    def follows_company_rules(self):
        """False for the owner and for technical support: attendance, leave, salary and the pay plans are not theirs."""
        return not (self.is_admin_role or self.role == Role.SUPPORT)

    @property
    def is_trainee(self):
        """Still in training: works and clocks in, but no payroll line, deduction or overtime claim runs on them until the owner
        promotes them to a grade. Not probation: that is a hired person under review, and paid."""
        return self.role == Role.TRANSLATOR and self.translator_level == TranslatorLevel.TRAINEE

    @property
    def is_support(self):
        return self.role == Role.SUPPORT

    @property
    def is_admin_role(self):
        return self.role == Role.ADMIN or self.is_superuser

    @property
    def is_operation(self):
        return self.role == Role.OPERATION

    @property
    def is_team_lead(self):
        return self.role == Role.TEAM_LEAD

    @property
    def is_translator(self):
        return self.role == Role.TRANSLATOR

    @property
    def is_hr(self):
        return self.role == Role.HR

    @property
    def is_reviewer(self):
        return self.role == Role.REVIEWER

    @property
    def is_accounting(self):
        return self.role == Role.ACCOUNTING

    @property
    def is_sales(self):
        return self.role == Role.SALES

    @property
    def is_crm(self):
        """The real-estate branch's sales team (``Role.CRM``), its manager included."""
        return self.role == Role.CRM

    @property
    def runs_crm(self):
        """Makes the CRM sheets, hands them over and reads all of them: the owner, and the CRM person marked as the manager."""
        return self.is_admin_role or (self.is_crm and bool(self.crm_manager))

    @property
    def works_own_line(self):
        """Talks to clients on their own WhatsApp number (and address) only, never the company's: Sales and CRM (``lines.py``)."""
        return self.is_sales or self.is_crm

    @property
    def joins_client_rooms(self):
        """May sit in a room with a client in it: whoever talks to clients, but the CRM team only ever talks to its own leads,
        one to one on its own number - never in a group of the translation side's clients."""
        return self.handles_clients and not self.is_crm

    @property
    def sees_rate_talk(self):
        """Reads a client message that names a rate (``InboundMessage.is_rate_blocked``). The rate words keep prices from the
        operation; the admin, Sales and CRM quote prices, so nothing is hidden from them, in the chats or the mail."""
        return self.is_admin_role or self.is_sales or self.is_crm

    @property
    def sales_market(self):
        """``"b2c"`` for a Sales person of the B2C team, ``"b2b"`` for anybody else: whose sheets they hold or run."""
        return Market.B2C if self.is_sales and self.sales_track in B2C_TRACKS else Market.B2B

    @property
    def is_field_sales(self):
        """A B2C Sales person who goes to the companies: their visits are proved by their location (``b2c.py``)."""
        return self.is_sales and self.sales_track == SalesTrack.B2C_FIELD

    @property
    def is_b2c_sales(self):
        """A Sales person on the B2C team, online or in the field."""
        return self.is_sales and self.sales_track in B2C_TRACKS

    @property
    def runs_b2c(self):
        """The B2C Sales manager: runs the B2C sheets and decides the field visits (the owner does too)."""
        return self.is_b2c_sales and bool(self.is_sales_manager)

    @property
    def manages_sales(self):
        """Makes the B2B sheets and reads all of them: the owner, and the Sales person the owner marked as the manager."""
        return self.is_admin_role or (self.is_sales and bool(self.is_sales_manager))

    @property
    def handles_clients(self):
        """Talks to clients from the chats and mail pages.

        Operation on the company's line, Sales and CRM on their own, the admin on
        all of them. Which conversations each one sees is ``lines.line_q``.
        """
        return self.is_admin_role or self.is_operation or self.is_sales or self.is_crm

    @property
    def can_recruit(self):
        """Run the hiring pipeline. The owner can always do everything."""
        return self.is_admin_role or self.is_hr

    @property
    def can_review_tests(self):
        """Mark a candidate's test. A team leader marks their own craft's."""
        return self.is_admin_role or self.is_reviewer or self.is_team_lead

    @property
    def can_approve_hiring(self):
        """Section 16: hiring is never automatic - this is the owner alone."""
        return self.is_admin_role

    @property
    def can_see_client_identity(self):
        """Who may see the real client name / company / phone / e-mail.

        Least privilege, secure by default: the admin and Sales always; an
        Accounting person only when the admin granted it to them by name; and
        nobody else, whatever flag is set on them. Operation runs the whole
        job on the client code - that is the point of the code.
        """
        if not self.is_active:
            return False
        # Sales sees it always (owner's decision, 27/09/2026): they are the
        # ones who talk to the companies, on their own number and address.
        if self.is_admin_role or self.is_sales:
            return True
        # CRM (09/11/2026): the leads are the ones they typed in themselves, and they reach only their own (``crm.may_open_client``).
        if self.is_crm:
            return True
        return self.role in IDENTITY_GRANTABLE_ROLES and bool(self.client_identity_access)


    @property
    def can_create_team_group(self):
        """Who may open an internal work group.

        A team leader opening one for a translator is the case this exists
        for. It reaches no client, so it is not gated by the client-group
        setting - but it is not everyone either: a translator is put into
        groups rather than making them. One place, easy to widen.
        """
        return self.is_team_lead or self.is_operation or self.is_admin_role

    @property
    def can_manage_attendance(self):
        """The HR role carries it; the flag lets anyone else be given it too."""
        return self.is_admin_role or self.is_hr or self.attendance_manager

    @property
    def is_hybrid(self):
        return self.work_mode == WorkMode.HYBRID

    @property
    def short_name(self):
        return self.get_full_name() or self.username

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @property
    def initials(self):
        source = (self.get_full_name() or self.username).split()
        return "".join(part[0] for part in source[:2]).upper() or "?"

    # -- availability ------------------------------------------------------
    def active_shifts(self):
        """Filtered in Python so ``prefetch_related('shifts')`` is honoured."""
        return [shift for shift in self.shifts.all() if shift.is_active]

    def shift_now(self):
        """Return the shift covering the current moment, if any."""
        now = timezone.localtime()
        today = now.weekday()
        yesterday = (today - 1) % 7
        for shift in self.active_shifts():
            if shift.covers(now.time(), today, yesterday):
                return shift
        return None

    #: How long after the last heartbeat someone still counts as present. The
    #: browser beats on every poll, but a background tab is throttled to about
    #: one timer a minute, so anything under two minutes would blink offline.
    PRESENCE_TIMEOUT = 130

    @property
    def seconds_since_seen(self):
        if not self.last_seen:
            return None
        return (timezone.now() - self.last_seen).total_seconds()

    @property
    def is_online(self):
        """Online means the site is open right now — nothing else.

        A shift used to be enough on its own, so someone rostered from 9 to 5
        showed as present all day whether or not they had ever opened Eagle.
        That made the whole column untrustworthy: the point of the dot is to
        say who can be given a task this minute.
        """
        if not self.is_active or self.force_offline:
            return False
        seen = self.seconds_since_seen
        return seen is not None and seen < self.PRESENCE_TIMEOUT

    @property
    def on_shift(self):
        """Rostered now — which is a different question from being present."""
        return bool(self.active_shifts()) and self.shift_now() is not None

    # -- the team leaders over a translator (15/11/2026) -------------------
    # A translator working two shifts the same day has a leader for each: ``team_lead`` is the first shift's, and a roster row
    # of the second shift names its own (``Shift.team_lead``). Ask these, never ``team_lead_id == lead.id`` alone, wherever the
    # question is "is this translator in that leader's team" (``team_q`` for a queryset).
    def lead_ids(self):
        """Every leader this person is under: the first shift's and the one each active roster row names."""
        ids = {self.team_lead_id} | {row.team_lead_id for row in self.active_shifts()}
        ids.discard(None)
        return ids

    def lead_now(self):
        """The leader of the shift this person is on right now; outside every shift (or under a leader who left) the first shift's."""
        shift = self.shift_now()
        if shift is not None and shift.team_lead_id and shift.team_lead.is_active:
            return shift.team_lead
        return self.team_lead

    @property
    def presence(self):
        return "online" if self.is_online else "offline"

    # -- workload ----------------------------------------------------------
    def active_tasks(self):
        if self.is_translator:
            return Task.objects.filter(pk__in=[task.pk for task in translator_holdings([self.pk]).get(self.pk, [])])
        qs = Task.objects.filter(status__in=ACTIVE_TASK_STATUSES)
        if self.is_team_lead:
            return qs.filter(team_lead=self)
        return qs.none()

    @property
    def active_task_count(self):
        return self.active_tasks().count()

    @property
    def is_busy(self):
        return self.active_task_count > 0

    @property
    def stars(self):
        """Rating rounded to the nearest eighth, as a float for templates."""
        return float(self.rating)

    def apply_penalty(self, task, reason_en, reason_ar, amount=None, check=None, notes=None):
        """Take stars off: the company's penalty, or ``amount`` when the reason is worth more (several accepted notes).

        ``check`` and ``notes`` say which AI check and which of its notes this penalty is for, so whoever decides it can read them."""
        settings_row = AppSettings.load()
        penalty = settings_row.penalty_value if amount is None else amount
        from . import ratings

        ratings.roll_user(self)
        old_value = Decimal(self.rating)
        new_value = max(Decimal("0.000"), old_value - penalty)
        self.rating = new_value
        self.save(update_fields=["rating"])
        # What was really taken: a person already near nought loses less than the penalty, and forgiving must give back that, no more.
        event = RatingEvent.objects.create(
            user=self, task=task, delta=new_value - old_value,
            reason_en=reason_en, reason_ar=reason_ar,
            ai_check=check, notes=list(notes or []),
        )
        # HR and the admin are shown what came off and why, and decide whether it stands (penalties.py).
        from . import penalties

        penalties.announce(event)
        return new_value


class ShiftTemplate(models.Model):
    """A named shift the company runs - editable, and never hard-coded.

    The contract's three shifts are seeded once as data. HR can change their
    hours, retire them, or add a fourth, and nothing in the code has to move.
    A template that people are rostered on cannot be deleted (``PROTECT``);
    clearing ``is_active`` takes it out of the pickers instead.
    """

    name = models.CharField(max_length=60)
    name_ar = models.CharField(max_length=60, blank=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_minutes = models.PositiveSmallIntegerField(
        default=0, help_text="Unpaid break this shift grants. 0 uses the company default."
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("sort_order", "start_time")

    def __str__(self):
        return f"{self.label} ({window12(self.start_time, self.end_time)})"

    @property
    def label(self):
        return self.name_ar or self.name

    @property
    def crosses_midnight(self):
        """17:00 -> 01:00 is one shift, not two. Everything downstream cares."""
        return self.end_time <= self.start_time

    @property
    def minutes(self):
        return span_minutes(self.start_time, self.end_time)

    #: The contract's table, as data. Seeded once; edited from the panel after.
    DEFAULTS = (
        ("Shift 1", "الشيفت 1", time(9, 0), time(17, 0)),
        ("Shift 2", "الشيفت 2", time(12, 0), time(20, 0)),
        ("Shift 3", "الشيفت 3", time(17, 0), time(1, 0)),
    )

    @classmethod
    def seed_defaults(cls):
        if cls.objects.exists():
            return
        cls.objects.bulk_create([
            cls(name=name, name_ar=name_ar, start_time=start, end_time=end, sort_order=order)
            for order, (name, name_ar, start, end) in enumerate(cls.DEFAULTS, start=1)
        ])


class Shift(models.Model):
    """One person's roster for one weekday.

    A row means "this person works that day". No row means the day is off, so
    a part-timer simply has fewer rows - nothing anywhere assumes eight hours.
    The hours come either from a shift template (so editing the template moves
    everybody on it) or from times typed on the row itself, which is what a
    custom schedule uses.
    """

    FIRST, SECOND = 1, 2
    SLOTS = ((FIRST, "First shift"), (SECOND, "Second shift"))

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="shifts")
    weekday = models.IntegerField(choices=WEEKDAYS)
    template = models.ForeignKey(
        ShiftTemplate, null=True, blank=True, on_delete=models.PROTECT, related_name="shifts"
    )
    #: Which of the person's shifts this row is: the first, or a second one worked the same day (15/11/2026). Choosing one
    #: shift on the file replaces that shift's rows and leaves the other's alone.
    slot = models.PositiveSmallIntegerField(choices=SLOTS, default=FIRST)
    #: The team leader over this shift. Blank is the person's own (``User.team_lead``, the first shift's leader).
    team_lead = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="led_shifts",
        limit_choices_to={"role": Role.TEAM_LEAD},
        help_text="Blank: the person's own team leader.",
    )
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    work_mode = models.CharField(
        max_length=8, choices=DAY_WORK_MODES, blank=True,
        help_text="Blank follows the person's own work mode.",
    )
    required_minutes = models.PositiveSmallIntegerField(
        default=0, help_text="0 means the shift's own length.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("weekday", "start_time")

    def __str__(self):
        start, end = self.start, self.end
        window = window12(start, end)
        return f"{self.user} · {self.get_weekday_display()} {window}"

    # -- resolved hours ----------------------------------------------------
    @property
    def start(self):
        return self.template.start_time if self.template_id else self.start_time

    @property
    def end(self):
        return self.template.end_time if self.template_id else self.end_time

    @property
    def label(self):
        if self.template_id:
            return self.template.label
        start, end = self.start, self.end
        return window12(start, end)

    @property
    def minutes(self):
        """What the day is *worth*, which a part-timer sets independently."""
        if self.required_minutes:
            return self.required_minutes
        start, end = self.start, self.end
        return span_minutes(start, end) if start and end else 0

    @property
    def crosses_midnight(self):
        start, end = self.start, self.end
        return bool(start and end) and end <= start

    def mode_for(self, user=None):
        """The day's work mode: the row's own, else the person's default."""
        if self.work_mode:
            return self.work_mode
        owner = user or self.user
        return WorkMode.OFFICE if owner.is_hybrid else owner.work_mode

    def covers(self, now_time, today, yesterday):
        start, end = self.start, self.end
        if not (start and end):
            return False
        if not self.crosses_midnight:
            return self.weekday == today and start <= now_time < end
        # Overnight shift: it belongs to `weekday` but spills into the next day.
        if self.weekday == today and now_time >= start:
            return True
        if self.weekday == yesterday and now_time < end:
            return True
        return False


def team_q(lead):
    """The people (translators) in ``lead``'s team: their own leader is ``lead``, or an active roster row names ``lead``.

    The queryset side of ``User.lead_ids``. A subquery, not a join, so a translator with many rows comes once.
    """
    return models.Q(team_lead=lead) | models.Q(
        pk__in=Shift.objects.filter(team_lead=lead, is_active=True).values("user_id")
    )


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

class Client(models.Model):
    code = models.CharField(max_length=20, unique=True, blank=True)
    name = models.CharField(max_length=160, blank=True)
    company = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True, db_index=True)
    email = models.EmailField(blank=True, db_index=True)
    #: The same client writing from another number or address. One per line,
    #: stored normalised (see ``save``) so a lookup can match it as text.
    #: A message from any of them lands on this client and this code.
    extra_phones = models.TextField(
        blank=True, help_text="More WhatsApp numbers for the same client, one per line.",
    )
    extra_emails = models.TextField(
        blank=True, help_text="More e-mail addresses for the same client, one per line.",
    )
    country = models.CharField(max_length=80, blank=True)
    admin_notes = models.TextField(blank=True, help_text="Visible to the admin only.")
    is_active = models.BooleanField(default=True)
    #: The admin blocked this client: what they send is dropped on arrival (nothing is stored, nobody is rung) and nothing
    #: is sent to them from a chat or the mail page. Null = not blocked. See ``services.set_client_blocked``.
    blocked_at = models.DateTimeField(null=True, blank=True)
    blocked_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("code",)

    @property
    def is_blocked(self):
        return self.blocked_at is not None

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Client, "code", "CL")
        self.extra_phones = "\n".join(self.split_phones(self.extra_phones))
        self.extra_emails = "\n".join(self.split_emails(self.extra_emails))
        super().save(*args, **kwargs)

    # -- identities ----------------------------------------------------------
    # A number is matched on its last nine digits, which is what an inbound
    # WhatsApp id and a number typed with or without "+20" / "0" share.

    PHONE_KEY_DIGITS = 9

    @classmethod
    def phone_key(cls, value):
        digits = "".join(ch for ch in (value or "") if ch.isdigit())
        return digits[-cls.PHONE_KEY_DIGITS:]

    @staticmethod
    def _lines(value):
        return [part.strip() for part in re.split(r"[\n,;]+", value or "") if part.strip()]

    @classmethod
    def split_phones(cls, value):
        """Numbers from free text, one per line/comma, spaces and dashes out."""
        seen, out = set(), []
        for raw in cls._lines(value):
            clean = ("+" if raw.startswith("+") else "") + "".join(
                ch for ch in raw if ch.isdigit()
            )
            key = cls.phone_key(clean)
            if key and key not in seen:
                seen.add(key)
                out.append(clean)
        return out

    @classmethod
    def split_emails(cls, value):
        seen, out = set(), []
        for raw in cls._lines(value):
            clean = raw.lower()
            if clean not in seen:
                seen.add(clean)
                out.append(clean)
        return out

    @property
    def all_phones(self):
        """The main number first, then the others - without repeats."""
        out, seen = [], set()
        for number in [self.phone] + self.split_phones(self.extra_phones):
            key = self.phone_key(number)
            if number and key and key not in seen:
                seen.add(key)
                out.append(number)
        return out

    @property
    def all_emails(self):
        out = []
        for address in [self.email] + self.split_emails(self.extra_emails):
            if address and address.lower() not in [a.lower() for a in out]:
                out.append(address)
        return out

    def owns_phone(self, value):
        key = self.phone_key(value)
        return bool(key) and key in {self.phone_key(p) for p in self.all_phones}

    def owns_email(self, value):
        value = (value or "").strip().lower()
        return bool(value) and value in {a.lower() for a in self.all_emails}

    @classmethod
    def find_by_phone(cls, value, exclude_pk=None):
        key = cls.phone_key(value)
        if not key:
            return None
        rows = cls.objects.all()
        if exclude_pk:
            rows = rows.exclude(pk=exclude_pk)
        found = rows.filter(phone__endswith=key).order_by("id").first()
        if found:
            return found
        # ``contains`` narrows it down; ``owns_phone`` makes sure the nine
        # digits are the end of one number and not the middle of another.
        for row in rows.filter(extra_phones__contains=key).order_by("id"):
            if row.owns_phone(value):
                return row
        return None

    @classmethod
    def find_by_email(cls, value, exclude_pk=None):
        value = (value or "").strip()
        if not value:
            return None
        rows = cls.objects.all()
        if exclude_pk:
            rows = rows.exclude(pk=exclude_pk)
        found = rows.filter(email__iexact=value).order_by("id").first()
        if found:
            return found
        for row in rows.filter(extra_emails__icontains=value).order_by("id"):
            if row.owns_email(value):
                return row
        return None

    def reply_target(self, channel):
        """Where an answer on ``channel`` goes.

        The number or address the client last wrote from, when it is still
        one of theirs - that is the conversation they are in, and on WhatsApp
        it is the number whose 24-hour window is open. Otherwise the main one.
        """
        if channel == Channel.WHATSAPP:
            last = (
                self.messages.filter(channel=Channel.WHATSAPP)
                .order_by("-received_at", "-id").values_list("sender_identity", flat=True).first()
            )
            if last and self.owns_phone(last):
                return last
            return (self.all_phones or [""])[0]
        if channel == Channel.EMAIL:
            last = (
                self.messages.filter(channel=Channel.EMAIL)
                .order_by("-received_at", "-id").values_list("sender_identity", flat=True).first()
            )
            if last and self.owns_email(last):
                return last
            return (self.all_emails or [""])[0]
        return ""

    def __str__(self):
        return self.code

    def label_for(self, user):
        """What a given role is allowed to see as the client's identity."""
        if user is not None and getattr(user, "can_see_client_identity", False):
            return f"{self.code} · {self.name or self.company or '—'}"
        return self.code

    # -- the WhatsApp 24-hour customer-service window ------------------------
    # WhatsApp only lets a business send a free-form message within 24h of the
    # client's own last message. After that only an approved template works,
    # so the chat UI has to say plainly whether the window is still open.

    @property
    def last_inbound_at(self):
        """The client's last *WhatsApp* message — the only one that opens it.

        Counting e-mail here would have the chat say the window is open when
        Meta will refuse the send: a client who writes an e-mail has not
        touched the WhatsApp clock at all.
        """
        last = (
            self.messages.filter(channel=Channel.WHATSAPP)
            .order_by("-received_at").first()
        )
        return last.received_at if last else None

    def last_inbound_on(self, owner):
        """The client's last WhatsApp message *on one line*.

        Each number has its own 24-hour window: a client who wrote to a
        Sales person's number has not opened the company number's, and Meta
        refuses the send from the one they did not write to.
        """
        last = (
            self.messages.filter(channel=Channel.WHATSAPP, owner=owner)
            .order_by("-received_at").first()
        )
        return last.received_at if last else None

    @staticmethod
    def window_from(started):
        """``(open, minutes_left)`` for a 24-hour window that began at ``started`` (or never did)."""
        if not started:
            return False, 0
        left = int((started + timedelta(hours=24) - timezone.now()).total_seconds() // 60)
        return left > 0, max(0, left)

    def reply_window_for(self, user):
        """``(open, minutes_left)`` on the line this person answers from."""
        from . import lines

        return self.window_from(self.last_inbound_on(lines.reply_line(self, user, Channel.WHATSAPP)))

    @property
    def reply_window_ends(self):
        started = self.last_inbound_at
        return started + timedelta(hours=24) if started else None

    @property
    def reply_window_open(self):
        ends = self.reply_window_ends
        return bool(ends and ends > timezone.now())


# ---------------------------------------------------------------------------
# Inbound messages (WhatsApp / Email)
# ---------------------------------------------------------------------------

class InboundMessage(models.Model):
    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages"
    )
    channel = models.CharField(max_length=12, choices=Channel.choices, default=Channel.WHATSAPP)
    external_id = models.CharField(max_length=190, blank=True, db_index=True)
    #: Raw phone number / email address. Never rendered for non-admin roles.
    sender_identity = models.CharField(max_length=190, blank=True)
    sender_display = models.CharField(max_length=190, blank=True)
    subject = models.CharField(max_length=250, blank=True)
    body = models.TextField(blank=True)
    #: The words in Arabic, the first time somebody pressed «ترجم» on it (``translate.py``). For reading only.
    translation_ar = models.TextField(blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    #: The WhatsApp id this message replies to, when the client quoted one.
    reply_to_external = models.CharField(max_length=190, blank=True)
    #: The e-mail conversation this letter belongs to — every reply in it
    #: shares the key, and /ops/inbox/ shows one row per key (``threads.py``).
    #: Blank for WhatsApp, which is a conversation already.
    thread_key = models.CharField(max_length=32, blank=True, db_index=True)
    #: Messages that talk about rates are hidden from the operation role.
    is_rate_blocked = models.BooleanField(default=False)
    blocked_keyword = models.CharField(max_length=60, blank=True)
    claimed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="claimed_messages"
    )
    claimed_at = models.DateTimeField(null=True, blank=True)
    task = models.ForeignKey(
        "Task", null=True, blank=True, on_delete=models.SET_NULL, related_name="source_messages"
    )
    #: The Sales person whose own number or address this arrived on. Null is
    #: the company line, which the operation room works. See ``lines.py``.
    owner = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="line_messages",
    )
    #: The address on the company mailbox (an alias) a letter was sent to, lower-case. Empty for the main address, for WhatsApp,
    #: and for a letter from before 21/10/2026. The admin's mailbox can be narrowed to one address (``lines.alias_q``).
    to_alias = models.CharField(max_length=190, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-received_at",)
        indexes = [models.Index(fields=["is_rate_blocked", "-received_at"])]

    #: Not a column: the reader's own view of this letter, set by the page
    #: that is about to draw it (see ``services.mark_letters_seen``). False
    #: by default so a letter drawn from anywhere else is simply not new.
    is_unseen = False

    def __str__(self):
        return f"{self.get_channel_display()} · {self.client_code}"

    @property
    def client_code(self):
        return self.client.code if self.client_id else "UNKNOWN"


    @property
    def document_attachments(self):
        """The attachments that are files to work on, not voice notes.

        The two buttons under a letter — "received" and "convert to task" —
        both stand for work on a document the client sent, so they are drawn
        from this list rather than from every attachment. Iterating the
        prefetched ``attachments`` keeps it to the query the page already ran.
        """
        return [a for a in self.attachments.all() if not a.is_audio]

    def visible_to(self, user):
        if user.is_admin_role:
            return True
        if self.is_rate_blocked and not user.sees_rate_talk:
            return False
        # A Sales line is its owner's alone; the company line is the
        # operation's; a letter to someone's address is theirs. The same rule
        # as ``lines.line_q``, in Python.
        from . import lines

        if user.is_sales:
            return self.owner_id == user.pk
        return user.is_operation and lines.sees(user, self.owner_id, self.channel)


class MailRead(models.Model):
    """One person has opened one letter.

    Read is per person, not per mailbox. The inbox is shared - several people
    in the operation room look at the same letters - and a shared mailbox
    where a colleague's reading clears *your* badge is a mailbox where things
    go quiet: you never see it, so you never answer it.

    Separate from ``claimed_by`` on purpose. Claiming is a decision ("I am
    taking this one", and the client hears about it). Reading is only that
    your eyes were on it. The badge counts the second; the list still marks
    the first, because a letter everyone read and nobody took is exactly the
    letter that gets dropped.
    """

    message = models.ForeignKey(
        InboundMessage, on_delete=models.CASCADE, related_name="reads"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mail_reads")
    seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["message", "user"], name="uniq_mail_read"),
        ]

    def __str__(self):
        return f"{self.user.short_name} · #{self.message_id}"


class PlayableFile:
    """Shared behaviour for the two attachment models.

    Not a model: it only adds properties, so mixing it in costs no migration.
    Both sides of a conversation can carry a voice note, and both need to know
    whether the browser can play the file inline instead of offering a download.
    """

    @property
    def is_audio(self):
        from . import audio

        # getattr: ChatAttachment shares the behaviour without the columns.
        return audio.is_audio(
            getattr(self, "mime", ""), self.original_name or self.file.name
        )

    @property
    def pretty_duration(self):
        from . import audio

        seconds = getattr(self, "duration", 0)
        return audio.pretty_duration(seconds) if seconds else ""

    @property
    def pretty_size(self):
        value = float(self.size or 0)
        for unit in ("B", "KB", "MB", "GB"):
            if value < 1024 or unit == "GB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} GB"


def upload_requirement_file(instance, filename):
    from .files import storage_name

    return storage_name("requirements", instance, filename)


class ClientRequirement(PlayableFile, models.Model):
    class Kind(models.TextChoices):
        LIKE = "like", "Likes"
        DISLIKE = "dislike", "Dislikes"
        RULE = "rule", "Rule"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="requirements")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.RULE)
    #: Empty when the requirement is a file alone (27/10/2026): a style guide, a glossary, a template the client sent.
    text = models.TextField(blank=True)
    #: One file the operation or a team leader attached to the requirement. Read by whoever reads the requirement
    #: (``files._requirement_open_to``).
    file = models.FileField(upload_to=upload_requirement_file, blank=True)
    #: What the dashboard shows: the client's name, company and number replaced by their code (``files.mask_name``).
    original_name = models.CharField(max_length=250, blank=True)
    #: The name exactly as it was uploaded. The admin's download only.
    raw_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    mime = models.CharField(max_length=120, blank=True)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.client.code} · {self.get_kind_display()}"


class MessageAttachment(PlayableFile, models.Model):
    message = models.ForeignKey(
        InboundMessage, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(upload_to=upload_inbound)
    #: What the dashboard shows: the client's name, company, domain and number
    #: replaced by their code (``files.mask_name``).
    original_name = models.CharField(max_length=250, blank=True)
    #: The name exactly as the client sent it. The admin's download only.
    raw_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    #: Kept so the dashboard can decide between a player and a download link.
    mime = models.CharField(max_length=120, blank=True)
    #: True for a WhatsApp voice note (push-to-talk), false for an audio file.
    is_voice = models.BooleanField(default=False)
    duration = models.PositiveIntegerField(default=0, help_text="Seconds")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name or self.file.name


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

class Task(models.Model):
    code = models.CharField(max_length=20, unique=True, blank=True)
    title = models.CharField(max_length=200)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="tasks")
    description = models.TextField(blank=True)
    source_lang = models.CharField(max_length=40, blank=True)
    target_lang = models.CharField(max_length=40, blank=True)
    #: The job's size. Payroll reads production from here and never from
    #: anything the translator types about themselves.
    word_count = models.PositiveIntegerField(default=0)
    #: Counted out of the files by ``wordcount.recount_task``. The source is
    #: what payroll uses - the client sent it, so the person whose bonus rides
    #: on it cannot inflate it. The translated side is kept beside it because
    #: the gap between the two is the signal worth looking at.
    source_words = models.PositiveIntegerField(default=0)
    translated_words = models.PositiveIntegerField(default=0)
    source_word_method = models.CharField(max_length=16, blank=True)
    translated_word_method = models.CharField(max_length=16, blank=True)
    word_count_state = models.CharField(
        max_length=16, choices=WordCountState.choices,
        default=WordCountState.EMPTY, db_index=True,
    )
    word_count_note = models.CharField(max_length=250, blank=True)
    is_difficult = models.BooleanField(
        default=False,
        help_text="Set by the project manager - exempts the day from the production floor.",
    )
    is_secondary_language = models.BooleanField(
        default=False, help_text="The translator worked outside their main language."
    )
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    status = models.CharField(
        max_length=24, choices=TaskStatus.choices, default=TaskStatus.NEW, db_index=True
    )
    #: Where the request came in - WhatsApp or e-mail - stamped once when the
    #: task is made. Kept as a column rather than read off ``source_messages``
    #: because a message already behind one task stays with it, so a second
    #: task on the same material would otherwise have no source at all.
    #: Blank means it was typed in by hand.
    origin = models.CharField(
        max_length=12, choices=Channel.choices, blank=True, default="",
        help_text="The channel the client's request arrived on. Blank = typed by hand.",
    )

    #: The client files the operation ticked when they turned the message into
    #: this task. Empty means "everything the client sent" - which is what
    #: every task made before the picker existed means too, so no backfill.
    source_files = models.ManyToManyField(
        "MessageAttachment", blank=True, related_name="tasks",
        help_text="Client attachments chosen for this task. Empty = all of them.",
    )

    created_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="created_tasks"
    )
    team_lead = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="lead_tasks"
    )
    #: A team leader made this task himself (11/10/2026), with files from his own machine (``TaskUpload``): it is his from the start,
    #: no operation is on it, and ``created_by`` is the admin, who gets the reviewed files and delivers (``taskstart.create_for_lead``).
    opened_by_lead = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="The team leader who made this task himself. Empty for a task the operation made.",
    )
    translator = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="translator_tasks"
    )

    #: What the client was promised. The operation room's number, and the
    #: only one that is ever true about the company's word.
    deadline = models.DateTimeField(null=True, blank=True)
    deadline_warned_at = models.DateTimeField(null=True, blank=True)
    deadline_missed_notified = models.BooleanField(default=False)

    #: What the translator was told, set by the team leader when they hand
    #: the job over. Earlier than the client's, by however much review time
    #: the leader wants to keep: a job due to the client on Thursday can be
    #: due from the translator on Wednesday, and the day in between is the
    #: review. Empty means "the same as the client's".
    #:
    #: Kept as its own column rather than as a subtraction, because the two
    #: are different promises made to different people, and they need their
    #: own countdowns - see ``deadline_for``.
    translator_deadline = models.DateTimeField(null=True, blank=True)
    translator_warned_at = models.DateTimeField(null=True, blank=True)
    translator_missed_notified = models.BooleanField(default=False)

    #: The team leader's mark out of ten, set when they finish reviewing.
    #: Null means "not marked", which is not a zero - an unscored task must
    #: not drag an average down.
    review_score = models.PositiveSmallIntegerField(null=True, blank=True)
    review_note = models.CharField(max_length=250, blank=True)
    #: How many times this went back to the translator after review. The
    #: revision rate in section 20 is this, over the tasks they delivered.
    revision_count = models.PositiveSmallIntegerField(default=0)
    returned_at = models.DateTimeField(null=True, blank=True)

    lead_accepted_at = models.DateTimeField(null=True, blank=True)
    translator_accepted_at = models.DateTimeField(null=True, blank=True)
    translated_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    #: The operation saying, by hand, that they have the reviewed job. Sending
    #: files to a client is the one step nobody can take back, so it waits for
    #: a person to claim it rather than following a status change on its own.
    #: Cleared when a task goes back for revision - the handover is over.
    handover_ack_at = models.DateTimeField(null=True, blank=True)
    handover_ack_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Task, "code", "TSK", width=5)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} · {self.title}"

    # -- state helpers -----------------------------------------------------
    @property
    def is_open(self):
        return self.status in ACTIVE_TASK_STATUSES

    @property
    def is_done(self):
        return self.status in (TaskStatus.DELIVERED, TaskStatus.CANCELLED)

    @property
    def pending_assignment(self):
        return self.assignments.filter(status=AssignmentStatus.PENDING).order_by("-id").first()

    @property
    def word_count_is_settled(self):
        """True when the number may walk into payroll without being asked."""
        return self.word_count_state in (WordCountState.AUTO, WordCountState.CONFIRMED)


    @property
    def production_date(self):
        """The day this job counts towards, in local time.

        The translator's work is done when the translation lands, so that is
        the stamp payroll uses. Review and delivery can slide into the next
        day - or the next month - without moving the words with them.
        """
        stamp = self.translated_at or self.delivered_at
        return timezone.localtime(stamp).date() if stamp else None

    @property
    def translator_due(self):
        """The date the translator is working to, whoever is asking.

        Not the same question as :meth:`deadline_for` - this one is about
        the task, that one is about the reader.
        """
        return self.translator_deadline or self.deadline

    def title_for(self, user):
        """The title as ``user`` may read it. It is free words, and by default the client's own (the subject of their letter, or
        the first words of their message), so for whoever may not know the client the name and number are taken out."""
        from . import identity

        return identity.mask_client(self.title, self.client if self.client_id else None, user)

    def deadline_for(self, user):
        """The deadline that governs this person.

        A translator is shown theirs and only theirs. The leader shortens
        it in order to keep review time, and that time only exists as long
        as the translator does not know it is there - tell them the client
        has another day and the day is spent. Everyone else sees what the
        client was promised, because that is the promise they answer for.
        """
        if getattr(user, "is_translator", False):
            return self.translator_due
        return self.deadline

    def deadline_state(self, user=None, warning_minutes=None):
        """``none``/``ok``/``soon``/``late``/``done`` for this person's date.

        ``warning_minutes`` is the settings value, for a list that asks about
        many tasks and should read the setting once, not once per row.
        """
        due = self.deadline_for(user) if user is not None else self.deadline
        if not due:
            return "none"
        if self.status in (TaskStatus.DELIVERED, TaskStatus.CANCELLED):
            return "done"
        remaining = (due - timezone.now()).total_seconds()
        if remaining < 0:
            return "late"
        if warning_minutes is None:
            warning_minutes = AppSettings.load().deadline_warning_minutes
        if remaining <= warning_minutes * 60:
            return "soon"
        return "ok"


    # -- the translators on it ----------------------------------------------
    #
    # A task is usually one translator's, but a big one can be split: the team leader hands each translator a part of it
    # (an ``Assignment`` that carries the pages, the words and the language pair). ``translator`` stays the first of them, so
    # every place that only wants to say "who has this" keeps working; the places that decide who may open it, who is paid
    # and who is told ask these instead.
    def live_hand_offs(self):
        """Every translator hand-off of this task that is alive (offered and not answered, or taken), whoever the task names."""
        return self.assignments.filter(
            target_role=Role.TRANSLATOR, status__in=(AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED),
        ).select_related("assignee").order_by("id")

    def translator_parts(self, accepted_only=False):
        """The translator hand-offs of this task that are still alive: offered and not answered, or taken. Oldest first.

        If the task's translator was set by hand to somebody who was never handed it (the admin changed it in the site's admin), the
        hand-offs are old news and there are none: the translator it names is the only one. (A translator whose own hand-off was
        turned down or cancelled is not that: they were handed it, and the rest still stand.)
        """
        live = self.live_hand_offs()
        # A task that is back with the leader (or never left the operation) has no translators, whatever rows are left from before.
        if self.status in (TaskStatus.NEW, TaskStatus.AWAITING_LEAD, TaskStatus.LEAD_ACCEPTED):
            return live.none()
        if self.translator_id and not self.assignments.filter(target_role=Role.TRANSLATOR, assignee_id=self.translator_id).exists():
            return live.none()
        return live.filter(status=AssignmentStatus.ACCEPTED) if accepted_only else live

    def part_of(self, user, accepted_only=True):
        """The hand-off ``user`` holds on this task as a translator, or ``None``."""
        if user is None or not user.pk:
            return None
        return self.translator_parts(accepted_only).filter(assignee=user).first()

    def translator_ids(self):
        """Everyone working on it as a translator (offered or taken), the primary one included even when no hand-off row says so."""
        ids = {self.translator_id} if self.translator_id else set()
        ids.update(self.translator_parts().values_list("assignee_id", flat=True))
        return ids

    def translator_users(self, still_working=False):
        """Everyone translating it, the primary translator first. ``still_working`` leaves out those who handed their share in."""
        ids = self.translator_ids()
        if still_working:
            ids -= set(
                self.translator_parts(accepted_only=True).filter(done_at__isnull=False).values_list("assignee_id", flat=True)
            )
        people = list(User.objects.filter(pk__in=ids).order_by("id"))
        people.sort(key=lambda person: person.pk != self.translator_id)
        return people

    def has_translator(self, user):
        """Is this person one of the translators on the task (the one it was handed to, or one of the several)?"""
        if user is None or not user.pk:
            return False
        if self.translator_id == user.pk:
            return True
        return self.translator_parts().filter(assignee=user).exists()

    def is_working(self, user):
        """May this person hand work in: they took a share of it - or it was theirs before shares existed.

        A share that was offered and not answered is not work yet: ``has_translator`` is true of it (they may read what they
        are being asked to take), this is not.
        """
        if self.part_of(user) is not None:
            return True
        if user is None or self.translator_id != user.pk:
            return False
        return not self.assignments.filter(
            target_role=Role.TRANSLATOR, assignee=user, status=AssignmentStatus.PENDING,
        ).exists()

    @property
    def is_split(self):
        """Is the work shared, or cut to pages: more than one translator is on it, or a hand-off of it named pages.

        A share that was turned down or timed out still counts when it named pages - what its translator did not do is missing from
        the files, and a check or a mark that reads "the translator's file" against the whole source would judge the wrong thing.
        """
        if self.assignments.filter(target_role=Role.TRANSLATOR, page_from__isnull=False).exclude(
            status=AssignmentStatus.CANCELLED
        ).exists():
            return True
        return len(self.translator_ids()) > 1

    def participants(self):
        people = [self.created_by, self.team_lead, *self.translator_users()]
        return [p for p in people if p is not None]


    def can_view(self, user):
        if user.is_admin_role or user.is_operation:
            return True
        if user.is_team_lead:
            return self.team_lead_id == user.id
        if user.is_translator:
            return self.has_translator(user)
        return False

    def can_watch(self, user):
        """May this person look at the task's page without being on it: technical support, which only reads who has it and where it is.

        Not ``can_view``: that one opens the task's files and its rooms, and support is not given those.
        """
        return getattr(user, "is_support", False)


def upload_task_file(instance, filename):
    from .files import storage_name

    return storage_name("tasks", instance, filename)


class TaskUpload(PlayableFile, models.Model):
    """A file of the job a team leader uploaded himself when he made the task (11/10/2026): the source to translate.

    The task's own, not a client's message: it is listed with the client's files (``services.task_source_files``), reaches the
    translator the same way (``services.share_source_files``) and opens to whoever may open the task (``files.may_open``).
    """

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="lead_files")
    file = models.FileField(upload_to=upload_task_file)
    #: What the dashboard shows: the client's name, company and number replaced by their code (``files.mask_name``).
    original_name = models.CharField(max_length=250, blank=True)
    #: The name exactly as it was uploaded. The admin's download only.
    raw_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    mime = models.CharField(max_length=120, blank=True)
    uploaded_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return self.original_name or self.file.name


class ExtensionRequest(models.Model):
    """A translator asking their team leader for more time on one task.

    Only the leader can say yes, and a yes moves the translator's own
    deadline by the time asked for - never past what the client was
    promised (``services.deadline_problem``). One open request per task at a
    time, so the leader answers a question instead of a pile of them.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"

    task = models.ForeignKey(
        "Task", on_delete=models.CASCADE, related_name="extension_requests"
    )
    requested_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="extension_requests"
    )
    minutes = models.PositiveIntegerField()
    reason = models.CharField(max_length=300, blank=True)
    #: The translator's deadline when they asked - what "more" was added to.
    due_before = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    decided_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.task_id} +{self.minutes}m ({self.status})"

    @property
    def pretty_length(self):
        hours, minutes = divmod(self.minutes, 60)
        days, hours = divmod(hours, 24)
        parts = []
        if days:
            parts.append(f"{days} يوم")
        if hours:
            parts.append(f"{hours} ساعة")
        if minutes:
            parts.append(f"{minutes} دقيقة")
        return " و ".join(parts) or "0"


class Assignment(models.Model):
    """A hand-off that must be confirmed inside the response window."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="assignments")
    assignee = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assignments")
    assigned_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="given_assignments"
    )
    target_role = models.CharField(max_length=20, choices=Role.choices)
    status = models.CharField(
        max_length=12, choices=AssignmentStatus.choices, default=AssignmentStatus.PENDING
    )
    assigned_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    responded_at = models.DateTimeField(null=True, blank=True)
    penalty_applied = models.BooleanField(default=False)
    note = models.CharField(max_length=250, blank=True)
    #: Why it was refused. Required when a person declines, and written by the
    #: sweep when the window runs out - a sender who only learns "refused"
    #: cannot decide what to do next, which is the whole point of asking.
    reason = models.CharField(max_length=250, blank=True)
    #: When the assignee opened the files. Looking is not accepting: the two
    #: are recorded separately on purpose, so "they saw it and said nothing"
    #: is a fact rather than a guess.
    opened_at = models.DateTimeField(null=True, blank=True)
    #: The one-to-one chat this hand-off was posted into, so the files and the
    #: decision live in the same conversation the two of them already use.
    room = models.ForeignKey(
        "ChatRoom", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assignments",
    )

    # -- what a translator is given (07/10/2026) --------------------------------------------------------------
    #
    # What each translator was given: the language pair (copied from the task, which the operation says - 08/10/2026), which pages
    # when the task is split between several of them (the team leader says), and how many words (the leader writes them while he
    # reviews, 08/10/2026). The translator does not type any of it: the words are what the month's production is counted from.
    # Empty on a team leader's hand-off and on the ones made before this existed (those are read as the whole task).
    source_lang = models.CharField(max_length=40, blank=True)
    target_lang = models.CharField(max_length=40, blank=True)
    words = models.PositiveIntegerField(default=0, help_text="Words the leader gave this translator. 0 = not said.")
    page_from = models.PositiveIntegerField(null=True, blank=True)
    page_to = models.PositiveIntegerField(null=True, blank=True)
    #: When this translator handed their part in. A task with one translator goes to review at that moment; one with
    #: several goes when the last of them has. Production is counted on this day, not on the task's.
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-assigned_at",)
        indexes = [models.Index(fields=["status", "expires_at"])]

    def save(self, *args, **kwargs):
        if not self.expires_at:
            window = AppSettings.load().response_window_seconds
            self.expires_at = (self.assigned_at or timezone.now()) + timedelta(seconds=window)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.task.code} → {self.assignee} ({self.status})"

    @property
    def seconds_left(self):
        return max(0, int((self.expires_at - timezone.now()).total_seconds()))

    @property
    def is_expired(self):
        return self.status == AssignmentStatus.PENDING and timezone.now() >= self.expires_at

    @property
    def has_part(self):
        """Did the leader say what this hand-off covers (languages, pages or words)?"""
        return bool(self.source_lang or self.target_lang or self.words or self.page_from)

    @property
    def pages_text(self):
        if self.page_from is None:
            return ""
        if self.page_to is None or self.page_to == self.page_from:
            return str(self.page_from)
        return f"{self.page_from}-{self.page_to}"


def translator_q(user):
    """The tasks ``user`` is on as a translator: the one it was handed to, or one of the several it was split between.

    A hand-off turned down, timed out or taken back is not on it any more. It is a subquery, not a join, so a task with several
    hand-offs still comes once and the database keeps its indexes. This is the list's question and ``Task.can_view`` is the door's:
    they agree except for a task whose translator was changed by hand in the site's admin, which a list can still show to the people it
    was handed to (the door stays shut).
    """
    mine = Assignment.objects.filter(
        assignee=user, target_role=Role.TRANSLATOR, status__in=(AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED),
    ).values("task_id")
    return models.Q(translator=user) | models.Q(pk__in=mine)


def translator_holdings(user_ids):
    """``{translator id: [task, ...]}`` - the tasks each of them is holding now (``TRANSLATOR_HOLDING_STATUSES``).

    A task they were offered or took counts. One where they have already handed their own part in does not, even though
    the task is still being worked by the others: they are free for the next one.
    """
    ids = set(user_ids)
    held = {}
    seen = set()
    legacy = Task.objects.filter(status__in=TRANSLATOR_HOLDING_STATUSES, translator_id__in=ids).select_related("client")
    # A share is alive only while the task is with its translators; once it is back with the leader (or beyond), nobody holds it.
    parts = Assignment.objects.filter(
        target_role=Role.TRANSLATOR, assignee_id__in=ids,
        status__in=(AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED),
        task__status__in=(TaskStatus.AWAITING_TRANSLATOR, TaskStatus.IN_PROGRESS),
    ).select_related("task", "task__client")
    finished = {(a.task_id, a.assignee_id) for a in parts if a.done_at is not None}
    for task in legacy:
        if (task.pk, task.translator_id) in finished:
            continue
        seen.add((task.pk, task.translator_id))
        held.setdefault(task.translator_id, []).append(task)
    for part in parts:
        key = (part.task_id, part.assignee_id)
        if part.done_at is not None or key in seen:
            continue
        seen.add(key)
        held.setdefault(part.assignee_id, []).append(part.task)
    for tasks in held.values():
        tasks.sort(key=lambda task: (task.deadline is None, task.deadline or timezone.now(), task.code))
    return held


class RatingEvent(models.Model):
    class Decision(models.TextChoices):
        #: Taken off the person's stars already; HR or the admin has not looked at it yet.
        PENDING = "pending", "Waiting for a decision"
        #: Looked at and applied: the stars stay off.
        CONFIRMED = "confirmed", "Applied"
        #: Looked at and let go: the stars were given back.
        FORGIVEN = "forgiven", "Forgiven"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="rating_events")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    delta = models.DecimalField(max_digits=5, decimal_places=3)
    reason_en = models.CharField(max_length=200, blank=True)
    reason_ar = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    #: The stars come off at once (assignment order reads them); what HR and the admin decide is whether that stands.
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.PENDING)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=200, blank=True)
    #: A penalty for accepted AI review notes remembers which check and which of its notes (positions in ``issues``), so the page
    #: that decides it can show them. Empty on a penalty for anything else, and on one written before this existed.
    ai_check = models.ForeignKey("AICheckResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    notes = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user} {self.delta}"


class RatingMonth(models.Model):
    """One person's stars at the end of a month that is over: the history the monthly reset (``ratings.roll``) keeps."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="rating_months")
    #: First day of the month this row closes.
    month = models.DateField()
    #: The stars they ended that month with. A penalty decided later for that month moves this, not the current stars.
    closing = models.DecimalField(max_digits=5, decimal_places=3)
    #: The stars they started it with (the company maximum then).
    opening = models.DecimalField(max_digits=5, decimal_places=3)

    class Meta:
        ordering = ("-month",)
        constraints = [models.UniqueConstraint(fields=("user", "month"), name="uniq_rating_month_user_month")]

    def __str__(self):
        return f"{self.user} {self.month:%Y-%m} {self.closing}"


# ---------------------------------------------------------------------------
# In-system chat
# ---------------------------------------------------------------------------

class ChatRoom(models.Model):
    #: Internal rooms always hang off a task. A client group can stand on its
    #: own — opened from the chats page for a client with no task in flight —
    #: so both sides are optional and at least one is always set.
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.CASCADE, related_name="rooms"
    )
    #: Who the room relays to. Mirrored from the task for task-bound rooms so
    #: every client room can be found by client in one query.
    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.CASCADE, related_name="rooms"
    )
    kind = models.CharField(max_length=12, choices=RoomKind.choices)
    #: What the group is called in the chats list. Task rooms leave it empty.
    title = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    members = models.ManyToManyField(User, related_name="chat_rooms", blank=True)
    #: Staff chats only: "<smaller id>-<larger id>". Unique, so the same two
    #: people can never end up with two conversations - whoever opens it
    #: second lands in the one that already exists. NULL everywhere else,
    #: which a unique index allows as many times as it likes.
    pair_key = models.CharField(
        max_length=32, blank=True, null=True, unique=True,
        help_text="Staff chats only: the two user ids, smallest first.",
    )
    #: Out of the lists, still readable. Archiving rather than deleting is the
    #: rule here: these rooms hold real conversations with real clients, and a
    #: row removed to tidy a list cannot be got back.
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)
        constraints = [
            # One room of each kind per task. Standalone groups have no task,
            # so the rule only applies where there is one.
            models.UniqueConstraint(
                fields=["task", "kind"], name="uniq_room_per_task_kind",
                condition=models.Q(task__isnull=False),
            )
        ]

    def __str__(self):
        return f"{self.display_title} · {self.get_kind_display()}"

    @property
    def relay_client(self):
        """The client this room talks to, whichever way it was created."""
        if self.client_id:
            return self.client
        return self.task.client if self.task_id else None


    @property
    def display_title(self):
        if self.title:
            return self.title
        if self.task_id:
            return self.task.code
        client = self.relay_client
        return client.code if client else "—"


    @property
    def is_team_group(self):
        """An internal work group: a name, some people, and no client."""
        return self.kind == RoomKind.TEAM

    @property
    def reaches_client(self):
        """True when what is typed here ends up on a client's phone.

        The banner at the top of the room is drawn from this, and so is the
        decision to relay. Anything that is not a client room stays inside.
        """
        return self.kind == RoomKind.CLIENT

    def other_member(self, viewer):
        """The person on the far side of a one-to-one staff chat."""
        if self.kind != RoomKind.STAFF or viewer is None:
            return None
        return self.members.exclude(pk=viewer.pk).first()

    def title_for(self, viewer):
        """What this room is called on one particular screen.

        A staff chat has no title of its own: it is called after whoever is
        on the other end, so the same room reads differently to each of the
        two people in it.
        """
        if self.kind == RoomKind.STAFF:
            person = self.other_member(viewer)
            return person.short_name if person else "—"
        return self.display_title

    def can_access(self, user):
        # A staff chat is the two people in it and nobody else - not even the
        # admin, who can open every other room. A private line a third person
        # reads silently is not a private line, and nothing in the product
        # asks for one. Change this only on purpose.
        if self.kind == RoomKind.STAFF:
            return self.members.filter(pk=user.pk).exists()
        # A client room is the client's own conversation: the words, the
        # number, the files. The people who talk to clients are the operation,
        # Sales and the admin, and nobody else is ever in a room with one
        # (owner's rule, 2026-10-02): a translator works from a code and never
        # meets that, and neither does a team leader, HR, accounting or a
        # reviewer. So no membership row opens it to them - not one added by
        # hand, not a stale one from before the rule. This is the one gate
        # every page, endpoint, file and live push asks, so closing it here
        # closes all of them.
        # (A superuser whose role is still "translator" is a translator here too: the role is checked on its own.)
        if self.kind == RoomKind.CLIENT and (user.is_translator or not user.joins_client_rooms):
            return False
        if user.is_admin_role:
            return True
        return self.members.filter(pk=user.pk).exists()

    def can_open(self, user):
        """Every test the chat API puts to someone before it shows them this room.

        Membership alone is not enough: a person taken off a task keeps their
        row in the members table, and a task can be closed to them while the
        row stays. ``api._room_or_404`` asks the same two questions in the same
        order; this is the one place a push asks them too, so a live ping goes
        to exactly the people who could open the room by hand.
        """
        if not user.is_active or not self.can_access(user):
            return False
        return not self.task_id or self.task.can_view(user)


class ChatMessage(models.Model):
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    #: Which task this message is work on, when it is work on one.
    #:
    #: A task used to own a room, so "which task is this file for" was the
    #: same question as "which room is it in". The work happens in the chat
    #: between two people now, and that chat outlives any one task - so the
    #: link has to be on the message itself. Null means ordinary talk.
    task = models.ForeignKey(
        "Task", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="chat_messages", db_index=True,
    )
    sender = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="chat_messages"
    )
    body = models.TextField(blank=True)
    is_system = models.BooleanField(default=False)
    system_key = models.CharField(max_length=60, blank=True)

    # -- relay bookkeeping (only used by a RoomKind.CLIENT room) -------------
    #: "" for an ordinary in-system message, else "sent" / "failed".
    relay_status = models.CharField(max_length=10, blank=True)
    relay_error = models.TextField(blank=True)
    #: Set when this row mirrors something the client sent us on WhatsApp.
    #: The files stay on the InboundMessage — nothing is copied twice.
    inbound = models.ForeignKey(
        InboundMessage, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="mirrors",
    )
    #: WhatsApp's own id for the relayed copy of this message. Kept so a reply
    #: to it can quote it on the client's phone, not only in our own UI.
    relay_wamid = models.CharField(max_length=190, blank=True)
    #: How far the relayed copy got on the client's phone, as WhatsApp reports
    #: it back: "" (sent), "delivered" or "read". Only ever moves forward -
    #: see ``services.record_whatsapp_status``.
    relay_receipt = models.CharField(max_length=10, blank=True)
    #: Passed on from another conversation ("محوّلة"), not written here.
    forwarded = models.BooleanField(default=False)
    #: When what was forwarded came from a client's conversation: whose. The
    #: text of it is the client's words, so it only travels where everyone
    #: may read a client's words - and it can never be forwarded on to a
    #: *different* client. See ``services.forward_to_chat``.
    origin_client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    #: The admin forwarded a client's words here on purpose, to a room where not everybody may read a client's words
    #: (a translator, a team leader, HR). Whoever is in the room reads them, with the client's name and contacts taken
    #: out for anybody who may not know the client (``services.words_of``). Only the admin opens words, and it is still
    #: the client's record: it goes when the client does, and is never taken back or forwarded to another client.
    words_open = models.BooleanField(default=False)
    #: The team leader uploaded this as the version he corrected (``services.upload_reviewed``): what the review sends on in the
    #: translator's place. Only that upload sets it - a file he happens to send in chat (notes, instructions) never counts as final.
    reviewed_version = models.BooleanField(default=False)
    reply_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="replies",
    )
    #: The colleagues this message @-mentions, each of whom was pinged for it
    #: (``services.mention_targets``). Only an internal room has any: what is
    #: typed in a client room is relayed word for word, so an "@name" there
    #: would name a colleague to the client.
    mentions = models.ManyToManyField(User, blank=True, related_name="mentioned_in")
    #: When the sender took it back (``services.unsend_message``). The row stays - the thread shows "this message was
    #: deleted" in its place, the way WhatsApp does - but the words, the files, the mentions and the reactions are gone.
    unsent_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return f"#{self.pk} {self.room_id}"

    @property
    def is_unsent(self):
        return self.unsent_at is not None

    @property
    def from_client(self):
        return self.inbound_id is not None

    @property
    def relay_files(self):
        """Attachments to show — the client's own when this mirrors an inbound.

        Where this is internal work on a task, the operation may have ticked
        only some of the client's files when they made it; whoever is working
        should then see exactly those. The client room is deliberately left
        alone: it is the record of what the client actually sent, and hiding
        half of it there would make the conversation lie.

        The test is the room's kind, not a particular kind of room. It used to
        read ``== GROUP`` because a task owned a group; the work moved into
        the one-to-one chats, and a rule written around the old room would
        have gone quietly false - with the client's other files travelling to
        a translator who was never meant to see them.
        """
        if not self.inbound_id:
            return self.attachments.all()

        files = self.inbound.attachments.all()
        task = self.task or (self.room.task if self.room_id else None)
        internal = self.room_id and self.room.kind != RoomKind.CLIENT
        if task and internal and task.source_files.exists():
            files = files.filter(tasks=task)
        return files


class ChatAttachment(PlayableFile, models.Model):
    message = models.ForeignKey(ChatMessage, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=upload_chat)
    original_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    #: The client this file belongs to, when it is a client's file that was
    #: forwarded in. A forward points at the same stored file rather than
    #: copying it, so this is the only thing that still knows whose it is -
    #: and that is what stops it being forwarded to another client.
    origin_client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    def __str__(self):
        return self.original_name or self.file.name


class ChatMute(models.Model):
    """One person's "mute" on one conversation: a room (a group or a colleague's chat) or a client's chat.

    Theirs alone: nobody else's list, ticks or notifications change. A muted conversation stays in the list and keeps
    its own unread number, but it makes no notification and no sound for this person, and its unread messages are
    left out of the sidebar badge and the tab numbers. A mention of this person (``ChatMessage.mentions``) still
    reaches them: it is a message to them by name. Exactly one of the two targets is set.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chat_mutes")
    room = models.ForeignKey(ChatRoom, null=True, blank=True, on_delete=models.CASCADE, related_name="mutes")
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.CASCADE, related_name="mutes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "room"], name="uniq_mute_room", condition=models.Q(room__isnull=False)),
            models.UniqueConstraint(fields=["user", "client"], name="uniq_mute_client", condition=models.Q(client__isnull=False)),
            models.CheckConstraint(
                condition=models.Q(room__isnull=False, client__isnull=True) | models.Q(room__isnull=True, client__isnull=False),
                name="mute_has_one_target",
            ),
        ]

    def __str__(self):
        return f"{self.user_id} muted {'room ' + str(self.room_id) if self.room_id else 'client ' + str(self.client_id)}"


class ChatRead(models.Model):
    """How far one person has read one conversation.

    A cursor, not a row per message: "everything up to message N" is what a
    chat means by read, and it keeps the unread count one comparison instead
    of a join against every message ever sent.

    Two kinds of conversation, so two targets and exactly one of them set:

    * ``room``   - a staff chat or a group. ``last_read_id`` is a ChatMessage id.
    * ``client`` - the 1:1 WhatsApp conversation with a client. There is no
      room behind it (the thread is built from InboundMessage rows), so
      ``last_read_id`` is an InboundMessage id.

    Per person, like ``MailRead`` and for the same reason: the operation room
    shares one client line, and a colleague opening a conversation must not
    clear *your* counter. The same rows are what "seen" is drawn from - the
    other side of a staff chat has read your message when their cursor has
    passed it.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chat_reads")
    room = models.ForeignKey(
        ChatRoom, null=True, blank=True, on_delete=models.CASCADE, related_name="reads"
    )
    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.CASCADE, related_name="chat_reads"
    )
    last_read_id = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "room"], name="uniq_chat_read_room",
                condition=models.Q(room__isnull=False),
            ),
            models.UniqueConstraint(
                fields=["user", "client"], name="uniq_chat_read_client",
                condition=models.Q(client__isnull=False),
            ),
        ]

    def __str__(self):
        target = f"room {self.room_id}" if self.room_id else f"client {self.client_id}"
        return f"{self.user_id} · {target} · {self.last_read_id}"


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

class Notification(models.Model):
    class Level(models.TextChoices):
        INFO = "info", "Info"
        SUCCESS = "success", "Success"
        WARNING = "warning", "Warning"
        DANGER = "danger", "Danger"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    title_ar = models.CharField(max_length=200)
    title_en = models.CharField(max_length=200)
    body_ar = models.CharField(max_length=1000, blank=True)
    body_en = models.CharField(max_length=1000, blank=True)
    url = models.CharField(max_length=250, blank=True)
    sound = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    #: A person who wrote it (technical support's announcement): their name, picture and role are shown beside it. Null is the
    #: system's own, which is nearly all of them.
    sender = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="The person who sent it, when a person did; empty for the system's own.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]

    def __str__(self):
        return self.title_en


# ---------------------------------------------------------------------------
# AI review
# ---------------------------------------------------------------------------

class AICheckResult(models.Model):
    class Status(models.TextChoices):
        #: Written before the model is called, so a page opened while the
        #: check is in flight says so, and a worker that dies mid-call leaves
        #: a row behind instead of silence.
        RUNNING = "running", "Running"
        CLEAN = "clean", "No issues"
        ISSUES = "issues", "Issues found"
        ERROR = "error", "Error"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="ai_checks")
    #: Null means the check ran by itself when the translator handed the job
    #: over - nobody asked for it.
    requested_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    #: Whose translation this check judged (07/10/2026). A task shared between translators is checked once for each of them, on their
    #: own files and their own share of the source, and the stars of an accepted note come off *them*. Empty on a check made before
    #: this existed, which judged the task's one translator.
    translator = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CLEAN)
    summary = models.TextField(blank=True)
    #: [{"location": "...", "issue": "...", "severity": "..."}]
    issues = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True)
    model_used = models.CharField(max_length=80, blank=True)
    #: Positions in ``issues`` of the notes the team leader accepted: each one took stars off the translator, once.
    accepted = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.task.code} · {self.status}"

    @property
    def issue_count(self):
        return len(self.issues or [])


class DocumentCheck(models.Model):
    """A review the team leader asked for straight from his own files, with no task behind it (22/10/2026).

    He gives the AI the source and the translation (one file or several of each) and reads the notes back on his own page. Only the
    names of the files are kept, never the files: they were read once, in the request, and went to the model. Nothing here belongs to a
    client or a translator, so no stars ride on it and nobody else reads it (the admin included only as the owner of the account).
    """

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        CLEAN = "clean", "No issues"
        ISSUES = "issues", "Issues found"
        ERROR = "error", "Error"

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="document_checks")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    source_lang = models.CharField(max_length=60, blank=True)
    target_lang = models.CharField(max_length=60, blank=True)
    #: What the leader asked the AI to look at in his own words, sent with the files.
    instructions = models.TextField(blank=True)
    source_names = models.JSONField(default=list, blank=True)
    target_names = models.JSONField(default=list, blank=True)
    #: Files that were not given to the model (a kind it does not read, or past one request's size).
    skipped = models.JSONField(default=list, blank=True)
    summary = models.TextField(blank=True)
    issues = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True)
    model_used = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return f"document check {self.pk} · {self.status}"

    @property
    def issue_count(self):
        return len(self.issues or [])


def upload_ai_review(instance, filename):
    from .files import storage_name

    return storage_name("aireview", instance, filename)


class AIReviewSession(models.Model):
    """One chat of a team leader with the AI about documents (``doc_review.py``, 30/10/2026).

    The page keeps as many as he opens, each with its own talk and its own files. It is his alone: the admin reads only the ones he
    started himself, and nothing in it belongs to a client, a task or a translator, so no stars ride on it.
    """

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="ai_review_sessions")
    title = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at", "-id")

    def __str__(self):
        return f"AI review {self.pk} · {self.title}"


class AIReviewMessage(models.Model):
    """One line of a review chat: the leader's words (and files), or the AI's answer.

    The answer row is written first, ``pending``, and filled by a thread: the page asks again until nothing is pending.
    """

    class Role(models.TextChoices):
        USER = "user", "Leader"
        ASSISTANT = "assistant", "AI"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DONE = "done", "Done"
        ERROR = "error", "Error"

    session = models.ForeignKey(AIReviewSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DONE)
    error_message = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return f"AI review {self.session_id} · {self.role}"


class AIReviewFile(PlayableFile, models.Model):
    """A file the leader sent with a line of a review chat. Kept, so the AI can be asked about it again later."""

    class Label(models.TextChoices):
        SOURCE = "source", "Source"
        TRANSLATION = "translation", "Translation"
        OTHER = "other", "Not said"

    message = models.ForeignKey(AIReviewMessage, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(upload_to=upload_ai_review)
    original_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    label = models.CharField(max_length=12, choices=Label.choices, default=Label.OTHER)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return f"AI review file {self.pk} · {self.original_name}"


def upload_revision(instance, filename):
    # Nothing stores a file under this any more (the corrected copy of a translation was dropped); migration 0051 names it.
    from .files import storage_name

    return storage_name("revisions", instance, filename)


def upload_ai_translation(instance, filename):
    from .files import storage_name

    return storage_name("ai", instance, filename)


class AITranslation(PlayableFile, models.Model):
    """A translation Claude made of a task's source files, asked for by the task's team leader instead of a translator (21/10/2026).

    It is a draft for the leader to review: the task goes to «under review» when it comes back, and he corrects it (or not) and
    finishes the review as with a translator's file (``ai_translate.py``). Nobody is paid for it and nobody's stars ride on it.
    """

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        ERROR = "error", "Error"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="ai_translations")
    requested_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    #: What the leader asked of the AI in his own words (the tone, the terms, what to keep in the source language), sent with the files.
    instructions = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    file = models.FileField(upload_to=upload_ai_translation, blank=True)
    original_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    #: The model stopped before the end of the source (its longest answer was not long enough): the rest is not in the file.
    cut_short = models.BooleanField(default=False)
    #: Source files the model could not be given (a kind it does not read, or too big for one request), by their shown names.
    skipped = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True)
    model_used = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.task.code} · AI · {self.status}"


def upload_ai_chat(instance, filename):
    from .files import storage_name

    return storage_name("aichat", instance, filename)


class AIChatMessage(PlayableFile, models.Model):
    """One line of the talk between a task's team leader and the AI that translated it (``ai_chat.py``, 29/10/2026).

    The leader writes (and may attach a picture, a PDF or a Word file), the AI answers from the task's files and its own translation.
    The answer row is written first, ``pending``, and filled by a thread: the page asks again until nothing is pending.
    """

    class Role(models.TextChoices):
        USER = "user", "Leader"
        ASSISTANT = "assistant", "AI"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DONE = "done", "Done"
        ERROR = "error", "Error"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="ai_chat")
    role = models.CharField(max_length=10, choices=Role.choices)
    sender = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    body = models.TextField(blank=True)
    file = models.FileField(upload_to=upload_ai_chat, blank=True)
    original_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DONE)
    error_message = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return f"{self.task.code} · AI chat · {self.role}"


class HelpQuestion(models.Model):
    """A question put to the help assistant (``helpbot.py``).

    The log does two jobs: it is what the hourly limit on the AI's answers counts, and it is what the owner reads (Django's own
    admin) to see which questions the guides could not answer - the list of what to write next.
    """

    class Source(models.TextChoices):
        AI = "ai", "AI"
        GUIDE = "guide", "Guide"
        NONE = "none", "No answer"
        #: An order the owner gave: the answer is a card to confirm (``HelpAction``).
        ACTION = "action", "Order"

    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    question = models.CharField(max_length=500)
    #: The page the person was on, as its shape (``/tasks/:code``), never the address itself.
    page = models.CharField(max_length=120, blank=True)
    source = models.CharField(max_length=8, choices=Source.choices)
    #: A call of the AI was made for this question (whatever came of it): what the hourly limit counts.
    ai_call = models.BooleanField(default=False)
    #: The guides the answer pointed to, ids separated by commas.
    guides = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "created_at"], name="helpq_user_when")]

    def __str__(self):
        return f"{self.source} · {self.question[:60]}"


class HelpAction(models.Model):
    """An order the owner gave the help assistant, from the moment it was prepared to the moment it was carried out.

    The assistant never carries anything out by itself: it prepares the order (``helpactions.prepare``), the owner sees what it
    will do in words the server wrote from the checked values, and only their confirmation runs it - once (the row is claimed
    before it runs), within ``helpactions.LIFETIME``, and through the same door a click on the page would have used. What each
    order did stays here as well as in the audit log.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for the owner"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Refused"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    #: The order's name in ``helpactions.ACTIONS`` (``shift.create``).
    name = models.CharField(max_length=40)
    #: The checked values, as the door will be given them: ids and plain words, never what the model wrote.
    params = models.JSONField(default=dict)
    #: ``{"ar": ..., "en": ...}``: what the card says it will do.
    summary = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    #: ``{"ok": bool, "ar": ..., "en": ...}`` once it ran.
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} · {self.status}"


class ClaudeUsage(models.Model):
    """One call the product made to Claude: the tokens its answer says it used, and their list price (``claude_usage.py``).

    Counts only, never a word of what was sent or answered. ``cost_usd`` is empty for a model with no price in the table.
    """

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    feature = models.CharField(max_length=20)
    model = models.CharField(max_length=80, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cache_write_tokens = models.PositiveIntegerField(default=0)
    cache_read_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.feature} · {self.model} · {self.cost_usd}"


class UsageMonth(models.Model):
    """What one host's bill came to in one month: a cell of the admin's «سجل الدفع» (``usage_history.py``).

    The running month's row is the usage panel's latest figure, written each time the panel asks the hosts. Once the month is
    over it is closed (``closed_at``) with the host's figure for the whole month. An empty ``amount_usd`` is «مش متقاس»,
    never a zero.
    """

    class State(models.TextChoices):
        OK = "ok", "Read"
        OFF = "off", "Not linked"
        ERROR = "error", "Failed"
        UNKNOWN = "unknown", "Not measured"

    #: First day of the month (the hosts' own months, in UTC).
    month = models.DateField()
    #: ``usage.HOSTS`` key: bunny, neon, render, claude, meta.
    host = models.CharField(max_length=20)
    state = models.CharField(max_length=10, choices=State.choices, default=State.UNKNOWN)
    amount_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    #: The figure when it is not in dollars (Meta bills in the account's currency): shown, never in the total.
    amount_text = models.CharField(max_length=60, blank=True)
    estimate = models.BooleanField(default=False)
    note_ar = models.CharField(max_length=120, blank=True)
    note_en = models.CharField(max_length=120, blank=True)
    #: The host's short reason, cleaned of every stored secret before it is written.
    error = models.CharField(max_length=200, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-month", "host")
        constraints = [models.UniqueConstraint(fields=("month", "host"), name="uniq_usage_month_host")]

    def __str__(self):
        return f"{self.month:%Y-%m} {self.host} {self.amount_usd}"


# ---------------------------------------------------------------------------
# Runtime settings (single row, editable from the admin panel)
# ---------------------------------------------------------------------------

class AppSettings(models.Model):
    singleton = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    ai_check_enabled = models.BooleanField(default=False)
    claude_api_key = models.CharField(max_length=250, blank=True)
    claude_model = models.CharField(max_length=80, default="claude-sonnet-4-5")
    #: The help assistant (``helpbot.py``) may ask Claude to phrase its answer. Off until the owner turns it on: what it sends is
    #: the person's question and the guides their role may read, never a client's data - but it is still a text that leaves.
    helpbot_ai_enabled = models.BooleanField(default=False)
    #: The owner alone may let the assistant carry out what they ask for (``helpactions.py``): it prepares the order, the owner
    #: confirms it, and it goes through the same doors a click would. Off until the owner turns it on, and it needs the AI above.
    helpbot_actions_enabled = models.BooleanField(default=False)
    #: «ترجم» beside a client's message in the chat (``translate.py``): the client's words go to Claude. Off until the owner
    #: turns it on, and it needs the key above.
    chat_translate_enabled = models.BooleanField(default=False)
    #: «ترجمها بالـAI» on a task the team leader holds (``ai_translate.py``): the task's source files go to Claude, the translation
    #: comes back as a Word file, and the leader reviews it instead of a translator. Off until the owner turns it on; needs the key.
    ai_translate_enabled = models.BooleanField(default=False)

    response_window_seconds = models.PositiveIntegerField(default=60)
    deadline_warning_minutes = models.PositiveIntegerField(default=15)
    penalty_value = models.DecimalField(max_digits=5, decimal_places=3, default=Decimal("0.125"))
    max_rating = models.DecimalField(max_digits=5, decimal_places=3, default=Decimal("5.000"))

    rate_keywords = models.TextField(
        default="rate,rates,rating,ratings,ريت,الريت,سعر,الاسعار",
        help_text="Comma separated. A message containing any of these is hidden from Operation.",
    )

    whatsapp_verify_token = models.CharField(max_length=120, blank=True)
    whatsapp_access_token = models.CharField(max_length=400, blank=True)
    whatsapp_phone_number_id = models.CharField(max_length=60, blank=True)
    whatsapp_app_secret = models.CharField(
        max_length=200, blank=True,
        help_text="Meta App Secret — used to verify the X-Hub-Signature-256 header.",
    )
    whatsapp_api_version = models.CharField(max_length=10, default="v23.0")
    webhook_shared_secret = models.CharField(max_length=120, blank=True)
    #: The WhatsApp Business Account the numbers are on (11/10/2026). Only the list of numbers needs it; sending never does.
    whatsapp_waba_id = models.CharField(
        max_length=40, blank=True,
        help_text="WhatsApp Business Account ID - lists the account's numbers.",
    )
    #: The two-step PIN a number is registered with (``walines.link``). Made up by the system the first time and kept, so a
    #: number can be registered again without anybody remembering it. A secret: never in an answer, never in the log.
    whatsapp_pin = models.CharField(max_length=12, blank=True)
    #: The account's numbers as Meta last listed them (JSON), so the staff page and the chats page can name them without
    #: asking Meta every time. Written by ``walines.refresh`` only.
    wa_numbers = models.TextField(blank=True, default="")

    #: The recruitment line. A second number on the same WhatsApp business
    #: account, so the same token and the same webhook serve both - what tells
    #: them apart is which phone number ID the event arrived for. Leave it
    #: blank and nothing changes: every message still goes to the client inbox.
    recruit_phone_number_id = models.CharField(
        max_length=60, blank=True,
        help_text="Phone number ID of the dedicated recruitment line.",
    )
    recruit_number_display = models.CharField(
        max_length=32, blank=True, help_text="Shown on the HR screens only."
    )

    imap_host = models.CharField(max_length=120, blank=True)
    imap_port = models.PositiveIntegerField(default=993)
    imap_user = models.CharField(max_length=190, blank=True)
    imap_password = models.CharField(max_length=250, blank=True)
    imap_folder = models.CharField(max_length=60, default="INBOX")
    #: Also read the server's Spam folder (the one it flags \Junk). Gmail files
    #: a real client's first letter there now and then; nobody looks, so the
    #: letter is lost. Off by default: a stranger's spam comes in with it.
    imap_read_spam = models.BooleanField(
        default=False,
        help_text="Also read the mailbox's Spam folder.",
    )
    # -- B2B (part 7, 11/10/2026) -------------------------------------------
    #: A company that writes to a Sales person's own number or address and is on nobody's sheet becomes a row by itself, on
    #: that person's sheet of companies that wrote first (the requirements' section 24). On: the requirements ask for it.
    b2b_auto_leads = models.BooleanField(
        default=True,
        help_text="A company that writes to a Sales person's own line and is on no sheet becomes a row by itself.",
    )
    #: The daily follow-up reminder also goes by e-mail, to the Sales person's own address on their account (never a
    #: company-mailbox address, which would come back in as a client's letter). Off by default.
    b2b_reminder_email = models.BooleanField(
        default=False,
        help_text="Also e-mail each Sales person their daily follow-up reminder (to the e-mail on their account).",
    )
    #: The most opening templates (the WhatsApp button on a sheet) one WhatsApp number sends in a day, Cairo's day. Meta
    #: restricted the account for spam on 17/10/2026 after about 500 in three days, and the review request promised 50 a
    #: day from each number. 0 = the button sends no template at all.
    b2b_whatsapp_daily_limit = models.PositiveIntegerField(
        default=50,
        help_text="Most WhatsApp opening messages one number sends in a day. 0 = none.",
    )
    # -- B2C (15/10/2026) ------------------------------------------------------------------------------------------
    #: The B2C requirements' section 5: 220 verified visits a month for each field Sales person, over 22 working days;
    #: a visit counts when the press at the company is within this many metres of it, and the phone was this sure.
    b2c_visit_target = models.PositiveIntegerField(default=220, help_text="Verified visits a month for each field Sales person.")
    b2c_work_days = models.PositiveSmallIntegerField(default=22, help_text="Working days a month the visit target is spread over.")
    b2c_visit_radius_m = models.PositiveIntegerField(default=100, help_text="How near the company the check-in must be, in metres.")
    b2c_gps_accuracy_m = models.PositiveIntegerField(default=100, help_text="A location less sure than this (metres) goes to review.")
    #: The Sales commission, in percent of a deal's value (part 3, 15/10/2026): the owner's, set on the
    #: commissions page. A person may have their own (``User.commission_rate``). Empty = no rate yet.
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    #: How far under the price list a quotation may go without an approval (part 4, the requirements' section 8): a Sales
    #: person's limit, and the Sales manager's (who approves up to it); beyond the manager's only the owner approves.
    discount_limit_sales = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10"))
    discount_limit_manager = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("20"))
    #: How far each mail folder has been read, as JSON: ``{folder: {"validity",
    #: "last"}}`` (the server's UIDVALIDITY and the highest UID handled). Mail is
    #: new when its UID is past ``last``, not when it is unread: a letter opened
    #: in Gmail first is read and was still never recorded here.
    mail_uid_state = models.TextField(blank=True, default="")

    #: Last time the mailbox was actually polled, and how it went. Without
    #: these the mail page can only say "IMAP is filled in", which is not the
    #: same thing as "mail is arriving" — the difference is the whole point.
    mail_last_fetch_at = models.DateTimeField(null=True, blank=True)
    mail_last_count = models.PositiveIntegerField(default=0)
    mail_last_error = models.CharField(max_length=300, blank=True)
    #: A letter sent to no one's address (info@ itself, or an address the
    #: admin has not given anybody): off = the operation room sees it, as
    #: before; on = the admin alone, who hands it on (owner, 29/09/2026).
    mail_unassigned_admin_only = models.BooleanField(
        default=False,
        help_text="Mail to an address nobody holds reaches the admin only.",
    )
    #: The aliases that exist on the company mailbox, one per line - what the
    #: staff page offers in its list. Once Google is connected (below) this
    #: is written by ``galiases.sync`` from Google's own list; before that,
    #: or without it, the admin types it here.
    mail_aliases = models.TextField(
        blank=True,
        help_text="One address per line: the aliases on the company mailbox.",
    )
    #: Aliases Google has that the staff page must never offer - hr@ and
    #: accounts@, which Gmail files away before the dashboard reads the inbox.
    mail_aliases_hidden = models.TextField(
        blank=True,
        help_text="Aliases on the mailbox never offered on the staff page. One per line.",
    )
    #: Reading the alias list from Google Workspace (galiases.py). An OAuth
    #: "Web application" client with the Admin SDK API enabled; the refresh
    #: token comes back from the "connect" button and is never typed.
    google_client_id = models.CharField(max_length=200, blank=True)
    google_client_secret = models.CharField(max_length=200, blank=True)
    google_refresh_token = models.CharField(max_length=500, blank=True)
    google_sync_at = models.DateTimeField(null=True, blank=True)
    google_sync_error = models.CharField(max_length=300, blank=True)
    #: The branded letter Sales people's e-mails go out in (mailbrand.py).
    sales_mail_website = models.CharField(
        max_length=190, blank=True,
        help_text="Shown under a Sales person's signature. Blank = not shown.",
    )
    sales_mail_footer = models.TextField(
        blank=True,
        help_text="The dark band under a Sales letter: hours, address. One line each.",
    )

    smtp_host = models.CharField(
        max_length=120, blank=True,
        help_text="Leave blank to derive it from the IMAP host (imap. -> smtp.).",
    )
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_user = models.CharField(max_length=190, blank=True,
                                 help_text="Blank = reuse the IMAP user.")
    smtp_password = models.CharField(max_length=250, blank=True,
                                     help_text="Blank = reuse the IMAP password.")
    smtp_from = models.CharField(max_length=190, blank=True)
    smtp_use_tls = models.BooleanField(default=True)

    #: The admin's usage panel at the foot of the menu (``usage.py``) reads the month's bill from each host with these. They are
    #: read-only uses of keys that are not read-only (Bunny and Render have no other kind), so they are secrets like the rest.
    bunny_api_key = models.CharField(max_length=250, blank=True)
    neon_api_key = models.CharField(max_length=250, blank=True)
    neon_org_id = models.CharField(max_length=80, blank=True)
    render_api_key = models.CharField(max_length=250, blank=True)

    #: Which roles may open a client group. Comma-separated role values; the
    #: admin is always allowed, so nobody can lock themselves out of it.
    group_creator_roles = models.CharField(
        max_length=120, default="admin,operation",
        help_text="Roles allowed to create a client group, comma-separated.",
    )

    #: The message simulator's switch. The simulator went on 21/10/2026; the column stays so no migration is needed.
    simulation_enabled = models.BooleanField(default=True)
    poll_ms = models.PositiveIntegerField(default=3000)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "App settings"
        verbose_name_plural = "App settings"

    def __str__(self):
        return "Eagle settings"

    def save(self, *args, **kwargs):
        self.singleton = 1
        super().save(*args, **kwargs)
        AppSettings._cached = None

    _cached = None

    @classmethod
    def load(cls):
        defaults = getattr(dj_settings, "EAGLE", {})
        obj, _ = cls.objects.get_or_create(
            singleton=1,
            defaults={
                "response_window_seconds": defaults.get("RESPONSE_WINDOW_SECONDS", 60),
                "deadline_warning_minutes": defaults.get("DEADLINE_WARNING_MINUTES", 15),
                "penalty_value": Decimal(str(defaults.get("PENALTY", "0.125"))),
                "max_rating": Decimal(str(defaults.get("MAX_RATING", "5.000"))),
                "rate_keywords": defaults.get("RATE_KEYWORDS", "rate,rating,ريت"),
                "poll_ms": defaults.get("POLL_MS", 3000),
            },
        )
        return obj

    @property
    def alias_list(self):
        """``mail_aliases`` as clean addresses, lower-case, in order, once each."""
        out = []
        for line in (self.mail_aliases or "").replace(",", "\n").splitlines():
            address = line.strip().lower()
            if address and "@" in address and address not in out:
                out.append(address)
        return out

    @property
    def hidden_alias_list(self):
        """``mail_aliases_hidden``, cleaned the same way."""
        return [
            line.strip().lower()
            for line in (self.mail_aliases_hidden or "").replace(",", "\n").splitlines()
            if "@" in line
        ]

    @property
    def keyword_list(self):
        return [k.strip().lower() for k in (self.rate_keywords or "").split(",") if k.strip()]

    @property
    def group_roles(self):
        return [r.strip() for r in (self.group_creator_roles or "").split(",") if r.strip()]

    def can_create_group(self, user):
        """A group opens a line to a real client, so this is gated by role."""
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        # The admin is always allowed: the setting lives in the admin panel and
        # locking the admin out of it would be a one-way door.
        if user.is_admin_role:
            return True
        return user.role in self.group_roles


class OutboundMessage(models.Model):
    """Anything we send back to the client — a task delivery or a chat reply."""

    class Status(models.TextChoices):
        #: Written before the files leave, so a second press (or a second person) on the same job finds a send in flight
        #: instead of sending the files again. It becomes SENT or FAILED when the send is over.
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Closed without sending"

    class Kind(models.TextChoices):
        DELIVERY = "delivery", "Task delivery"
        CHAT = "chat", "Chat reply"

    #: A chat reply belongs to a client, not to a task, so this is optional.
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.CASCADE, related_name="deliveries"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.DELIVERY)
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="deliveries")
    #: Sent from this Sales person's own number / address. Null is the
    #: company line. Pairs with ``InboundMessage.owner``.
    owner = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="line_replies",
    )
    channel = models.CharField(max_length=12, choices=Channel.choices, blank=True)
    #: The client's phone/e-mail. Only the admin ever sees it.
    to_identity = models.CharField(max_length=190, blank=True)
    body = models.TextField(blank=True)
    #: [{"name": "...", "status": "sent", "error": ""}]
    files = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SENT)
    error_message = models.TextField(blank=True)
    provider_id = models.CharField(max_length=190, blank=True)
    #: What WhatsApp last told us about this message on the client's phone:
    #: "" (sent, nothing heard yet), "delivered" or "read". The webhook's
    #: status events land here; it only ever moves forward, because Meta does
    #: not promise to deliver them in order.
    wa_receipt = models.CharField(max_length=10, blank=True)
    #: Quoting a message, WhatsApp-style: the id we replied to plus a snippet
    #: of it, so the thread can show the quote without a second lookup.
    reply_to_wamid = models.CharField(max_length=190, blank=True)
    reply_preview = models.CharField(max_length=160, blank=True)
    #: E-mail only: the subject it went out with, and the mail conversation it
    #: answers (``InboundMessage.thread_key``) — which is how a reply written on
    #: /ops/inbox/thread/ shows up inside that conversation. For e-mail,
    #: ``provider_id`` holds our Message-ID, so the client's answer to it finds
    #: its way back to the same conversation.
    subject = models.CharField(max_length=250, blank=True)
    thread_key = models.CharField(max_length=32, blank=True, db_index=True)
    #: The WhatsApp template it went out as, when it was one (the sheet's opening message): what the daily limit counts.
    template = models.CharField(max_length=60, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        source = self.task.code if self.task_id else self.get_kind_display()
        return f"{source} → {self.client.code} ({self.status})"

    @property
    def file_count(self):
        return len(self.files or [])


class OutboundAttachment(PlayableFile, models.Model):
    """A real file the operation sent to the client from the chat."""

    message = models.ForeignKey(
        OutboundMessage, on_delete=models.CASCADE, related_name="uploads"
    )
    file = models.FileField(upload_to=upload_outbound)
    original_name = models.CharField(max_length=250, blank=True)
    size = models.BigIntegerField(default=0)
    #: Stored after conversion, so this is the format the client received.
    mime = models.CharField(max_length=120, blank=True)
    is_voice = models.BooleanField(default=False)
    duration = models.PositiveIntegerField(default=0, help_text="Seconds")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name or self.file.name


class ChatReaction(models.Model):
    """One person's reaction to one message - like, love, laugh...

    One per person per message, WhatsApp-style: reacting again with the same
    one takes it back, and a different one replaces it. Exactly one of the
    three targets is set, because a conversation is drawn from three kinds of
    row: room messages, and a client's own messages and ours on the 1:1 line.

    Internal only. Nothing here is relayed to a client's WhatsApp - they are
    the team's marks on the conversation, like the ticks.
    """

    class Kind(models.TextChoices):
        LIKE = "like", "Like"
        LOVE = "love", "Love"
        LAUGH = "laugh", "Laugh"
        WOW = "wow", "Wow"
        SAD = "sad", "Sad"
        DONE = "done", "Done"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chat_reactions")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    message = models.ForeignKey(
        ChatMessage, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions"
    )
    inbound = models.ForeignKey(
        InboundMessage, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions"
    )
    outbound = models.ForeignKey(
        OutboundMessage, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "message"], name="uniq_reaction_message",
                condition=models.Q(message__isnull=False),
            ),
            models.UniqueConstraint(
                fields=["user", "inbound"], name="uniq_reaction_inbound",
                condition=models.Q(inbound__isnull=False),
            ),
            models.UniqueConstraint(
                fields=["user", "outbound"], name="uniq_reaction_outbound",
                condition=models.Q(outbound__isnull=False),
            ),
        ]

    def __str__(self):
        return f"{self.user_id} {self.kind}"


class CallSession(models.Model):
    """One call between two colleagues, placed from their staff chat.

    Browser to browser (WebRTC); this row is only the bookkeeping - who rang
    whom, whether it was answered, how long it ran - plus the mailbox the two
    browsers pass their connection details through (``CallSignal``). No audio
    or video ever touches the server.

    Staff only. A call with a client runs on WhatsApp's own calling, which
    Meta has to switch on for the number first - see claude/calls.md.
    """

    class Status(models.TextChoices):
        RINGING = "ringing", "Ringing"
        ACTIVE = "active", "Active"
        ENDED = "ended", "Ended"
        MISSED = "missed", "Missed"
        DECLINED = "declined", "Declined"

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="calls")
    caller = models.ForeignKey(User, on_delete=models.CASCADE, related_name="calls_made")
    callee = models.ForeignKey(User, on_delete=models.CASCADE, related_name="calls_received")
    video = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RINGING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-id",)

    def __str__(self):
        return f"call {self.pk} {self.caller_id}->{self.callee_id} {self.status}"

    @property
    def is_open(self):
        return self.status in (self.Status.RINGING, self.Status.ACTIVE)

    def other(self, user):
        return self.callee if user.pk == self.caller_id else self.caller


class CallSignal(models.Model):
    """One message between the two browsers setting a call up.

    An offer, an answer, or a network candidate - opaque JSON the server only
    stores and hands to the other side, oldest first.
    """

    class Kind(models.TextChoices):
        OFFER = "offer", "Offer"
        ANSWER = "answer", "Answer"
        ICE = "ice", "ICE candidate"

    call = models.ForeignKey(CallSession, on_delete=models.CASCADE, related_name="signals")
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    payload = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)


class AuditLog(models.Model):
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=160, blank=True)
    detail = models.TextField(blank=True)
    #: Where the request came from, for the entries that record access - who
    #: looked at a client's identity, who was refused a page. Blank for the
    #: entries written outside a request (a command, the worker).
    ip = models.GenericIPAddressField(null=True, blank=True)
    path = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.action} · {self.target}"


# ---------------------------------------------------------------------------
# Accounts - translator payroll
#
# The contract is turned into data, not code: every threshold, tier and money
# value below lives in `PayrollSettings` or `ProductionTier` so the admin can
# change the rules from the panel without a deploy. Nothing that costs someone
# money is applied automatically - a deduction becomes a `Violation` that a
# manager has to approve first.
# ---------------------------------------------------------------------------

class TierScale(models.TextChoices):
    PRIMARY = "primary", "Primary language"
    SECONDARY = "secondary", "Secondary language"


class DayStatus(models.TextChoices):
    PRESENT = "present", "Present"
    LEAVE = "leave", "Paid leave"
    EXCUSED = "excused", "Excused absence"
    UNEXCUSED = "unexcused", "Unexcused absence"
    WEEKLY_OFF = "weekly_off", "Weekly off"
    HOLIDAY = "holiday", "Public holiday"


#: Days the translator was expected at a desk. Everything else is either a day
#: off by design or an absence the payroll has to price.
WORKING_DAY_STATUSES = (DayStatus.PRESENT,)

#: Days that eat from the monthly leave balance.
LEAVE_STATUSES = (DayStatus.LEAVE, DayStatus.EXCUSED)


class ViolationKind(models.TextChoices):
    DISCIPLINE = "discipline", "Internal rules"
    QUALITY = "quality", "Translation error"
    LOW_OUTPUT = "low_output", "Low productivity"
    UNEXCUSED = "unexcused", "Absence without permission"
    EXTRA_LEAVE = "extra_leave", "Leave beyond the balance"
    TARGET_MISS = "target_miss", "Monthly target missed"
    MANUAL = "manual", "Manual adjustment"


class ApprovalStatus(models.TextChoices):
    PENDING = "pending", "Waiting for approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class PeriodStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"
    LOCKED = "locked", "Locked"


class PayrollSettings(models.Model):
    """Every number the payroll engine reads. One row, edited from the panel."""

    singleton = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    daily_hours = models.PositiveSmallIntegerField(default=8)

    #: A calendar month minus the four weekly days off. 26 x 3,000 = 78,000,
    #: which is exactly the monthly target below - the two numbers have to
    #: keep agreeing or the target becomes unreachable by construction.
    working_days_per_month = models.PositiveSmallIntegerField(default=26)
    monthly_leave_allowance = models.PositiveSmallIntegerField(default=4)

    daily_target_words = models.PositiveIntegerField(default=3000)
    secondary_daily_target_words = models.PositiveIntegerField(default=1500)
    monthly_target_words = models.PositiveIntegerField(default=78000)
    monthly_alert_words = models.PositiveIntegerField(
        default=75000, help_text="Below this the admin is warned for the month."
    )

    #: Deductions, in days of pay. None of them is applied without approval.
    extra_leave_penalty_days = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("1.25"),
        help_text="Per leave day beyond the monthly allowance.",
    )
    unexcused_penalty_days = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("2.00")
    )
    quality_penalty_days = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("2.00")
    )
    low_output_penalty_days = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.25")
    )
    unexcused_escalation_count = models.PositiveSmallIntegerField(
        default=3, help_text="The n-th absence without permission escalates to the owner."
    )

    #: Money values.
    target_miss_penalty = models.DecimalField(
        max_digits=9, decimal_places=2, default=Decimal("250.00")
    )
    discipline_bonus = models.DecimalField(
        max_digits=9, decimal_places=2, default=Decimal("250.00")
    )
    target_bonus = models.DecimalField(
        max_digits=9, decimal_places=2, default=Decimal("250.00")
    )

    #: How far a translation may sit from its source before the count stops
    #: being applied on its own. Arabic runs shorter than English for the same
    #: content, so a band this wide is normal; well outside it is not.
    word_count_gap_percent = models.PositiveSmallIntegerField(
        default=40,
        help_text="Above this gap between source and translation, a person confirms the count.",
    )

    #: The two bonuses are computed by the system but paid only once approved.
    bonuses_need_approval = models.BooleanField(default=True)

    # -- attendance --------------------------------------------------------
    # Section 7 of the spec is explicit that none of this may be hard-coded,
    # so every threshold below is a column HR edits from /accounts/rules/.

    #: Arrive inside the grace window and the day is simply Present. Step past
    #: it and the *whole* delay counts, not the part beyond the window - the
    #: contract's own example: 09:06 is Present, 09:14 is 14 minutes late.
    grace_minutes = models.PositiveSmallIntegerField(default=10)
    early_leave_grace_minutes = models.PositiveSmallIntegerField(default=10)

    #: Break policy. A shift template may grant its own allowance instead.
    break_minutes_allowed = models.PositiveSmallIntegerField(default=60)
    break_counts_as_work = models.BooleanField(
        default=False, help_text="Off: hours = out - in - break, which is the contract.",
    )

    #: How far from an office a punch still counts as "at the office". Phone
    #: GPS is routinely 50-100 m out, so a tight radius punishes accuracy, not
    #: absence.
    geofence_radius_m = models.PositiveIntegerField(default=200)
    off_site_policy = models.CharField(
        max_length=8, choices=OffSitePolicy.choices, default=OffSitePolicy.REVIEW
    )
    checkout_needs_location = models.BooleanField(
        default=False, help_text="Section 14: location is read at the punch, never between them.",
    )
    unknown_device_policy = models.CharField(
        max_length=8, choices=OffSitePolicy.choices, default=OffSitePolicy.REVIEW
    )
    device_check_enabled = models.BooleanField(default=True)

    #: Overtime. Priced per hour; blank rate falls back to the day's own value
    #: divided by the contractual daily hours.
    overtime_enabled = models.BooleanField(default=True)
    overtime_min_minutes = models.PositiveSmallIntegerField(
        default=30, help_text="Below this, staying a little late is not overtime.",
    )
    overtime_hourly_rate = models.DecimalField(
        max_digits=9, decimal_places=2, default=Decimal("0.00"),
        help_text="0 derives the rate from the salary: day value / daily hours.",
    )
    #: One overtime hour pays an hour and a half.
    overtime_multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("1.50"))
    overtime_needs_approval = models.BooleanField(default=True)

    #: Alerts (section 10). Minutes after the scheduled edge before the nudge.
    missing_checkin_after_minutes = models.PositiveSmallIntegerField(default=30)
    missing_checkout_after_minutes = models.PositiveSmallIntegerField(
        default=60,
        help_text="Minutes after the shift ends to check out. Past it with no check-out the day is not counted.",
    )
    #: How early the check-in screen appears on its own before a shift starts.
    checkin_prompt_before_minutes = models.PositiveSmallIntegerField(
        default=15, help_text="The check-in screen opens by itself this many minutes before the shift.",
    )
    short_hours_alert_minutes = models.PositiveSmallIntegerField(
        default=60, help_text="Missing this much of the scheduled day raises an alert.",
    )

    #: Leave (section 22). The approval chain is a setting because the owner
    #: asked for it to be: off, HR alone decides; on, the team leader has to
    #: agree first. Nobody is hard-coded into the chain.
    leave_needs_manager = models.BooleanField(
        default=False, help_text="Require the team leader's approval before HR sees a leave request.",
    )
    permission_max_minutes = models.PositiveSmallIntegerField(
        default=240, help_text="Longest single permission, in minutes.",
    )

    #: Performance (section 20). The weighted mean is taken over the indicators
    #: that actually have data, so these are ratios, not a total that must
    #: reach a hundred. Setting one to zero drops that indicator entirely.
    weight_productivity = models.PositiveSmallIntegerField(default=40)
    weight_quality = models.PositiveSmallIntegerField(default=30)
    weight_deadline = models.PositiveSmallIntegerField(default=20)
    weight_attendance = models.PositiveSmallIntegerField(default=10)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Payroll settings"
        verbose_name_plural = "Payroll settings"

    def __str__(self):
        return "Payroll rules"

    def save(self, *args, **kwargs):
        self.singleton = 1
        super().save(*args, **kwargs)
        PayrollSettings._cached = None

    _cached = None

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(singleton=1)
        if created:
            ProductionTier.seed_defaults()
            ShiftTemplate.seed_defaults()
        return obj

    def target_for(self, secondary=False):
        return self.secondary_daily_target_words if secondary else self.daily_target_words

    def break_allowance(self, shift=None):
        """A shift's own allowance wins; otherwise the company default."""
        template = getattr(shift, "template", None)
        if template is not None and template.break_minutes:
            return template.break_minutes
        return self.break_minutes_allowed

    def overtime_rate(self, day_value):
        """Price of one overtime hour for somebody on ``day_value`` a day."""
        if self.overtime_hourly_rate:
            base = Decimal(self.overtime_hourly_rate)
        else:
            hours = Decimal(self.daily_hours or 8)
            base = Decimal(day_value) / hours
        return base * Decimal(self.overtime_multiplier)


class ProductionTier(models.Model):
    """One band of the daily production bonus.

    The band is open on the left and closed on the right: a day pays this tier
    when ``min_words < words <= max_words``. That is what makes the first tier
    start *above* the daily target - hitting 3,000 exactly is the job, not a
    bonus; 3,001 upwards is the extra the contract pays for.
    """

    scale = models.CharField(max_length=12, choices=TierScale.choices, default=TierScale.PRIMARY)
    min_words = models.PositiveIntegerField(help_text="Exclusive lower edge.")
    max_words = models.PositiveIntegerField(
        null=True, blank=True, help_text="Inclusive upper edge. Blank = open ended."
    )
    bonus = models.DecimalField(max_digits=9, decimal_places=2)

    class Meta:
        ordering = ("scale", "min_words")
        unique_together = (("scale", "min_words"),)

    def __str__(self):
        ceiling = self.max_words or "+"
        return f"{self.get_scale_display()} {self.min_words}-{ceiling} = {self.bonus}"

    def covers(self, words):
        if words <= self.min_words:
            return False
        return self.max_words is None or words <= self.max_words

    DEFAULTS = {
        TierScale.PRIMARY: (
            (3000, 3800, "25"),
            (3800, 4600, "35"),
            (4600, 5900, "45"),
            (5900, None, "60"),
        ),
        TierScale.SECONDARY: (
            (1500, 2000, "25"),
            (2000, 2500, "35"),
            (2500, 3000, "45"),
            (3000, 3500, "55"),
            (3500, 4000, "65"),
            (4000, 4500, "75"),
            (4500, 5000, "85"),
            (5000, None, "95"),
        ),
    }

    @classmethod
    def seed_defaults(cls):
        """Write the contract's two tables once, if the table is empty."""
        if cls.objects.exists():
            return
        rows = []
        for scale, bands in cls.DEFAULTS.items():
            for low, high, bonus in bands:
                rows.append(cls(scale=scale, min_words=low, max_words=high, bonus=Decimal(bonus)))
        cls.objects.bulk_create(rows)

    @classmethod
    def bonus_for(cls, words, secondary=False, tiers=None):
        scale = TierScale.SECONDARY if secondary else TierScale.PRIMARY
        pool = tiers if tiers is not None else cls.objects.filter(scale=scale)
        for tier in sorted(pool, key=lambda t: t.min_words):
            if tier.scale == scale and tier.covers(words):
                return Decimal(tier.bonus)
        return Decimal("0.00")


class SalaryRecord(models.Model):
    """Salary history. Raising a salary never rewrites a month already paid."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="salary_records")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-effective_from", "-id")

    def __str__(self):
        return f"{self.user} {self.amount} from {self.effective_from}"

    @classmethod
    def amount_on(cls, user, on_date):
        """The salary in force on a date - the basis for recomputing old months."""
        row = cls.objects.filter(user=user, effective_from__lte=on_date).first()
        return Decimal(row.amount) if row else Decimal("0.00")


class WorkDay(models.Model):
    """One translator, one date: attendance plus what that day produced.

    ``words`` is never typed in by the translator. It is refreshed from the
    tasks actually delivered that day (see ``payroll.words_on``), so the
    payroll and the job log can never tell two different stories.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="work_days")
    date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=12, choices=DayStatus.choices, default=DayStatus.PRESENT, db_index=True
    )

    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    late_minutes = models.PositiveIntegerField(default=0)
    early_leave_minutes = models.PositiveIntegerField(default=0)

    # -- attendance --------------------------------------------------------
    #: Where the day was worked. Set from the roster, so a hybrid week reads
    #: office on some rows and remote on others.
    work_mode = models.CharField(max_length=8, choices=DAY_WORK_MODES, blank=True)

    #: The roster as it stood *when the day happened*, frozen onto the row.
    #: Moving somebody to a later shift next month must not turn last week
    #: into lateness, so nothing downstream ever re-reads today's roster for
    #: a past day - it reads these four fields.
    scheduled_start = models.DateTimeField(null=True, blank=True)
    scheduled_end = models.DateTimeField(null=True, blank=True)
    scheduled_minutes = models.PositiveSmallIntegerField(default=0)
    grace_minutes = models.PositiveSmallIntegerField(default=0)
    schedule_label = models.CharField(max_length=60, blank=True)

    break_minutes = models.PositiveSmallIntegerField(default=0)
    #: Check-out minus check-in minus break. Stored, because it is what the
    #: month is reported on and the punches can be corrected afterwards.
    work_minutes = models.PositiveSmallIntegerField(default=0)
    short_minutes = models.PositiveSmallIntegerField(default=0)
    overtime_minutes = models.PositiveSmallIntegerField(default=0)
    #: Hours an approved permission covers. Subtracted before the day is
    #: called short - otherwise a permission HR granted would still read as a
    #: shortfall and could price a deduction, which is how people stop
    #: trusting the whole module.
    excused_minutes = models.PositiveSmallIntegerField(default=0)

    #: When the person pressed "extra time". Overtime is counted from here to
    #: the check-out and from nowhere else.
    extra_started_at = models.DateTimeField(null=True, blank=True)
    #: The day was checked in and never checked out in time, so it does not
    #: count. Kept apart from the status so HR can see why it is an absence.
    checkout_missed = models.BooleanField(default=False)

    off_site = models.BooleanField(
        default=False, help_text="An office day punched from outside the allowed radius."
    )
    needs_review = models.BooleanField(default=False, db_index=True)
    review_reason = models.CharField(max_length=160, blank=True)
    #: True when the person punched it themselves; False when HR typed it in.
    self_recorded = models.BooleanField(default=False)

    words = models.PositiveIntegerField(default=0)
    #: True once the refresh has written this day's count from the job log. A
    #: day the admin filled in by hand stays False and the refresh leaves it
    #: alone - otherwise switching a month to job-driven counting would wipe
    #: everything recorded before the jobs carried word counts.
    words_from_jobs = models.BooleanField(default=False)
    is_secondary_language = models.BooleanField(
        default=False, help_text="Worked in a language other than their main one."
    )
    difficult_file = models.BooleanField(
        default=False, help_text="Manager marked the file difficult - exempt from the daily floor."
    )

    absence_reason = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date",)
        unique_together = (("user", "date"),)
        indexes = [models.Index(fields=["user", "date"], name="dash_workday_user_date_idx")]

    def __str__(self):
        return f"{self.user} {self.date} {self.status}"

    @property
    def is_working_day(self):
        return self.status in WORKING_DAY_STATUSES

    @property
    def worked_minutes(self):
        """Net minutes: the stored figure, or the raw span before one exists."""
        if self.work_minutes:
            return self.work_minutes
        if not (self.check_in and self.check_out):
            return 0
        span = int((self.check_out - self.check_in).total_seconds() // 60)
        return max(0, span - self.break_minutes)

    @property
    def is_open(self):
        """Checked in and not out yet - the shift is still running."""
        return (
            bool(self.check_in) and not self.check_out
            and self.status == DayStatus.PRESENT
        )

    @property
    def extra_running(self):
        return bool(self.extra_started_at) and self.is_open

    @property
    def on_break(self):
        last = self.events.filter(
            kind__in=(PunchKind.BREAK_START, PunchKind.BREAK_END)
        ).order_by("-at", "-id").first()
        return bool(last) and last.kind == PunchKind.BREAK_START

    @property
    def hours_display(self):
        return f"{self.worked_minutes // 60}:{self.worked_minutes % 60:02d}"

    @property
    def is_office_day(self):
        return self.work_mode == WorkMode.OFFICE

    @property
    def is_remote_day(self):
        return self.work_mode == WorkMode.REMOTE

    def target(self, conf=None):
        conf = conf or PayrollSettings.load()
        return conf.target_for(self.is_secondary_language)

    def is_under_target(self, conf=None):
        """A difficult file is exempt - that exemption is the manager's call."""
        if not self.is_working_day or self.difficult_file:
            return False
        return self.words < self.target(conf)

    def bonus(self, tiers=None):
        if not self.is_working_day:
            return Decimal("0.00")
        return ProductionTier.bonus_for(
            self.words, secondary=self.is_secondary_language, tiers=tiers
        )


class Violation(models.Model):
    """Anything that can cost money. Nothing here is applied until approved."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="violations")
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    date = models.DateField(db_index=True)
    kind = models.CharField(max_length=16, choices=ViolationKind.choices)
    status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING, db_index=True,
    )

    #: A deduction is priced either in days of pay or as a flat amount.
    penalty_days = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    penalty_amount = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0.00"))

    reason = models.CharField(max_length=250, blank=True)
    escalated = models.BooleanField(
        default=False, help_text="Third absence without permission - sent to the owner."
    )
    #: Set for rows the engine raised itself, so a recalculation replaces its
    #: own pending drafts instead of piling duplicates on the same day.
    auto_key = models.CharField(max_length=80, blank=True, db_index=True)

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date", "-id")
        indexes = [
            models.Index(fields=["user", "date", "status"], name="dash_viol_user_date_idx")
        ]

    def __str__(self):
        return f"{self.user} {self.get_kind_display()} {self.date} ({self.status})"

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    def approve(self, by):
        self.status = ApprovalStatus.APPROVED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])

    def reject(self, by):
        self.status = ApprovalStatus.REJECTED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])


class PayrollPeriod(models.Model):
    """One accounting month. A locked period is never recomputed."""

    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    status = models.CharField(
        max_length=10, choices=PeriodStatus.choices, default=PeriodStatus.DRAFT
    )
    note = models.CharField(max_length=250, blank=True)
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    computed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-year", "-month")
        unique_together = (("year", "month"),)

    def __str__(self):
        return f"{self.year}-{self.month:02d}"

    @property
    def label(self):
        return f"{self.year}-{self.month:02d}"

    @property
    def is_locked(self):
        return self.status == PeriodStatus.LOCKED


class PayrollLine(models.Model):
    """One translator's month, frozen. Every figure that produced ``net`` is
    stored next to it, so a payslip can be reread years later without asking
    today's settings what the rules used to be."""

    period = models.ForeignKey(PayrollPeriod, on_delete=models.CASCADE, related_name="lines")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="payroll_lines")

    base_salary = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    working_days = models.PositiveSmallIntegerField(default=0)
    day_value = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    worked_days = models.PositiveSmallIntegerField(default=0)
    leave_days = models.PositiveSmallIntegerField(default=0)
    unexcused_days = models.PositiveSmallIntegerField(default=0)
    extra_leave_days = models.PositiveSmallIntegerField(default=0)

    total_words = models.PositiveIntegerField(default=0)
    target_words = models.PositiveIntegerField(default=0)
    under_target_days = models.PositiveSmallIntegerField(default=0)

    #: The month's attendance, frozen beside the money it produced. Section 12
    #: asks for exactly these, and a payslip that stores them can be reread
    #: years later without the roster still existing.
    scheduled_days = models.PositiveSmallIntegerField(default=0)
    office_days = models.PositiveSmallIntegerField(default=0)
    remote_days = models.PositiveSmallIntegerField(default=0)
    late_days = models.PositiveSmallIntegerField(default=0)
    late_minutes = models.PositiveIntegerField(default=0)
    early_leave_minutes = models.PositiveIntegerField(default=0)
    short_minutes = models.PositiveIntegerField(default=0)
    work_minutes = models.PositiveIntegerField(default=0)
    overtime_minutes = models.PositiveIntegerField(default=0)

    #: A flat monthly addition from the person's salary plan, if they have
    #: one. Stored on the line so releasing the bonuses can rebuild `gross`
    #: without going back to today's plan for a month already run.
    allowance = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    #: The owner's manual incentive for this person (``User.incentive``) as it was when the month was run.
    incentive = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    production_bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    overtime_bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    discipline_bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    target_bonus = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    deductions = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    gross = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    net = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    #: True when the bonus was earned but is still waiting on the manager, so
    #: the screen can show "earned, not yet paid" instead of silently zero.
    discipline_bonus_earned = models.BooleanField(default=False)
    target_bonus_earned = models.BooleanField(default=False)
    bonuses_approved = models.BooleanField(default=False)
    below_alert_threshold = models.BooleanField(default=False)

    #: Day-by-day and line-by-line detail behind the totals above.
    breakdown = models.JSONField(default=dict, blank=True)

    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("user__username",)
        unique_together = (("period", "user"),)

    def __str__(self):
        return f"{self.user} {self.period.label} = {self.net}"

    @property
    def bonus_total(self):
        """The two monthly bonuses actually being paid on this line."""
        return self.discipline_bonus + self.target_bonus


    @property
    def pending_bonus(self):
        """Money the translator has earned that approval is still holding."""
        if self.bonuses_approved:
            return Decimal("0.00")
        return self.pending_bonus_for(PayrollSettings.load())

    def pending_bonus_for(self, conf):
        """``pending_bonus`` with the settings already in hand: a list of lines reads them once, not once per line."""
        if self.bonuses_approved:
            return Decimal("0.00")
        total = Decimal("0.00")
        if self.discipline_bonus_earned:
            total += conf.discipline_bonus
        if self.target_bonus_earned:
            total += conf.target_bonus
        return total


# ---------------------------------------------------------------------------
# Attendance
#
# The point of this module is to prove that somebody started and finished a
# day - not to watch them through it. Location is read at a punch and nowhere
# else; there is no continuous GPS, no camera, no screenshots. Whatever a
# person actually produced belongs to the operations side, and the two are
# deliberately kept apart (section 14 of the spec).
#
# Two rules run through everything below:
#
# * **The roster is read once, then frozen.** A day carries the shift it was
#   worked under. Changing somebody's schedule tomorrow cannot rewrite what
#   yesterday counted as late.
# * **Nothing is silently overwritten.** Punches are append-only rows; HR's
#   corrections land on the day *and* in `AttendanceEdit`, with a reason.
# ---------------------------------------------------------------------------

class OfficeLocation(models.Model):
    """A place a punch may be made from, and how close is close enough."""

    name = models.CharField(max_length=80)
    name_ar = models.CharField(max_length=80, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    radius_meters = models.PositiveIntegerField(
        default=200, help_text="Phone GPS is routinely 50-100 m out - leave room."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.label

    @property
    def label(self):
        return self.name_ar or self.name


class AuthorizedDevice(models.Model):
    """A browser somebody punches from.

    The fingerprint is a random token the browser keeps and sends back - it
    identifies the browser, and nothing about the person or the hardware. A
    token nobody has seen before arrives as ``pending``: HR either recognises
    the new phone or does not, which is what stops one colleague punching in
    for another from their own machine.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="devices")
    fingerprint = models.CharField(max_length=64, db_index=True)
    label = models.CharField(max_length=80, blank=True)
    user_agent = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING, db_index=True,
    )
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-last_seen",)
        unique_together = (("user", "fingerprint"),)

    def __str__(self):
        return f"{self.user} · {self.label or self.fingerprint[:8]} ({self.status})"

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    def approve(self, by):
        self.status = ApprovalStatus.APPROVED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])

    def reject(self, by):
        self.status = ApprovalStatus.REJECTED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])


class ScheduleOverride(models.Model):
    """One day moved, without touching the person's standing roster.

    "Ahmed works 16:00-20:00 on the 20th" is this row. Next Tuesday goes back
    to whatever the roster says, because the roster was never edited.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="schedule_overrides")
    date = models.DateField(db_index=True)
    is_day_off = models.BooleanField(default=False)
    template = models.ForeignKey(
        ShiftTemplate, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    work_mode = models.CharField(max_length=8, choices=DAY_WORK_MODES, blank=True)
    required_minutes = models.PositiveSmallIntegerField(default=0)
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date",)
        unique_together = (("user", "date"),)

    def __str__(self):
        return f"{self.user} {self.date} {'off' if self.is_day_off else self.label}"

    @property
    def start(self):
        return self.template.start_time if self.template_id else self.start_time

    @property
    def end(self):
        return self.template.end_time if self.template_id else self.end_time

    @property
    def label(self):
        if self.template_id:
            return self.template.label
        start, end = self.start, self.end
        return window12(start, end)

    @property
    def minutes(self):
        if self.required_minutes:
            return self.required_minutes
        start, end = self.start, self.end
        return span_minutes(start, end) if start and end else 0

    def mode_for(self, user=None):
        if self.work_mode:
            return self.work_mode
        owner = user or self.user
        return WorkMode.OFFICE if owner.is_hybrid else owner.work_mode


class AttendanceEvent(models.Model):
    """One punch. Append-only: rows are written, never edited.

    Everything a punch knows about where and how it happened lives here, so a
    corrected day still carries the evidence of what was originally recorded.
    """

    work_day = models.ForeignKey(
        WorkDay, null=True, blank=True, on_delete=models.CASCADE, related_name="events"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attendance_events")
    kind = models.CharField(max_length=12, choices=PunchKind.choices)
    at = models.DateTimeField(db_index=True)

    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accuracy_m = models.PositiveIntegerField(null=True, blank=True)
    distance_m = models.PositiveIntegerField(null=True, blank=True)
    office = models.ForeignKey(
        OfficeLocation, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    #: None means the punch was never location-checked (a remote day, or a
    #: policy that does not ask for it) - which is not the same as "failed".
    within_geofence = models.BooleanField(null=True, blank=True)

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=250, blank=True)
    device = models.ForeignKey(
        AuthorizedDevice, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    source = models.CharField(max_length=10, default="web")
    note = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("at", "id")
        indexes = [models.Index(fields=["user", "at"], name="dash_att_user_at_idx")]

    def __str__(self):
        return f"{self.user} {self.kind} {self.at:%Y-%m-%d %H:%M}"


class AttendanceEdit(models.Model):
    """Section 9: no attendance is changed without a trace of who and why.

    One row per field changed. There is no update or delete path anywhere in
    the app - the admin registration is read-only too.
    """

    work_day = models.ForeignKey(WorkDay, on_delete=models.CASCADE, related_name="edits")
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    field = models.CharField(max_length=40)
    old_value = models.CharField(max_length=160, blank=True)
    new_value = models.CharField(max_length=160, blank=True)
    reason = models.CharField(max_length=250)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return f"{self.work_day} · {self.field}: {self.old_value} -> {self.new_value}"


class OvertimeClaim(models.Model):
    """Extra minutes, priced, waiting for a decision.

    The mirror image of a `Violation`: the engine works out that the time was
    worked, and approval is what releases the money. Nothing reaches a payslip
    on the engine's word alone, in either direction.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="overtime_claims")
    date = models.DateField(db_index=True)
    minutes = models.PositiveIntegerField(default=0)
    hourly_rate = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0.00"))
    amount = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING, db_index=True,
    )
    reason = models.CharField(max_length=250, blank=True)
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date", "-id")
        unique_together = (("user", "date"),)

    def __str__(self):
        return f"{self.user} {self.date} +{self.minutes}m ({self.status})"

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    @property
    def hours_display(self):
        return f"{self.minutes // 60}:{self.minutes % 60:02d}"

    def approve(self, by):
        self.status = ApprovalStatus.APPROVED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])

    def reject(self, by):
        self.status = ApprovalStatus.REJECTED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_by", "approved_at"])


# ---------------------------------------------------------------------------
# HR / recruitment
#
# Three rules shape this section, and each of them is a column or a method
# here rather than a line in a manual:
#
# * **The candidate does not learn who we are until HR says so** (section 3).
#   `Candidate.identity_revealed` gates it, and every outbound message runs
#   through `recruitment.outbound_text`, which redacts the company's names
#   while the flag is off. It is a system rule because a rule people have to
#   remember is not a rule.
# * **The questions are HR's, not the code's** (sections 8-11). There is one
#   bank of questions and each vacancy picks from it, in its own order. Adding
#   a department or a whole new kind of role needs no deploy.
# * **The bot collects; people decide** (section 28). Nothing in here moves a
#   candidate past HR screening on its own, and only the owner hires.
# ---------------------------------------------------------------------------

class Department(models.Model):
    """Translation, Sales, Marketing... Added from the panel, never in code."""

    name = models.CharField(max_length=80, unique=True)
    name_ar = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.label

    @property
    def label(self):
        return self.name_ar or self.name

    #: Seeded once so the bank is not empty on day one. Section 29's list.
    DEFAULTS = (
        ("Translation", "الترجمة"),
        ("Sales", "المبيعات"),
        ("Marketing", "التسويق"),
        ("Operations", "الأوبريشن"),
        ("HR", "الموارد البشرية"),
        ("Customer Service", "خدمة العملاء"),
        ("Finance", "الحسابات"),
        ("IT", "تكنولوجيا المعلومات"),
    )

    @classmethod
    def seed_defaults(cls):
        if cls.objects.exists():
            return
        cls.objects.bulk_create([
            cls(name=name, name_ar=name_ar) for name, name_ar in cls.DEFAULTS
        ])


class RecruitmentQuestion(models.Model):
    """One question in the central bank (section 8).

    A question with no department is a general one - it shows up for every
    vacancy HR builds. Nothing forces a department's questions onto a vacancy;
    the department only helps HR find them.
    """

    text = models.CharField(max_length=300)
    text_en = models.CharField(max_length=300, blank=True)
    kind = models.CharField(max_length=10, choices=QuestionKind.choices, default=QuestionKind.TEXT)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="questions", help_text="Blank means a general question.",
    )
    options = models.JSONField(
        default=list, blank=True,
        help_text="Choices, for the pick-one / pick-many / dropdown kinds.",
    )
    maps_to = models.CharField(
        max_length=20, choices=AnswerTarget.choices, blank=True,
        help_text="Fills this field on the candidate's profile.",
    )
    help_text = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("department__name", "sort_order", "id")

    def __str__(self):
        return self.text

    @property
    def option_list(self):
        return [str(item) for item in (self.options or []) if str(item).strip()]


class Vacancy(models.Model):
    """A role being hired for, and the questions its applicants are asked."""

    code = models.CharField(max_length=20, unique=True, blank=True)
    title = models.CharField(max_length=140)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="vacancies"
    )
    openings = models.PositiveSmallIntegerField(default=1)

    required_experience = models.CharField(max_length=140, blank=True)
    required_languages = models.CharField(max_length=160, blank=True)
    required_skills = models.CharField(max_length=250, blank=True)
    salary_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    employment_type = models.CharField(
        max_length=12, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    work_mode = models.CharField(
        max_length=8, choices=WorkMode.choices, default=WorkMode.OFFICE
    )
    #: Section 7: the bot offers exactly these and nothing else. One shift and
    #: it simply asks "can you work these hours?"; several and it lists them.
    shifts = models.ManyToManyField(ShiftTemplate, blank=True, related_name="vacancies")

    job_description = models.TextField(blank=True)
    requirements = models.TextField(blank=True)
    deadline = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=8, choices=VacancyStatus.choices, default=VacancyStatus.DRAFT, db_index=True
    )

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name_plural = "Vacancies"

    def __str__(self):
        return f"{self.code} · {self.title}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Vacancy, "code", "VAC")
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return self.status == VacancyStatus.OPEN


    @property
    def shift_list(self):
        return list(self.shifts.all())

    def questions_in_order(self):
        return list(
            self.question_links.select_related("question").order_by("order", "id")
        )

    @property
    def applicant_count(self):
        return self.candidates.count()


class VacancyQuestion(models.Model):
    """One question attached to one vacancy, in HR's chosen order."""

    vacancy = models.ForeignKey(Vacancy, on_delete=models.CASCADE, related_name="question_links")
    question = models.ForeignKey(
        RecruitmentQuestion, on_delete=models.PROTECT, related_name="vacancy_links"
    )
    order = models.PositiveSmallIntegerField(default=0)
    is_required = models.BooleanField(default=True)

    class Meta:
        ordering = ("order", "id")
        unique_together = (("vacancy", "question"),)

    def __str__(self):
        return f"{self.vacancy.code} #{self.order} {self.question.text[:40]}"


class Candidate(models.Model):
    """Somebody applying. Anonymous to themselves until HR lifts the veil."""

    code = models.CharField(max_length=20, unique=True, blank=True)
    vacancy = models.ForeignKey(
        Vacancy, null=True, blank=True, on_delete=models.SET_NULL, related_name="candidates"
    )
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="candidates"
    )

    full_name = models.CharField(max_length=140, blank=True)
    phone = models.CharField(max_length=32, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    cv = models.FileField(upload_to=upload_cv, blank=True, null=True)
    cv_name = models.CharField(max_length=200, blank=True)

    experience_years = models.CharField(max_length=60, blank=True)
    languages = models.CharField(max_length=160, blank=True)
    skills = models.CharField(max_length=250, blank=True)
    expected_salary = models.CharField(max_length=60, blank=True)
    shift_choice = models.CharField(max_length=120, blank=True)

    source = models.CharField(
        max_length=10, choices=CandidateSource.choices, default=CandidateSource.WHATSAPP
    )
    status = models.CharField(
        max_length=14, choices=CandidateStatus.choices,
        default=CandidateStatus.NEW, db_index=True,
    )
    hr_notes = models.TextField(blank=True)
    hr_recommendation = models.CharField(max_length=250, blank=True)
    rejection_reason = models.CharField(max_length=250, blank=True)

    #: Section 3, as state rather than as a promise. While this is False every
    #: outbound message is scrubbed of the company's names by
    #: `recruitment.outbound_text`, whatever a screen or a person typed.
    identity_revealed = models.BooleanField(default=False)
    identity_revealed_at = models.DateTimeField(null=True, blank=True)
    identity_revealed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    owner_decision_at = models.DateTimeField(null=True, blank=True)
    owner_decision_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    hired_user = models.OneToOneField(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="candidate_record"
    )

    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-applied_at",)
        indexes = [models.Index(fields=["status", "-applied_at"], name="dash_cand_status_idx")]

    def __str__(self):
        return f"{self.code} · {self.full_name or self.phone}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Candidate, "code", "CAN")
        if self.vacancy_id and not self.department_id:
            self.department_id = self.vacancy.department_id
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.full_name or self.phone or self.code


    @property
    def latest_interview(self):
        return self.interviews.order_by("-scheduled_at", "-id").first()

    @property
    def latest_test(self):
        return self.tests.order_by("-created_at", "-id").first()

    @property
    def interview_score(self):
        row = self.latest_interview
        return row.total_score if row and row.is_evaluated else None

    @property
    def test_score(self):
        row = self.latest_test
        return row.total_score if row and row.is_marked else None


class CandidateAnswer(models.Model):
    """What the applicant said to one question, kept verbatim.

    The answer is stored as the candidate gave it even when it also filled a
    profile field, so a later correction to the profile never quietly rewrites
    what somebody actually replied.
    """

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(
        RecruitmentQuestion, on_delete=models.PROTECT, related_name="answers"
    )
    order = models.PositiveSmallIntegerField(default=0)
    value = models.TextField(blank=True)
    file = models.FileField(upload_to=upload_cv, blank=True, null=True)
    file_name = models.CharField(max_length=200, blank=True)
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("order", "id")
        unique_together = (("candidate", "question"),)

    def __str__(self):
        return f"{self.candidate.code}: {self.value[:40]}"


class CandidateSession(models.Model):
    """The bot's cursor through one conversation.

    Keyed on the phone number, because that is all a first message carries.
    The candidate row is created as soon as there is a name or a vacancy to
    hang it on, and the session then points at it.
    """

    channel = models.CharField(max_length=10, default="whatsapp")
    contact = models.CharField(max_length=40, db_index=True)
    display_name = models.CharField(max_length=120, blank=True)
    candidate = models.ForeignKey(
        Candidate, null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions"
    )
    vacancy = models.ForeignKey(
        Vacancy, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    state = models.CharField(
        max_length=10, choices=SessionState.choices, default=SessionState.PICKING
    )
    #: Index into the vacancy's question list. Also how a restart is detected.
    step = models.PositiveSmallIntegerField(default=0)
    #: The numbered list the bot last printed, so "2" can be resolved back.
    pending_options = models.JSONField(default=list, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-last_message_at",)
        indexes = [models.Index(fields=["contact", "state"], name="dash_sess_contact_idx")]

    def __str__(self):
        return f"{self.contact} ({self.state})"


class Interview(models.Model):
    """A meeting, and afterwards the five scores section 14 asks for."""

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="interviews")
    scheduled_at = models.DateTimeField()
    interviewer = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="interviews_given"
    )
    kind = models.CharField(
        max_length=8, choices=InterviewKind.choices, default=InterviewKind.ONLINE
    )
    meeting_link = models.CharField(max_length=300, blank=True)
    location = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)

    #: Each out of ten. Null means "not marked", which is not the same as zero.
    communication = models.PositiveSmallIntegerField(null=True, blank=True)
    experience = models.PositiveSmallIntegerField(null=True, blank=True)
    technical = models.PositiveSmallIntegerField(null=True, blank=True)
    computer_skills = models.PositiveSmallIntegerField(null=True, blank=True)
    attitude = models.PositiveSmallIntegerField(null=True, blank=True)
    comments = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(null=True, blank=True)
    evaluated_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    SCORE_FIELDS = ("communication", "experience", "technical", "computer_skills", "attitude")

    class Meta:
        ordering = ("-scheduled_at", "-id")

    def __str__(self):
        return f"{self.candidate.code} {self.scheduled_at:%Y-%m-%d %H:%M}"

    @property
    def is_evaluated(self):
        return any(getattr(self, name) is not None for name in self.SCORE_FIELDS)

    @property
    def total_score(self):
        """Out of 50. The system adds it up - section 14 says so explicitly."""
        marks = [getattr(self, name) for name in self.SCORE_FIELDS]
        return sum(m for m in marks if m is not None)

    @property
    def max_score(self):
        return len(self.SCORE_FIELDS) * 10


class CandidateTest(models.Model):
    """A piece of work set for a candidate, and the reviewer's marks.

    The evaluation columns are the translation ones from section 15, which is
    what Eagle actually hires for; a test for another department simply leaves
    the ones that do not apply blank and carries its verdict in the comments.
    """

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="tests")
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    title = models.CharField(max_length=160, blank=True)
    brief = models.TextField(blank=True)
    language_pair = models.CharField(max_length=80, blank=True)
    word_count = models.PositiveIntegerField(default=0)

    assignment = models.FileField(upload_to=upload_test, blank=True, null=True)
    assignment_name = models.CharField(max_length=200, blank=True)
    submission = models.FileField(upload_to=upload_test, blank=True, null=True)
    submission_name = models.CharField(max_length=200, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)

    reviewer = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="tests_reviewed"
    )
    accuracy = models.PositiveSmallIntegerField(null=True, blank=True)
    grammar = models.PositiveSmallIntegerField(null=True, blank=True)
    terminology = models.PositiveSmallIntegerField(null=True, blank=True)
    formatting = models.PositiveSmallIntegerField(null=True, blank=True)
    instructions = models.PositiveSmallIntegerField(null=True, blank=True)
    comments = models.TextField(blank=True)
    marked_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    SCORE_FIELDS = ("accuracy", "grammar", "terminology", "formatting", "instructions")

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return f"{self.candidate.code} test {self.title or self.pk}"

    @property
    def is_marked(self):
        return any(getattr(self, name) is not None for name in self.SCORE_FIELDS)

    @property
    def total_score(self):
        marks = [getattr(self, name) for name in self.SCORE_FIELDS]
        return sum(m for m in marks if m is not None)

    @property
    def max_score(self):
        return len(self.SCORE_FIELDS) * 10

    @property
    def is_submitted(self):
        return bool(self.submission)

    @property
    def is_overdue(self):
        return bool(
            self.deadline and not self.is_submitted and timezone.now() > self.deadline
        )


class RecruitmentSettings(models.Model):
    """The module's own rules. One row, edited from the panel."""

    singleton = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    bot_enabled = models.BooleanField(default=True)
    bot_name = models.CharField(
        max_length=80, default="Recruitment Team",
        help_text="What the candidate sees instead of the company name.",
    )
    bot_name_ar = models.CharField(max_length=80, default="فريق التوظيف")

    #: The words the privacy rule scrubs while a candidate is anonymous. One
    #: per line. Seeded with the company's own names on first load - if this
    #: is empty, section 3 is not being enforced and the screens say so.
    redact_terms = models.TextField(
        blank=True,
        help_text="One per line: company names, domain, address. Removed from anything sent to an anonymous candidate.",
    )
    redact_placeholder = models.CharField(max_length=60, default="[—]")

    greeting_ar = models.TextField(
        blank=True, help_text="Blank uses the built-in wording."
    )
    greeting_en = models.TextField(blank=True)
    closing_ar = models.TextField(blank=True)
    closing_en = models.TextField(blank=True)

    #: A half-finished chat older than this is not resumed - the next message
    #: starts a fresh application instead of continuing a stale one.
    session_timeout_hours = models.PositiveSmallIntegerField(default=48)
    probation_days = models.PositiveSmallIntegerField(default=90)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Recruitment settings"
        verbose_name_plural = "Recruitment settings"

    def __str__(self):
        return "Recruitment rules"

    #: Armed on the first load rather than left to somebody's memory. A rule
    #: that only works once an admin remembers to switch it on is not the
    #: system rule section 3 asks for. HR edits the list from the panel.
    DEFAULT_TERMS = (
        "EagleLingua",
        "Eagle Translation",
        "النسر للتوريدات العامه",
        "eagel-operation.com",
    )

    def save(self, *args, **kwargs):
        self.singleton = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(
            singleton=1,
            defaults={"redact_terms": "\n".join(cls.DEFAULT_TERMS)},
        )
        if created:
            Department.seed_defaults()
        return obj

    @property
    def term_list(self):
        return [
            line.strip() for line in (self.redact_terms or "").splitlines() if line.strip()
        ]

    def display_name(self, lang="ar"):
        return self.bot_name_ar if lang == "ar" else self.bot_name


# ---------------------------------------------------------------------------
# Employee lifecycle: probation, leave, pay
#
# Everything here shares one habit with the rest of Eagle: a decision that
# costs somebody money or a job is never taken by the engine. Probation is
# reviewed by a person, leave is approved by a person, and a salary changes
# only when the owner says so. What the code does is make sure the decision
# is recorded, priced consistently, and visible afterwards.
# ---------------------------------------------------------------------------

class ProbationReview(models.Model):
    """A check-in during someone's first months (section 19).

    Three are created when a person is hired - at thirty days, sixty days,
    and the end. They exist as rows from day one so the dates are visible and
    a missed review is a thing you can see rather than a thing nobody
    remembers.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="probation_reviews")
    stage = models.CharField(max_length=8, choices=ProbationStage.choices)
    due_date = models.DateField(db_index=True)

    outcome = models.CharField(
        max_length=12, choices=ProbationOutcome.choices,
        default=ProbationOutcome.PENDING, db_index=True,
    )
    #: Out of ten, like the interview marks. Null means not scored.
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    extended_to = models.DateField(null=True, blank=True)

    reviewer = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("due_date", "id")
        unique_together = (("user", "stage"),)

    def __str__(self):
        return f"{self.user} {self.stage} ({self.outcome})"

    @property
    def is_decided(self):
        return self.outcome != ProbationOutcome.PENDING

    @property
    def is_overdue(self):
        return not self.is_decided and self.due_date < timezone.localdate()


class LeaveRequest(models.Model):
    """Time off, asked for and signed off (section 22).

    An approved request writes the days onto the attendance sheet itself, so
    the payroll and the leave log can never tell two different stories about
    the same absence. Permission - a few hours rather than a day - writes
    minutes onto the one day instead, which is why it has its own fields.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="leave_requests")
    kind = models.CharField(max_length=10, choices=LeaveKind.choices, default=LeaveKind.ANNUAL)
    start_date = models.DateField()
    end_date = models.DateField()
    #: Permission only: the window inside the single day.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    minutes = models.PositiveSmallIntegerField(default=0)

    reason = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=11, choices=LeaveStatus.choices,
        default=LeaveStatus.PENDING, db_index=True,
    )

    manager = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    manager_decided_at = models.DateTimeField(null=True, blank=True)
    hr_decision_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    hr_decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=250, blank=True)

    #: Set once the days have been written onto the attendance sheet, so a
    #: second approval cannot double-write them.
    applied_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "status"], name="dash_leave_user_idx")]

    def __str__(self):
        return f"{self.user} {self.kind} {self.start_date}..{self.end_date}"

    @property
    def is_permission(self):
        return self.kind == LeaveKind.PERMISSION

    @property
    def day_count(self):
        """Calendar days the request spans. Permission is never a day."""
        if self.is_permission:
            return 0
        return (self.end_date - self.start_date).days + 1

    @property
    def is_open(self):
        return self.status in (LeaveStatus.PENDING, LeaveStatus.MANAGER_OK)

    @property
    def is_approved(self):
        return self.status == LeaveStatus.APPROVED

    @property
    def day_status(self):
        """Which attendance status the approved days carry."""
        return LEAVE_DAY_STATUS.get(self.kind, DayStatus.EXCUSED)

    def dates(self):
        cursor = self.start_date
        while cursor <= self.end_date:
            yield cursor
            cursor += timedelta(days=1)


class ClientComplaint(models.Model):
    """A client said something went wrong (section 20).

    Logged by whoever heard it, against the job and the translator. It feeds
    the quality indicator, so it is deliberately a small, cheap row: a
    complaint nobody can be bothered to record is a complaint that never
    reaches the performance page.
    """

    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints"
    )
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints"
    )
    translator = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints"
    )
    severity = models.CharField(
        max_length=6, choices=ComplaintSeverity.choices, default=ComplaintSeverity.MEDIUM
    )
    summary = models.CharField(max_length=250)
    detail = models.TextField(blank=True)
    happened_on = models.DateField(default=None, null=True, blank=True)
    resolved = models.BooleanField(default=False)
    logged_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    #: What each one costs the quality score, out of a hundred.
    WEIGHTS = {
        ComplaintSeverity.LOW: 5,
        ComplaintSeverity.MEDIUM: 12,
        ComplaintSeverity.HIGH: 25,
    }

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.summary[:40]} ({self.severity})"

    def save(self, *args, **kwargs):
        if self.happened_on is None:
            self.happened_on = timezone.localdate()
        if self.task_id and not self.translator_id:
            self.translator_id = self.task.translator_id
        super().save(*args, **kwargs)

    @property
    def weight(self):
        return self.WEIGHTS.get(self.severity, 12)


class SalaryPlan(models.Model):
    """One person's pay rules, where they differ from the company's.

    Every number here is optional, and a blank one falls back to
    ``PayrollSettings``. That is the whole design: somebody with no plan - or
    a plan that only sets one field - is priced exactly as they were before
    plans existed. A plan can only ever say "except for this".
    """

    name = models.CharField(max_length=80, unique=True)
    note = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    #: Word quota (section 23). Blank keeps the company target.
    daily_target_words = models.PositiveIntegerField(null=True, blank=True)
    secondary_daily_target_words = models.PositiveIntegerField(null=True, blank=True)
    monthly_target_words = models.PositiveIntegerField(null=True, blank=True)

    #: Extra words. With a rate set, everything above the daily quota is paid
    #: per word and the company's tier table is not consulted for this person.
    #: Blank keeps the tiers, which is what every translator uses today.
    extra_word_rate = models.DecimalField(
        max_digits=8, decimal_places=4, null=True, blank=True,
        help_text="Paid per word above the daily quota. Blank uses the company's bonus bands.",
    )
    #: Extra payment: a flat monthly addition (a transport or phone allowance).
    fixed_allowance = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )

    discipline_bonus = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True
    )
    target_bonus = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    target_miss_penalty = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True
    )
    working_days_per_month = models.PositiveSmallIntegerField(null=True, blank=True)
    monthly_leave_allowance = models.PositiveSmallIntegerField(null=True, blank=True)
    overtime_hourly_rate = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True
    )

    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    #: The fields the resolver will look for on a plan before the settings.
    OVERRIDABLE = (
        "daily_target_words", "secondary_daily_target_words", "monthly_target_words",
        "discipline_bonus", "target_bonus", "target_miss_penalty",
        "working_days_per_month", "monthly_leave_allowance", "overtime_hourly_rate",
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    @property
    def uses_tiers(self):
        """Without a per-word rate this plan still pays on the bonus bands."""
        return self.extra_word_rate is None

    def overrides(self):
        """The fields this plan actually sets, for the screens to show."""
        return [
            name for name in self.OVERRIDABLE if getattr(self, name) is not None
        ] + (["extra_word_rate"] if self.extra_word_rate is not None else [])


class SalaryChangeRequest(models.Model):
    """HR asks, the owner decides, accounting sees it (section 23).

    HR has no path to `SalaryRecord` at all - the accounts screens are closed
    to them. This row is the only way a salary moves, and it moves by the
    owner approving it, which then writes the history record.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="salary_requests")
    current_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    new_amount = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    reason = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING, db_index=True,
    )

    requested_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    decided_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=250, blank=True)
    #: The history row this produced, once approved.
    salary_record = models.ForeignKey(
        SalaryRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user} {self.current_amount} -> {self.new_amount} ({self.status})"

    @property
    def is_pending(self):
        return self.status == ApprovalStatus.PENDING

    @property
    def delta(self):
        return Decimal(self.new_amount) - Decimal(self.current_amount)


# ---------------------------------------------------------------------------
# B2B: the company sheets (10/10/2026)
#
# The Sales manager makes a sheet and gives it to one Sales person; that person fills it with the companies they research
# (one row each, the columns of the B2B requirements) and contacts them from the row. A WhatsApp or e-mail sent to the row's
# company marks the row by itself (``b2b.note_outbound``); a phone call is written by hand. The rules - who reads a sheet,
# who writes it, who contacts from it - are ``b2b.py``.
# ---------------------------------------------------------------------------

class LeadStatus(models.TextChoices):
    """Where a company stands with us: the Sales sheet's own list (12/10/2026), the words of the Sales team's Google Sheet,
    in its order. Won, lost and visit are what the Sales numbers count."""

    NEW = "new", "New client"
    CONTACTED = "contacted", "Contacted"
    FOLLOW_UP = "follow_up", "Follow-up"
    WON = "won", "Contracted"
    LOST = "lost", "Refused"
    WHATSAPP = "whatsapp", "WhatsApp"
    VISIT = "visit", "Visit"
    NO_ANSWER = "no_answer", "No answer"
    CALL = "call", "Call"
    #: The B2C pipeline's own stages (15/10/2026, the B2C requirements' section 4); new, contacted, won and lost are shared.
    REQUIREMENT = "requirement", "Requirement collected"
    QUOTED = "quoted", "Quotation sent"
    WAITING = "waiting", "Waiting for the customer"
    NEGOTIATION = "negotiation", "Negotiation"
    LATER = "later", "Follow-up later"


#: The stages a sheet of each team offers, in its order.
B2B_STATUSES = (
    LeadStatus.NEW, LeadStatus.CONTACTED, LeadStatus.FOLLOW_UP, LeadStatus.WON, LeadStatus.LOST, LeadStatus.WHATSAPP,
    LeadStatus.VISIT, LeadStatus.NO_ANSWER, LeadStatus.CALL,
)
B2C_STATUSES = (
    LeadStatus.NEW, LeadStatus.CONTACTED, LeadStatus.REQUIREMENT, LeadStatus.QUOTED, LeadStatus.WAITING,
    LeadStatus.NEGOTIATION, LeadStatus.WON, LeadStatus.LOST, LeadStatus.LATER,
)
STATUSES_OF = {Market.B2B: B2B_STATUSES, Market.B2C: B2C_STATUSES}


class LostReason(models.TextChoices):
    """Why a B2C company was lost: a B2C row is never «Lost» without one (the B2C requirements' sections 4 and 8)."""

    PRICE = "price", "Price"
    COMPETITOR = "competitor", "Competitor"
    TIMING = "timing", "Timing"
    NO_RESPONSE = "no_response", "No response"
    NO_NEED = "no_need", "No need"
    OTHER = "other", "Other"


class CustomerType(models.TextChoices):
    COMPANY = "company", "Company"
    INDIVIDUAL = "individual", "Individual"


class LeadPriority(models.TextChoices):
    """How much a company matters, as the Sales person marks it on the sheet."""

    HIGH = "high", "High"
    MEDIUM = "medium", "Medium"
    LOW = "low", "Low"


class LeadSheet(models.Model):
    """One sheet of companies, made by the Sales manager for one Sales person."""

    title = models.CharField(max_length=160)
    note = models.TextField(blank=True, help_text="What the manager wants from this sheet.")
    #: The Sales person who fills it and contacts the companies on it, from their own number and address. A person who leaves
    #: is switched off, not deleted, and the manager hands the sheet on; only the owner's "reset staff" deletes people, and
    #: their sheets go with them (into its backup file).
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name="lead_sheets")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    #: The last row a message left from with the row's send button (15/10/2026): the sheet marks it, so the Sales person
    #: who opens it again finds where they stopped and writes to the next one. Kept on the sheet, not the browser.
    last_sent = models.ForeignKey("Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    #: The B2B team's or the B2C team's (15/10/2026): which stages its rows take, who may hold it and which manager runs it.
    market = models.CharField(max_length=3, choices=Market.choices, default=Market.B2B, db_index=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return self.title


class Lead(models.Model):
    """One company on a sheet, and its contact person."""

    sheet = models.ForeignKey(LeadSheet, on_delete=models.CASCADE, related_name="leads")
    company_name = models.CharField(max_length=160)
    country = models.CharField(max_length=80, blank=True)
    website = models.CharField(max_length=250, blank=True)
    industry = models.CharField(max_length=120, blank=True, help_text="Industry / company type.")
    contact_person = models.CharField(max_length=160, blank=True)
    position = models.CharField(max_length=120, blank=True)
    email = models.CharField(max_length=254, blank=True)
    #: One number or several, one a line (12/10/2026: a company has more than one): ``all_phones`` reads them.
    phone = models.CharField(max_length=250, blank=True)
    #: One WhatsApp number or several, one a line, like ``phone``.
    whatsapp = models.CharField(max_length=250, blank=True)
    linkedin = models.CharField(max_length=250, blank=True)
    languages = models.CharField(max_length=250, blank=True, help_text="Languages / language pairs.")
    services = models.CharField(max_length=250, blank=True, help_text="Services required.")
    source = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=12, choices=LeadStatus.choices, default=LeadStatus.NEW, db_index=True)
    priority = models.CharField(max_length=8, choices=LeadPriority.choices, blank=True)
    #: What the deal with the company is worth, as the Sales person guesses it; no currency, as on the team's sheet.
    deal_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    next_follow_up = models.DateField(null=True, blank=True)
    # -- B2C (15/10/2026): a company inside Egypt, and where it is for a visit ------------------------------------------
    customer_type = models.CharField(max_length=10, choices=CustomerType.choices, blank=True)
    governorate = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=250, blank=True)
    #: Where the company is, for a field visit: typed or pasted from Google Maps, or the check-in of its first verified
    #: visit (``b2c.decide``). A visit is measured against it.
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    #: Why the company was lost (B2C: required with «Lost»).
    lost_reason = models.CharField(max_length=12, choices=LostReason.choices, blank=True)
    #: The client this company became the first time it was contacted from the row: the conversation lives on it.
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    #: What a message to the company is matched on: the last nine digits of its WhatsApp (or phone) number, and its address
    #: lower-cased. Kept by ``save``.
    phone_key = models.CharField(max_length=12, blank=True, db_index=True)
    #: Every number's key, the WhatsApp first, each between spaces (" 512345678 598765432 "): a message from or to any of the
    #: company's numbers is the company (``phone_q``). Kept by ``save``.
    phone_keys = models.CharField(max_length=400, blank=True)
    email_key = models.CharField(max_length=254, blank=True, db_index=True)
    #: The first time each channel reached the company, and the last time anything did. Written by ``b2b``, never by a form.
    whatsapp_at = models.DateTimeField(null=True, blank=True)
    email_at = models.DateTimeField(null=True, blank=True)
    call_at = models.DateTimeField(null=True, blank=True)
    last_contact_at = models.DateTimeField(null=True, blank=True)
    #: The first time the company answered on the Sales person's line (part 2, 10/10/2026), and the last time the Sales
    #: person reached out themselves - a message or a call, not the company's answer. A follow-up is done by the second.
    replied_at = models.DateTimeField(null=True, blank=True)
    last_outreach_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("id",)

    def save(self, *args, **kwargs):
        self.fill_keys()
        super().save(*args, **kwargs)

    def fill_keys(self):
        """The keys a message is matched on, from the numbers and the address: ``save`` keeps them, and a block added in one
        insert (``api_b2b.rows_add``, which skips ``save``) calls this itself."""
        keys = [Client.phone_key(number) for number in self.all_phones]
        self.phone_key = keys[0] if keys else ""
        self.phone_keys = f" {' '.join(keys)} " if keys else ""
        self.email_key = (self.email or "").strip().lower()

    def __str__(self):
        return self.company_name

    @staticmethod
    def split_numbers(value):
        """The numbers in a cell: one a line, or split by a comma, a semicolon, a slash or an Arabic comma, as a sheet holds
        them; spaces and dashes inside a number stay out of the way (``Client.split_phones``)."""
        return Client.split_phones("\n".join(re.split(r"[/،]+", value or "")))

    @property
    def all_phones(self):
        """The WhatsApp number first, then every phone number, without repeats."""
        out, seen = [], set()
        for number in self.split_numbers(self.whatsapp) + self.split_numbers(self.phone):
            key = Client.phone_key(number)
            if key and key not in seen:
                seen.add(key)
                out.append(number)
        return out

    @staticmethod
    def phone_q(key):
        """The rows that have this number among theirs."""
        return models.Q(phone_keys__contains=f" {key} ")

    @property
    def contacted(self):
        return bool(self.whatsapp_at or self.email_at or self.call_at)

    @property
    def reached(self):
        """We talked to the company: a message or a call went from the sheet, or its stage says so - the Sales person who
        called from their own phone or wrote on WhatsApp outside Eagle sets «call», «whatsapp»... by hand (19/10/2026). What
        «لسه ماتواصلناش» and «x of y contacted» count; a row is still deleted by ``contacted`` (the system's own record)."""
        return self.contacted or self.status != LeadStatus.NEW

    @staticmethod
    def reached_q(prefix=""):
        """``reached`` as a filter; ``prefix`` for a relation ("leads__")."""
        return (
            models.Q(**{f"{prefix}whatsapp_at__isnull": False}) | models.Q(**{f"{prefix}email_at__isnull": False})
            | models.Q(**{f"{prefix}call_at__isnull": False})
            | models.Q(**{f"{prefix}status__in": [value for value in LeadStatus.values if value != LeadStatus.NEW]})
        )


class LeadNote(models.Model):
    """A note on a company, with the day it was written and who wrote it (12/10/2026): a row keeps as many as are written,
    each one dated, instead of one block of text."""

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="note_items")
    text = models.TextField()
    by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ("at", "id")

    def __str__(self):
        return self.text[:60]


class LeadActivity(models.Model):
    """Something that happened with a company on a sheet: a message sent, a call made."""

    class Kind(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        EMAIL = "email", "Email"
        CALL = "call", "Call"
        #: The company moved on the sheet (part 3): what the Sales numbers count visits, won and lost by.
        STATUS = "status", "Stage changed"
        #: A quotation was made, sent, accepted or turned down (part 4); ``notes`` says which, ``quotation`` which one.
        QUOTATION = "quotation", "Quotation"
        #: A B2C field visit's report (15/10/2026): written when the Sales person leaves the company (``b2c.check_out``).
        VISIT = "visit", "Field visit"

    class Outcome(models.TextChoices):
        INTERESTED = "interested", "Interested"
        FOLLOW_UP = "follow_up", "Follow-up"
        QUOTATION = "quotation", "Quotation requested"
        #: The company signed on the call (19/10/2026): the row moves to «Contracted» by itself (``b2b.log_call``).
        CONTRACTED = "contracted", "Contracted"
        NO_ANSWER = "no_answer", "No answer"
        NOT_INTERESTED = "not_interested", "Not interested"

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="activities")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    #: Whose company it was when this happened (the sheet's Sales person then): the Sales numbers count it for them, so a
    #: company moved to somebody else later keeps its history with the one who worked it.
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="lead_activities")
    #: A stage change: the stage the company moved to.
    status = models.CharField(max_length=12, choices=LeadStatus.choices, blank=True)
    #: Our message or call that did a follow-up that was due: the follow-up's own date. On that date is on time, later is late.
    follow_up_for = models.DateField(null=True, blank=True)
    #: The quotation a QUOTATION line is about.
    quotation = models.ForeignKey("Quotation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    #: Written by the system (a message that left or arrived) or by hand (a call).
    automatic = models.BooleanField(default=False)
    #: The company's own message to the Sales person, not ours to them.
    incoming = models.BooleanField(default=False)
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    #: A call only.
    outcome = models.CharField(max_length=16, choices=Outcome.choices, blank=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    #: The message that made it, when a message did.
    outbound = models.ForeignKey(OutboundMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-at", "-id")

    def __str__(self):
        return f"{self.lead} {self.kind} {self.at:%Y-%m-%d}"


class Quotation(models.Model):
    """A price offered to a company on a B2B sheet (part 4, the requirements' section 13).

    Made and sent by the sheet's Sales person; its words go to the company by e-mail from their own address. A sent
    quotation is never changed: a new price is a new quotation (``copy``), so the history stays what the company saw. Once
    the company accepts, the company is Won and the operation is told to make the task from it - the operation makes the
    task, the quotation only fills the form (the client's code, the pair, the size, the deadline: never the price nor the
    company's name).
    """

    class Service(models.TextChoices):
        TRANSLATION = "translation", "Translation"
        REVIEW = "review", "Proofreading / review"
        CERTIFIED = "certified", "Certified translation"
        LOCALIZATION = "localization", "Localization"
        TRANSCRIPTION = "transcription", "Transcription"
        DTP = "dtp", "DTP"
        INTERPRETING = "interpreting", "Interpreting"
        OTHER = "other", "Other"

    class Unit(models.TextChoices):
        WORDS = "words", "Words"
        PAGES = "pages", "Pages"
        HOURS = "hours", "Hours"
        PROJECT = "project", "Whole project"

    class Currency(models.TextChoices):
        USD = "USD", "USD"
        EUR = "EUR", "EUR"
        GBP = "GBP", "GBP"
        EGP = "EGP", "EGP"
        SAR = "SAR", "SAR"
        AED = "AED", "AED"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    code = models.CharField(max_length=20, unique=True, blank=True)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="quotations")
    #: The Sales person whose company it was when the quotation was made: the Sales numbers count it for them.
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="quotations")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    source_lang = models.CharField(max_length=40)
    target_lang = models.CharField(max_length=40)
    service = models.CharField(max_length=16, choices=Service.choices, default=Service.TRANSLATION)
    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.WORDS)
    quantity = models.PositiveIntegerField(help_text="How many words / pages / hours (1 for a whole project).")
    rate = models.DecimalField(max_digits=12, decimal_places=4, help_text="The price of one unit.")
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    #: quantity x rate, less the discount, to the cent: written by ``b2b`` whenever the three change.
    total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    deadline = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=250, blank=True)
    #: Words to the company, under the figures in the letter.
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # -- The price list and the discount (part 4, 15/10/2026) ---------------------------------------------------------
    #: The price list version in force when the quotation was saved, and the list's price of one unit then: what the price
    #: was measured against. Empty when the list had no price for it.
    price_list = models.ForeignKey("PriceList", null=True, blank=True, on_delete=models.PROTECT, related_name="quotations")
    list_rate = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    #: How far under the list the quotation is, in percent (a lower rate counts, the discount too): what the limits read.
    effective_discount = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    #: "" (within the person's limit), or the approval it needed: pending, approved, rejected. Not sent while pending or
    #: rejected.
    discount_state = models.CharField(max_length=10, blank=True, db_index=True)
    discount_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    discount_at = models.DateTimeField(null=True, blank=True)
    discount_note = models.CharField(max_length=250, blank=True)
    #: The letter it went in, and the task the operation made from it.
    outbound = models.ForeignKey(OutboundMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="quotations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Quotation, "code", "QT")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


# ---------------------------------------------------------------------------
# Finance (part 5, 11/10/2026): client invoices, their payments, and what a project cost
#
# Accounting's. An invoice is drafted by itself when a task made from an accepted quotation is delivered, at the quotation's
# price; Accounting checks it, sends it, and writes down what is paid. A project's costs are the translators' shares at their
# agreed price of 250 words, and whatever Accounting adds by hand. The rules are ``finance.py``.
# ---------------------------------------------------------------------------

#: The company's own currency: what costs are in, and what a project's profit is worked out in.
HOME_CURRENCY = "EGP"


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        PARTIAL = "partial", "Partially paid"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    code = models.CharField(max_length=20, unique=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="invoices")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    quotation = models.ForeignKey("Quotation", null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    #: The Sales person the company belongs to: they see where their invoice stands, and the client's answers go to them.
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    #: How many EGP one unit of ``currency`` was worth for this invoice (1 for EGP): what the profit is counted in.
    egp_rate = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=250, blank=True)
    #: Words to the client under the figures: how to pay, the bank details.
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    #: When Accounting and the owner were told it is overdue: once.
    overdue_alerted_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Invoice, "code", "INV")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class PriceList(models.Model):
    """One version of the company's price list (part 4, 15/10/2026; the B2C requirements' section 8). A version is never
    changed: the owner saves a new one, and the newest is the one in force. A quotation keeps the version it was priced
    against, so what the price was then is always known."""

    version = models.PositiveIntegerField(unique=True)
    note = models.CharField(max_length=250, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-version",)

    def __str__(self):
        return f"v{self.version}"


class PriceItem(models.Model):
    """One price on a version of the list: a service, by a unit, in a currency; for one language pair ("EN>AR") or for any
    pair when the pair is empty."""

    price_list = models.ForeignKey(PriceList, on_delete=models.CASCADE, related_name="items")
    service = models.CharField(max_length=16, choices=Quotation.Service.choices)
    unit = models.CharField(max_length=10, choices=Quotation.Unit.choices)
    currency = models.CharField(max_length=3, choices=Quotation.Currency.choices)
    pair = models.CharField(max_length=20, blank=True)
    rate = models.DecimalField(max_digits=12, decimal_places=4)

    class Meta:
        ordering = ("service", "unit", "currency", "pair", "id")
        constraints = [
            models.UniqueConstraint(fields=("price_list", "service", "unit", "currency", "pair"), name="one_price_a_line"),
        ]


class Deal(models.Model):
    """A deal a Sales person closed (21/10/2026, the owner's change of the commissions): a company on a sheet moved to
    «تم التعاقد», shown on the commissions page with what it was about, and the people who earned a commission on it.

    The owner's decisions: he sets each person's percent of the deal's value himself (several people, each their own); the
    value starts from the accepted quotation (its total and currency), else the row's «deal value» in EGP, and he may correct
    it; a commission is due once the client has paid the deal's invoice in full. The invoice is the one made from the deal's
    quotation, or the one the owner links. One open deal a company; a deal made by mistake is cancelled, not deleted. The
    rules are ``commissions.py``.
    """

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CANCELLED = "cancelled", "Cancelled"

    class ClientPaid(models.TextChoices):
        NONE = "none", "Not paid"
        PARTIAL = "partial", "Paid in part"
        FULL = "full", "Paid in full"

    code = models.CharField(max_length=20, unique=True, blank=True)
    #: The company on the sheet. Kept when the row is deleted (the deal keeps ``company``).
    lead = models.ForeignKey("Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="deals")
    market = models.CharField(max_length=3, choices=Market.choices, default=Market.B2B)
    #: The company's name when the deal was closed: the page reads it when the row is gone.
    company = models.CharField(max_length=160, blank=True)
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="deals")
    #: The Sales person who closed it: the sheet's holder when the company moved to «تم التعاقد».
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="closed_deals")
    quotation = models.ForeignKey("Quotation", null=True, blank=True, on_delete=models.SET_NULL, related_name="deals")
    #: The invoice whose payment in full makes the commissions due.
    invoice = models.ForeignKey("Invoice", null=True, blank=True, on_delete=models.SET_NULL, related_name="deals")
    #: What the deal is worth, the commissions are counted on. Empty = not known yet.
    value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    #: The owner wrote the value himself: an invoice linked later does not change it.
    value_by_hand = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    won_at = models.DateTimeField(default=timezone.now)
    won_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=250, blank=True)
    #: Why it was cancelled, when the Sales person says the company withdrew («الشركة لغت التعاقد»).
    cancel_reason = models.CharField(max_length=250, blank=True)
    #: What the Sales person reports of the client's payment (blank = nothing reported). Only a report for the owner to see:
    #: the commission is due on the invoice's own status (Accounting's payments), never on this.
    client_paid = models.CharField(max_length=8, choices=ClientPaid.choices, blank=True)
    client_paid_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    client_paid_note = models.CharField(max_length=250, blank=True)
    client_paid_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    client_paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-won_at", "-id")
        constraints = [
            models.UniqueConstraint(fields=("lead",), condition=models.Q(status="open"), name="one_open_deal_a_lead"),
            models.UniqueConstraint(fields=("invoice",), condition=models.Q(status="open"), name="one_open_deal_an_invoice"),
        ]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Deal, "code", "DEAL")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class Commission(models.Model):
    """One Sales person's commission on one deal (part 3, 15/10/2026; per deal since 21/10/2026, both teams).

    ``rate`` is this person's percent of the deal's value, as the owner sets it; empty = the person's own rate, or else the
    company's. Until it is approved its figures follow the deal and the rates; approving writes them down (``base``,
    ``rate``, ``amount``...), so a rate or a value changed later does not rewrite it. One line per person per deal. The rules
    are ``commissions.py``.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    code = models.CharField(max_length=20, unique=True, blank=True)
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="lines")
    person = models.ForeignKey(User, on_delete=models.CASCADE, related_name="commissions")
    #: This person's percent of the deal's value; empty = the person's, or else the company's. Written down on approval.
    rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    # Written down when approved: what it was counted on and what it came to.
    base = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    egp_rate = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    amount_egp = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    note = models.CharField(max_length=250, blank=True)
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [models.UniqueConstraint(fields=("deal", "person"), name="one_commission_a_person_a_deal")]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(Commission, "code", "COM")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class DealMark(models.Model):
    """A deal one person highlighted for themselves on the commissions page (a star only they see, with a filter for the
    highlighted ones). Personal: never read by anyone else, never changes a figure."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="deal_marks")
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="marks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("user", "deal"), name="one_mark_a_person_a_deal")]


class LeadMark(models.Model):
    """A company on a sheet that one person highlighted for themselves (a star and a filter only they see). Personal: never
    read by anyone else, never changes the row."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="lead_marks")
    lead = models.ForeignKey("Lead", on_delete=models.CASCADE, related_name="marks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("user", "lead"), name="one_mark_a_person_a_lead")]


class InvoicePayment(models.Model):
    """Money received against an invoice, as Accounting writes it down."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    paid_on = models.DateField(default=timezone.localdate)
    method = models.CharField(max_length=80, blank=True, help_text="Bank transfer, PayPal, Wise...")
    note = models.CharField(max_length=250, blank=True)
    by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("paid_on", "id")


class ProjectCost(models.Model):
    """One cost of a project (a task), in EGP: a translator's share at their agreed price, or one Accounting adds by hand."""

    class Kind(models.TextChoices):
        TRANSLATOR = "translator", "Translator"
        REVIEWER = "reviewer", "Reviewer"
        DTP = "dtp", "DTP"
        OTHER = "other", "Other"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="costs")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    person = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    description = models.CharField(max_length=200, blank=True)
    words = models.PositiveIntegerField(null=True, blank=True)
    #: The price of 250 words it was worked out at, kept: a translator's price that changes later does not rewrite the past.
    rate_per_250 = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    #: EGP. Empty = not known yet (a translator with no agreed price): the profit reads "not measured" until it is.
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    #: Worked out by the system on delivery (``finance``), or typed by Accounting.
    automatic = models.BooleanField(default=False)
    by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)


class SalesTarget(models.Model):
    """What one Sales person is to reach in one month (B2B part 7, the requirements' section 12): set by the Sales manager or
    the owner. A blank figure is no target for it. ``alerts`` remembers which alerts went, so each goes once."""

    #: The figures a target may set, as ``b2b.kpis`` counts them.
    METRICS = ("new_leads", "contacted", "quotations", "won")

    person = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sales_targets")
    #: The month's first day.
    month = models.DateField()
    new_leads = models.PositiveIntegerField(null=True, blank=True)
    contacted = models.PositiveIntegerField(null=True, blank=True)
    quotations = models.PositiveIntegerField(null=True, blank=True)
    won = models.PositiveIntegerField(null=True, blank=True)
    #: The value of accepted quotations, in one currency (the others do not count towards it).
    revenue = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    revenue_currency = models.CharField(max_length=3, default="USD")
    alerts = models.JSONField(default=list, blank=True)
    set_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("person", "month"), name="one_sales_target_a_month")]
        ordering = ("month", "person_id")


class FieldVisit(models.Model):
    """A B2C field Sales person's visit to a company on their sheet (15/10/2026, the B2C requirements' sections 5 and 6).

    The person plans it, presses «I arrived» at the company - the browser reads their location once, at that press, and
    the server writes the time and how far it is from the company - then «I am done» on leaving, with the report. Nothing
    follows them in between. It is then waiting for the Sales manager, who verifies it or turns it down with a reason, or
    hands a doubtful one to the owner. A visit is never verified by itself, and nothing about it changes once it is
    decided. The rules are ``b2c.py``.
    """

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        CHECKED_IN = "checked_in", "Checked in"
        PENDING = "pending", "Pending approval"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    class Outcome(models.TextChoices):
        INTERESTED = "interested", "Interested"
        FOLLOW_UP = "follow_up", "Follow-up"
        QUOTATION = "quotation", "Quotation requested"
        NOT_INTERESTED = "not_interested", "Not interested"
        NOBODY = "nobody", "Nobody to meet"

    code = models.CharField(max_length=20, unique=True, blank=True)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="visits")
    #: The field Sales person who makes it.
    person = models.ForeignKey(User, on_delete=models.CASCADE, related_name="field_visits")
    planned_at = models.DateTimeField(null=True, blank=True)
    purpose = models.CharField(max_length=250, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED, db_index=True)
    # The press at the company, and the press on leaving: the server's time, the browser's one reading of the place.
    check_in_at = models.DateTimeField(null=True, blank=True)
    check_in_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    check_in_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    #: How sure the phone was, in metres (the smaller the better).
    check_in_accuracy = models.PositiveIntegerField(null=True, blank=True)
    #: Metres from the company's own location, when the company has one.
    check_in_distance = models.PositiveIntegerField(null=True, blank=True)
    check_out_at = models.DateTimeField(null=True, blank=True)
    check_out_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    check_out_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    check_out_accuracy = models.PositiveIntegerField(null=True, blank=True)
    check_out_distance = models.PositiveIntegerField(null=True, blank=True)
    #: Why there was no location (the phone gave none): the person's own words, for the manager.
    no_location_reason = models.CharField(max_length=250, blank=True)
    # The report.
    outcome = models.CharField(max_length=16, choices=Outcome.choices, blank=True)
    met = models.CharField(max_length=160, blank=True, help_text="Who was met there, and their position.")
    interest = models.CharField(max_length=8, choices=LeadPriority.choices, blank=True)
    summary = models.TextField(blank=True)
    next_step = models.CharField(max_length=250, blank=True)
    next_step_on = models.DateField(null=True, blank=True)
    #: What the manager has to look at, worked out by the server (``b2c.FLAGS``).
    flags = models.JSONField(default=list, blank=True)
    #: Handed to the owner by the manager: only the owner decides it then.
    escalated = models.BooleanField(default=False)
    escalation_note = models.CharField(max_length=500, blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    #: The reason a visit was turned down, or why a flagged one was verified anyway.
    decision_note = models.CharField(max_length=500, blank=True)
    #: The person's objection to a turned-down visit (part 4, the requirements' section 6): once, and the owner decides it
    #: for good. ``appealed_from`` keeps what the first decision said.
    appeal_note = models.CharField(max_length=500, blank=True)
    appealed_at = models.DateTimeField(null=True, blank=True)
    appealed_from = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("person", "status"), name="field_visit_person_status")]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code(FieldVisit, "code", "VIS")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code

    @property
    def minutes(self):
        """How long it lasted, from the two presses; ``None`` until both are there."""
        if self.check_in_at and self.check_out_at:
            return max(0, int((self.check_out_at - self.check_in_at).total_seconds() // 60))
        return None



class CrmStatus(models.TextChoices):
    """Where a lead stands on a CRM sheet: the eight stages of the owner's leads sheet (02/12/2026). A new row is a fresh lead.

    The first five words (09/11/2026) were mapped onto these by migration 0101."""

    FRESH = "fresh", "Fresh lead"
    NO_ANSWER_FRESH = "no_answer_fresh", "No answer - fresh lead"
    FOLLOW_UP = "follow_up", "Follow up"
    MEETING = "meeting", "Meeting"
    FOLLOW_UP_MEETING = "follow_up_meeting", "Follow up after meeting"
    CANCELLED = "cancelled", "Cancellation"
    FOLLOW_UP_NO_ANSWER = "follow_up_no_answer", "Follow up - no answer"
    FOLLOW_UP_10_DAYS = "follow_up_10_days", "Follow up request after 10 days"


class CrmUnitKind(models.TextChoices):
    """What the lead is looking for: a commercial unit (a shop, a clinic, a pharmacy, an office) or a home."""

    COMMERCIAL = "commercial", "Commercial"
    RESIDENTIAL = "residential", "Residential"


class CrmSheet(models.Model):
    """One CRM sheet of the real-estate branch: made by the CRM manager for one CRM person (``crm.py``)."""

    title = models.CharField(max_length=160)
    #: The CRM person who works it and contacts the people on it, from their own WhatsApp number.
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name="crm_sheets")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return self.title


class CrmContact(models.Model):
    """One person on a CRM sheet: a name, a phone, commercial or residential, the project, their feedback and where they stand.
    Contacting them is the row's buttons."""

    sheet = models.ForeignKey(CrmSheet, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    unit_kind = models.CharField(max_length=16, choices=CrmUnitKind.choices, blank=True, default="")
    project = models.CharField(max_length=160, blank=True, default="")
    #: What the lead said after the talk: what they want, their budget, their objections.
    feedback = models.TextField(blank=True, default="")
    status = models.CharField(max_length=24, choices=CrmStatus.choices, default=CrmStatus.FRESH)
    #: When the status last changed: a "call again after 10 days" is due ten days after it.
    status_at = models.DateTimeField(null=True, blank=True)
    #: The chat this person is, once the WhatsApp button opened one (``crm.start_whatsapp``).
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_contacts")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("id",)

    def __str__(self):
        return self.name or self.phone
