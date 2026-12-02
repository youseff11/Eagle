"""The step-by-step guides the help assistant answers from (``helpbot.py``).

Each guide says how to do one thing *in this system*: which menu line to open, which button to press, in what order. The
assistant never answers from general knowledge about translation offices - only from these, so what it says is what the screen
has.

Rules for writing one:

* **Name every button and menu line exactly as the screen draws it, between guillemets** (``«احفظ»``). A test reads every
  name between guillemets and looks it up in the front end's source (and in the forms and settings texts): rename a button and
  the guide that names it fails the gate until it is updated. A name that is not a label (a role, a word) goes without them.
* **A guide is for the roles that can do it.** ``roles`` is who is shown the guide (the owner is ``admin``); ``cap`` adds the
  people who hold a capability of another role (an attendance manager who is not HR). A role that is not listed is never told
  how, and never sees the guide in the list the assistant is given.
* **Nothing here names a client.** A guide talks about codes, never about a person's name, number or address, and says so when
  a role may not know who the client is.
* Both languages, step for step (a test holds the two lists to the same length). Egyptian Arabic, short imperative steps.
"""

from dataclasses import dataclass

from .models import Role

#: Every role but the owner, and every role.
STAFF = (
    Role.OPERATION, Role.TEAM_LEAD, Role.TRANSLATOR, Role.HR, Role.REVIEWER, Role.ACCOUNTING, Role.SALES, Role.CRM,
)
EVERYONE = (Role.ADMIN, *STAFF, Role.SUPPORT)
#: Who has the chats: everybody on the company's rules and technical support.
CHAT = (*STAFF, Role.SUPPORT)
#: The people who work the client mailbox and chat.
CLIENT_DESK = (Role.OPERATION, Role.SALES, Role.ADMIN)


@dataclass(frozen=True)
class Guide:
    id: str
    #: ``(arabic, english)``.
    title: tuple
    roles: tuple
    #: The page the guide starts on, under ``/app`` ("" when it is not one page): the assistant offers a button to it.
    path: str
    #: ``(arabic words, english words)``: how people ask for this, separated by commas.
    keywords: tuple
    #: ``(arabic steps, english steps)``: two lists of the same length.
    steps: tuple
    #: ``(arabic, english)``, or ``("", "")``.
    note: tuple = ("", "")
    #: The ``User`` property that also opens the guide to a person of another role.
    cap: str = ""
    #: Offered as a first question: to every role that can read it (``True``), or only to the roles named.
    starter: object = False

    def shown_to(self, user):
        """Is this guide for this person: their role, or a capability they were given."""
        role = Role.ADMIN if user.is_admin_role else user.role
        if role in self.roles:
            return True
        return bool(self.cap) and bool(getattr(user, self.cap, False))

    def starter_for(self, role):
        """Is this one of the first questions offered to a person of this role."""
        return self.starter is True or (isinstance(self.starter, tuple) and role in self.starter)

    def text(self, lang):
        """The guide as one block of words, in one language."""
        index = 0 if lang == "ar" else 1
        lines = [self.title[index]]
        lines += [f"{number}. {step}" for number, step in enumerate(self.steps[index], start=1)]
        if self.note[index]:
            lines.append(self.note[index])
        return "\n".join(lines)


def _guide(id, roles, path, title, keywords, ar, en, note=("", ""), cap="", starter=False):
    return Guide(
        id=id, roles=tuple(roles), path=path, title=title, keywords=keywords,
        steps=(tuple(ar), tuple(en)), note=note, cap=cap, starter=starter,
    )


GUIDES = (
    # ------------------------------------------------------------------------------------------------------------------
    # Everybody: finding things, attendance, leave, the account, chats, notifications.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "menu-where", EVERYONE, "",
        ("إزاي ألاقي صفحة في السيستم", "How do I find a page"),
        (
            "فين الصفحة، ألاقي صفحة، مش لاقي، مش لاقي الصفحة، القايمة، المنيو، القايمة الجانبية، دور على صفحة، بحث في القايمة",
            "where is the page, find a page, cannot find, menu, sidebar, search the menu, look for a page",
        ),
        [
            "القايمة الجانبية فيها صفحاتك مقسّمة أقسام (زي «الشغل» و«حسابي»). اضغط على اسم القسم يفتح أو يتقفل.",
            "على الموبايل القايمة بتتفتح من زرار القايمة اللي في الشريط اللي فوق.",
            "فوق القايمة خانة بحث: اكتب اسم الصفحة واختارها من النتايج، أو اضغط Ctrl+K من أي مكان في السيستم.",
            "لو صفحة مش ظاهرة في القايمة يبقى مش من صلاحيات دورك.",
        ],
        [
            "The side menu holds your pages in sections (such as «Work» and «My account»). Press a section's name to open or fold it.",
            "On a phone the menu opens from the menu button in the bar at the top.",
            "Above the menu there is a search box: type the page's name and pick it, or press Ctrl+K anywhere in the system.",
            "A page that is not in your menu is not part of your role.",
        ],
        starter=(Role.SUPPORT,),
    ),
    _guide(
        "attendance-checkin", STAFF, "/attendance",
        ("إزاي أسجل حضور", "How do I check in"),
        (
            "حضور، سجل حضور، تسجيل الحضور، اسجل حضوري، بصمة، ابدأ الشغل، دخول الشغل، شاشة الحضور، متأخر، تأخير، سماح",
            "check in, clock in, attendance, punch in, start my shift, late, grace",
        ),
        [
            "أول ما تفتح السيستم في ميعاد شيفتك بتظهر لوحدها شاشة «سجّل حضورك» ومابتتقفلش غير بالتسجيل.",
            "اضغط «تسجيل حضور». لو الشركة مفعّلة فحص الموقع، اسمح للمتصفح يعرف موقعك.",
            "فيه سماح قصير (10 دقايق)؛ بعده التأخير كله بيتحسب وبيتحوّل للـHR وانت بتتبلّغ.",
            "تقدر برضه تسجل من صفحة «حضوري» اللي في قسم «حسابي».",
        ],
        [
            "When you open the system at your shift's time, the screen «سجّل حضورك» appears by itself and stays until you check in.",
            "Press «Check in». If the company checks location, let the browser share where you are.",
            "There is a short grace (10 minutes); after it the whole delay counts, goes to HR, and you are told.",
            "You can also check in from «My attendance» in the «My account» section.",
        ],
        starter=True,
    ),
    _guide(
        "attendance-checkout", STAFF, "/attendance",
        ("إزاي أسجل انصراف", "How do I check out"),
        (
            "انصراف، سجل انصراف، تسجيل الانصراف، خلصت شغل، امشي، نهاية الشيفت، نسيت الانصراف، نسيت أسجل انصراف",
            "check out, clock out, leave work, end of shift, forgot to check out",
        ),
        [
            "افتح «حضوري» من قسم «حسابي».",
            "لما شيفتك يخلص اضغط «تسجيل انصراف».",
            "لو نسيت تسجل انصراف في المهلة اللي بعد نهاية الشيفت، اليوم كله مش بيتحسب.",
        ],
        [
            "Open «My attendance» in the «My account» section.",
            "When your shift ends press «Check out».",
            "If you forget to check out within the window after the shift, the whole day does not count.",
        ],
        starter=True,
    ),
    _guide(
        "attendance-break", STAFF, "/attendance",
        ("إزاي أسجل بريك", "How do I record a break"),
        ("بريك، استراحة، فسحة، غدا، ابدأ بريك، انهي البريك", "break, rest, lunch, start break, end break"),
        [
            "افتح «حضوري» من قسم «حسابي».",
            "لما تبدأ بريك اضغط «ابدأ بريك».",
            "لما ترجع للشغل اضغط «إنهاء البريك».",
        ],
        [
            "Open «My attendance» in the «My account» section.",
            "When your break starts press «Start break».",
            "When you are back press «End break».",
        ],
    ),
    _guide(
        "attendance-extra", STAFF, "/attendance",
        ("إزاي أحسّب أوفرتايم (اكسترا تايم)", "How do I count overtime (extra time)"),
        (
            "اكسترا تايم، أوفرتايم، شغل زيادة، ساعات إضافية، كمل شغل بعد الشيفت، حساب الأوفرتايم",
            "extra time, overtime, extra hours, work after my shift",
        ),
        [
            "لما شيفتك يخلص وعايز تكمّل شغل اضغط «اكسترا تايم» (بتظهر في شاشة نهاية الشيفت وفي «حضوري»).",
            "لما تخلص سجّل «تسجيل انصراف».",
            "الأوفرتايم بيتحسب من وقت ما تضغط الزرار بس، والـHR هي اللي بتعتمده.",
        ],
        [
            "When your shift ends and you want to carry on, press «Extra time» (it is on the end-of-shift screen and in «My attendance»).",
            "When you finish press «Check out».",
            "Overtime counts only from the moment you press the button, and HR approves it.",
        ],
    ),
    _guide(
        "leave-ask", STAFF, "/leave",
        ("إزاي أطلب إجازة", "How do I ask for leave"),
        (
            "إجازة، اطلب إجازة، عايز إجازة، أجازة، إذن، رصيد الإجازات، اسحب طلب إجازة، طلب إجازة",
            "leave, ask for leave, time off, vacation, holiday, leave balance, withdraw a leave request",
        ),
        [
            "من قسم «حسابي» افتح «إجازاتي».",
            "اضغط «اطلب إجازة» واختار النوع والتواريخ واكتب السبب.",
            "اضغط «ابعت الطلب». الطلب بيروح للموارد البشرية (أو لمديرك الأول وبعدها HR لو الشركة مظبطاه كده).",
            "تتابعه تحت «طلباتي»، وتقدر «اسحب» الطلب طول ما هو مستني.",
        ],
        [
            "In the «My account» section open «My leave».",
            "Press «Ask for leave», pick the kind and the dates and write the reason.",
            "Press «Send». The request goes to HR (or to your manager first and then HR, if the company set it so).",
            "You follow it under «My requests», and you can «Withdraw» it while it is waiting.",
        ],
        starter=True,
    ),
    _guide(
        "password-change", EVERYONE, "",
        ("إزاي أغيّر كلمة السر", "How do I change my password"),
        (
            "كلمة السر، باسورد، غيّر الباسورد، غير كلمة السر، نسيت الباسورد، تغيير الباسورد",
            "password, change my password, change password, forgot password",
        ),
        [
            "اضغط على اسمك أو صورتك في الشريط اللي فوق.",
            "اضغط «غيّر كلمة السر».",
            "اكتب «كلمة السر الحالية» و«كلمة السر الجديدة» وبعدها «الجديدة تاني».",
            "اضغط «احفظ كلمة السر».",
        ],
        [
            "Press your name or picture in the bar at the top.",
            "Press «Change password».",
            "Type «Current password», then «New password», then «New password again».",
            "Press «Save password».",
        ],
        note=(
            "ماتكتبش كلمة السر هنا في الشات ده. ولو غلطت في الحالية مرات كتير الباب بيتقفل 15 دقيقة. لو نسيتها خالص كلّم الأدمن.",
            "Never type your password into this chat. Too many wrong tries shut the door for 15 minutes. If you have forgotten it, ask the admin.",
        ),
    ),
    _guide(
        "profile-picture", EVERYONE, "",
        ("إزاي أحط صورة لحسابي", "How do I set my profile picture"),
        (
            "صورة، صورة البروفايل، صورتي، حط صورة، غيّر الصورة، امسح الصورة، بروفايل",
            "picture, profile picture, my photo, change my picture, remove my picture, profile",
        ),
        [
            "اضغط على اسمك أو صورتك في الشريط اللي فوق.",
            "اضغط «ارفع صورة» (أو «غيّر الصورة» لو عندك صورة) واختار الصورة. بتتقص مربعة لوحدها.",
            "لو عايز تشيلها اضغط «احذف الصورة».",
        ],
        [
            "Press your name or picture in the bar at the top.",
            "Press «Upload a picture» (or «Change picture» if you have one) and choose it. It is cropped to a square for you.",
            "To take it off press «Remove picture».",
        ],
    ),
    _guide(
        "language-theme", EVERYONE, "",
        ("إزاي أغيّر اللغة أو الوضع الليلي", "How do I change the language or dark mode"),
        (
            "لغة، اللغة، انجليزي، عربي، وضع ليلي، دارك مود، الوضع الداكن، غيّر اللغة، ثيم",
            "language, english, arabic, dark mode, night mode, theme, switch language",
        ),
        [
            "في الشريط اللي فوق اضغط «عربي» أو «EN» عشان تغيّر لغة السيستم.",
            "زرار القمر/الشمس جنبهم بيبدّل بين الوضع الفاتح والليلي.",
        ],
        [
            "In the bar at the top press «عربي» or «EN» to change the system's language.",
            "The moon/sun button beside them switches between light and dark mode.",
        ],
    ),
    _guide(
        "notifications", EVERYONE, "/notifications",
        ("فين التنبيهات وإزاي أقراها", "Where are my notifications"),
        (
            "تنبيهات، التنبيهات، الجرس، إشعارات، علّم مقروء، علم الكل مقروء، تنبيه جديد",
            "notifications, the bell, alerts, mark as read, mark all read",
        ),
        [
            "الجرس في الشريط اللي فوق عليه رقم التنبيهات اللي لسه ماتقراتش. اضغط عليه.",
            "اضغط «افتح» على أي تنبيه يوديك للصفحة المعنية.",
            "زرار «مقروء» جمب أي تنبيه لسه ماتقراش بيعلّمه هو بس. «علّم الكل مقروء» بيصفّر العداد. «المزيد» بيجيب الأقدم.",
        ],
        [
            "The bell in the bar at the top shows how many notifications are unread. Press it.",
            "Press «Open» on a notification to go to the page it is about.",
            "The «Read» button beside an unread notification marks just that one. «Mark all read» clears the counter. «Load more» brings the older ones.",
        ],
        starter=(Role.SUPPORT,),
    ),
    _guide(
        "chat-send", CHAT, "/chats",
        ("إزاي أبعت رسالة في الشات", "How do I send a chat message"),
        (
            "شات، الشات، ابعت رسالة، كلّم زميل، رسالة لزميل، محادثة، كلم التيم ليدر، ابعت لزميل",
            "chat, send a message, message a colleague, conversation, talk to the team leader",
        ),
        [
            "من قسم «الشغل» افتح «الشات».",
            "اختار التبويب: «الجروبات» أو «الزمايل»، والأوبريشن والـSales عندهم كمان «العملاء».",
            "دوّر على الاسم أو الكود في خانة البحث واضغط على المحادثة.",
            "اكتب في «اكتب رسالة...» واضغط «إرسال».",
        ],
        [
            "In the «Work» section open «Chats».",
            "Pick the tab: «Groups» or «Colleagues»; operation and Sales also have «Clients».",
            "Search the name or code in the search box and press the conversation.",
            "Write in «Write a message...» and press «Send».",
        ],
        starter=(Role.SUPPORT,),
    ),
    _guide(
        "chat-attach", CHAT, "/chats",
        ("إزاي أبعت ملف في الشات", "How do I send a file in a chat"),
        (
            "ملف، ابعت ملف، ارفع ملف في الشات، مرفق، مرفقات، صورة في الشات، ملفات",
            "file, send a file, attach, attachment, upload in a chat, files",
        ),
        [
            "افتح المحادثة من «الشات».",
            "اضغط «إرفاق ملفات» واختار الملف (أو أكتر من ملف).",
            "اضغط «إرسال». في محادثة العميل الملف بيوصل للعميل نفسه، فراجعه قبل ما تبعت.",
        ],
        [
            "Open the conversation from «Chats».",
            "Press «Attach files» and choose the file (or several).",
            "Press «Send». In a client's conversation the file reaches the client, so check it before sending.",
        ],
    ),
    _guide(
        "chat-voice", CHAT, "/chats",
        ("إزاي أبعت رسالة صوتية", "How do I send a voice note"),
        (
            "رسالة صوتية، فويس، صوت، سجل صوت، ريكورد، ميكروفون",
            "voice note, voice message, record audio, microphone",
        ),
        [
            "افتح المحادثة من «الشات».",
            "اضغط «سجّل رسالة صوتية» واسمح للمتصفح يستخدم الميكروفون لو سأل.",
            "اتكلم، وبعدين اضغط «وقّف».",
            "اسمعها («اسمعها قبل ما تبعتها») وبعدين اضغط «ابعت»، أو «إلغاء التسجيل» لو مش عايزها.",
        ],
        [
            "Open the conversation from «Chats».",
            "Press «Record a voice note» and let the browser use the microphone if it asks.",
            "Speak, then press «Stop».",
            "Listen to it («Listen before sending») and press «Send», or «Cancel the recording» if you do not want it.",
        ],
    ),
    _guide(
        "chat-emoji", CHAT, "/chats",
        ("إزاي أحط إيموجي في رسالة", "How do I put an emoji in a message"),
        (
            "ايموجي، إيموجي، سمايل، وش ضاحك، قلب، رموز، استيكر، حط ايموجي، ازاي ابعت ايموجي",
            "emoji, smiley, smile, heart, symbols, put an emoji, send an emoji",
        ),
        [
            "افتح المحادثة من «الشات».",
            "اضغط زرار «إيموجي» اللي جنب خانة الكتابة.",
            "اختار المجموعة من فوق (اللي استخدمتهم، أو وشوش، أو إيدين، أو قلوب، أو شغل) واضغط على الإيموجي. بيتحط عند المؤشر وتقدر تحط أكتر من واحد.",
            "اضغط «إرسال».",
        ],
        [
            "Open the conversation from «Chats».",
            "Press the «Emoji» button beside the box you write in.",
            "Pick a group at the top (recent, faces, hands, hearts or work) and press an emoji. It goes in at the cursor and you can add several.",
            "Press «Send».",
        ],
    ),
    _guide(
        "chat-call", CHAT, "/chats",
        ("إزاي أكلم زميل صوت أو فيديو", "How do I call a colleague"),
        (
            "مكالمة، اتصل بزميل، كلم زميل، مكالمة فيديو، مكالمة صوتية، كول، فيديو كول",
            "call, call a colleague, voice call, video call, ring",
        ),
        [
            "من «الشات» افتح تبويب «الزمايل» واضغط على الزميل.",
            "في أعلى المحادثة اضغط «مكالمة صوتية» أو «مكالمة فيديو».",
            "اسمح للمتصفح بالميكروفون (والكاميرا للفيديو). الزميل بيرن عليه في أي صفحة هو فيها.",
        ],
        [
            "In «Chats» open the «Colleagues» tab and press the colleague.",
            "At the top of the conversation press «Voice call» or «Video call».",
            "Let the browser use the microphone (and the camera for video). Your colleague is rung on whatever page they are on.",
        ],
    ),
    _guide(
        "chat-forward", CHAT, "/chats",
        ("إزاي أحوّل رسايل لشات تاني", "How do I forward messages to another chat"),
        (
            "حوّل رسالة، تحويل رسايل، فورورد، ابعت الرسالة لحد تاني، انقل الرسالة",
            "forward, forward messages, send this message on, move the message",
        ),
        [
            "افتح المحادثة من «الشات» واضغط «تحويل رسايل».",
            "علّم الرسايل اللي عايز تحوّلها واضغط «تحويل لشات».",
            "دوّر على الزميل أو الجروب واختاره (الأوبريشن بيقدر كمان يختار كود عميل: الرسالة وقتها بتوصل العميل على واتساب).",
            "لو عايز اكتب «كلمة مع التحويل (اختياري)» وبعدها اضغط «ابعت».",
            "من شات عميل: الملفات بتروح لأي زميل أو جروب، وكلام العميل بيروح للأوبريشن والأدمن بس. الأدمن بس بيقدر يبعت كلام العميل لأي حد، ومن غير اسم العميل ولا رقمه لمن مالوش حق يعرفهم.",
        ],
        [
            "Open the conversation from «Chats» and press «Forward».",
            "Tick the messages you want to forward and press «Forward».",
            "Search a colleague or a group and pick it (operation can also pick a client code: the message then reaches the client on WhatsApp).",
            "If you like add «Add a note (optional)», then press «Send».",
            "From a client's chat the files go to any colleague or group, and the client's words go to operation and admin only. Only the admin can send a client's words to anybody, without the client's name or number for those who may not know them.",
        ],
    ),
    _guide(
        "chat-group", (Role.OPERATION, Role.TEAM_LEAD, Role.ADMIN), "/chats",
        ("إزاي أعمل جروب شغل", "How do I open a work group"),
        (
            "جروب، اعمل جروب، جروب شغل، جروب جديد، ضيف مترجم في جروب، جروب مع المترجم",
            "group, make a group, work group, new group, add a translator to a group",
        ),
        [
            "من «الشات» افتح تبويب «الجروبات».",
            "اضغط «جروب شغل».",
            "اكتب «اسم الجروب» (لو سبته فاضي بيتسمى بالمترجم والليدر) واختار «الأعضاء».",
            "اضغط «اعمل الجروب».",
        ],
        [
            "In «Chats» open the «Groups» tab.",
            "Press «Work group».",
            "Type the «Group name» (left empty it is named for the translator and the leader) and pick the «Members».",
            "Press «Create».",
        ],
        note=(
            "ده جروب داخلي: مفيش حاجة فيه بتوصل العميل.",
            "This is an internal group: nothing in it reaches a client.",
        ),
    ),
    _guide(
        "chat-mention", (Role.ADMIN, *STAFF), "/chats",
        ("إزاي أنبّه زميل باسمه (منشن)", "How do I mention a colleague by name"),
        (
            "منشن، منشن لحد، نادي على حد باسمه، نبّه حد باسمه، @، تاج، اشارة",
            "mention, tag, @, mention someone, ping someone in the group, notify a colleague in a group",
        ),
        [
            "افتح الجروب من «الشات» (تبويب «الجروبات»).",
            "في صندوق الكتابة اكتب @ أو اضغط زرار «منشن لحد في الجروب»، وهتظهر قايمة بالناس اللي في الجروب.",
            "اكتب أول حروف الاسم عشان تضيّق القايمة، واختار الاسم بالأسهم وبعدها Enter أو بالضغط عليه.",
            "كمّل رسالتك وابعتها: الشخص ده بيوصله إشعار بصوت باسمك، والرسالة بتتلوّن عنده.",
        ],
        [
            "Open the group from «Chats» (the «Groups» tab).",
            "In the message box type @ or press the «Mention someone in the group» button, and a list of the people in the group appears.",
            "Type the first letters of the name to narrow the list, and pick the name with the arrows and Enter, or by tapping it.",
            "Finish your message and send it: that person gets a notification with a sound in your name, and the message stands out for them.",
        ],
        note=(
            "المنشن في الجروبات الداخلية بس. جروب فيه عميل مفيهوش منشن، لأن كلامه بيتبعت للعميل زي ما هو.",
            "Mentions work in internal groups only. A group that reaches a client has none, because what is typed there goes to the client as it is.",
        ),
    ),
    _guide(
        "client-block", CLIENT_DESK, "/chats",
        ("إزاي أحظر عميل (بلوك)", "How do I block a client"),
        (
            "حظر، بلوك، احظر عميل، اعمل بلوك، فك الحظر، فك البلوك، عميل مزعج، سبام، امنع عميل",
            "block, block a client, unblock, ban, spam client, stop a client messaging",
        ),
        [
            "افتح شات العميل من «الشات» (تبويب «العملاء»).",
            "اضغط زرار «حظر» فوق، وأكّد بـ«احظر».",
            "من دلوقتي أي رسالة أو ميل منه بيتشال من غير ما يتسجل ولا حد يتنبّه، وصندوق الكتابة بيتقفل للكل.",
            "عشان ترجّعه افتح نفس الشات واضغط «فك الحظر».",
        ],
        [
            "Open the client's chat from «Chats» (the «Clients» tab).",
            "Press the «Block» button at the top, and confirm with «Block».",
            "From then on any message or e-mail from them is dropped unrecorded and nobody is notified, and the message box is off for everyone.",
            "To lift it, open the same chat and press «Unblock».",
        ],
        note=(
            "اللي العميل بيبعته وهو محظور مابيرجعش بعد فك الحظر.",
            "What the client sends while blocked does not come back after unblocking.",
        ),
    ),
    _guide(
        "chat-translate", CLIENT_DESK, "/chats",
        ("إزاي أترجم رسالة العميل للعربي", "How do I translate a client's message into Arabic"),
        (
            "ترجم، ترجمة، ترجم الرسالة، رسالة بالانجليزي، رسالة أجنبي، عميل أجنبي، مش فاهم الرسالة، عربي",
            "translate, translation, translate a message, foreign client, English message, Spanish, into Arabic",
        ),
        [
            "افتح شات العميل من «الشات» (تبويب «العملاء»).",
            "تحت أي رسالة من العميل مكتوبة بلغة غير العربي هتلاقي «ترجم». اضغط عليه.",
            "الترجمة بتظهر تحت كلامه في نفس الرسالة. اضغط «اخفي الترجمة» عشان تقفلها.",
        ],
        [
            "Open the client's chat from «Chats» (the «Clients» tab).",
            "Under any message from the client that is not in Arabic there is «Translate». Press it.",
            "The translation shows under their words in the same message. Press «Hide translation» to close it.",
        ],
        note=(
            "الترجمة ليك إنت بس عشان تقرا، مابتتبعتش للعميل. الزرار بيظهر بس لما الأدمن يفتح «ترجمة رسايل العملاء» في الإعدادات ويكون مفتاح Claude محفوظ.",
            "The translation is for you to read; it is never sent to the client. The button shows only when the admin turns on «Translating clients' messages» in the settings and a Claude key is saved.",
        ),
    ),
    _guide(
        "contact-support", (Role.ADMIN, *STAFF), "/chats",
        ("إزاي أتواصل مع الدعم الفني", "How do I contact technical support"),
        (
            "الدعم الفني، كلم الدعم، تواصل مع الدعم، عندي مشكلة، مشكلة في السيستم، السيستم مش شغال، مش شغال، بايظ، مساعدة، عطل",
            "technical support, contact support, talk to support, I have a problem, the system is not working, broken, help",
        ),
        [
            "اضغط «المساعد» في الشريط اللي فوق وبعدها «تواصل مع الدعم الفني». بتتفتح محادثة معاه.",
            "اكتب مشكلتك (وقول كنت بتعمل إيه ولقيت إيه) واضغط «إرسال».",
            "أو من «الشات» افتح تبويب «الزمايل» وادوّر على الدعم الفني؛ عليه شارة «دعم فني».",
        ],
        [
            "Press «Assistant» in the bar at the top and then «Contact technical support». A chat with them opens.",
            "Write your problem (what you were doing and what you found) and press «Send».",
            "Or open «Chats», the «Colleagues» tab, and look for technical support; they carry a «Technical support» tag.",
        ],
    ),
    _guide(
        "support-tasks", (Role.SUPPORT,), "/tasks",
        ("إزاي أتابع التاسكات وأتأكد إن كله ماشي", "How do I follow the tasks and check everything is running"),
        (
            "التاسكات، متابعة التاسكات، اتأكد إن كله ماشي، تاسك متأخرة، تاسكات واقفة، حالة التاسك، شوف التاسكات، الدعم الفني",
            "tasks, follow the tasks, check everything is running, late tasks, stuck tasks, task state, look at the tasks, technical support",
        ),
        [
            "من قسم «الشغل» افتح «التاسكات».",
            "الأرقام اللي فوق والتبويبات بيقولوا فين التاسكات؛ والمتأخرة بتبان في حالة الديدلاين.",
            "اضغط «افتح» على تاسك تشوف مين عليها (الأوبريشن والتيم ليدر والمترجم) وحالتها وديدلاينها وسجل التوزيع.",
            "«حالة الفرق» بتوريك مين فاضي ومين مشغول.",
        ],
        [
            "In the «Work» section open «Tasks».",
            "The numbers at the top and the tabs tell you where the tasks are; late ones show in the deadline's state.",
            "Press «Open» on a task to see who has it (operation, team leader, translator), its state, its deadlines and the hand-off history.",
            "«Team status» shows who is free and who is busy.",
        ],
        note=(
            "انت بتتفرج بس: ماتقدرش تعدّل ولا تسلّم ولا تلغي، ومش بتشوف ملفات العميل ولا رسايله ولا اسمه (بتشتغل بالكود).",
            "You only look: you cannot change, deliver or cancel, and you do not see the client's files, messages or name (you work by code).",
        ),
        starter=True,
    ),
    _guide(
        "support-accounts", (Role.SUPPORT,), "/staff-accounts",
        ("إزاي أدخل على حساب موظف أو أغيّر الباسورد بتاعه", "How do I open an employee's account or change their password"),
        (
            "حسابات الموظفين، ادخل على حساب موظف، شوف شاشة الموظف، افتح حسابه، غيّر الباسورد، نسي الباسورد، باسورد جديد، الدعم الفني، موظف جديد، ضيف موظف، اعمل حساب",
            "staff accounts, open an employee's account, see an employee's screen, log in as, change the password, forgot the password, new password, technical support, new employee, add an employee, make an account",
        ),
        [
            "من قسم «الموظفين» افتح «حسابات الموظفين» ودوّر على الموظف بالاسم أو اليوزرنيم.",
            "اضغط «ادخل على حسابه»: السيستم بيفتح بشاشته هو بالظبط (المنيو والصفحات والشاتات).",
            "لما تخلّص اضغط «ارجع لحسابي» في الشريط اللي فوق.",
            "عشان تغيّر الباسورد اضغط «غيّر الباسورد» جنب اسمه، اكتب الجديد مرتين واضغط «احفظ الباسورد».",
            "عشان تعمل موظف جديد اضغط «موظف جديد» فوق، املا بياناته ودوره والباسورد مرتين واضغط «حفظ».",
        ],
        [
            "In the «People» section open «Staff accounts» and look the employee up by name or username.",
            "Press «Open their account»: the system opens on their own screen exactly (the menu, the pages, the chats).",
            "When you are done press «Back to my account» in the bar at the top.",
            "To change the password press «Change password» beside their name, type the new one twice and press «Save password».",
            "To make a new employee press «New staff member» at the top, fill in their details, role and password twice, and press «Save».",
        ],
        note=(
            "وانت جوه حسابه أي حاجة تعملها بتتعمل باسمه، ماعدا الحضور: ده الموظف بيسجّله بنفسه. دخولك متسجّل. الموظف بيتخرج من السيستم لما الباسورد يتغيّر. الموظف الجديد يبقى أي دور ماعدا أدمن أو دعم فني.",
            "Inside their account whatever you do is done in their name, all but attendance, which the employee punches themselves. Your visit is logged. The employee is signed out when the password changes. A new employee can have any role but admin or technical support.",
        ),
    ),
    _guide(
        "performance-board", STAFF, "/hr/performance",
        ("فين لوحة الأداء وترتيب المترجمين", "Where is the performance board"),
        (
            "لوحة الأداء، الأداء، ترتيب المترجمين، مين الأول، لوحة الشرف، الأكتر إنتاجية، إنتاجية",
            "performance board, performance, ranking, top translators, leaderboard, productivity",
        ),
        [
            "من قسم «حسابي» افتح «الأداء».",
            "هتلاقي ترتيب المترجمين بالإنتاجية للشهر. اختار الشهر من فوق.",
        ],
        [
            "In the «My account» section open «Performance».",
            "You will find the translators ranked by productivity for the month. Pick the month at the top.",
        ],
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # The translator.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "tr-accept", (Role.TRANSLATOR,), "/translator",
        ("إزاي أستلم تاسك اتبعتتلي", "How do I accept a task I was sent"),
        (
            "استلام تاسك، استلمت، تاسك جديدة ليا، العداد، عرض تاسك، ارفض تاسك، رفض تاسك، تاسك اتبعتتلي، وافق على التاسك",
            "accept a task, accepted, new task for me, the timer, decline a task, task offered to me",
        ),
        [
            "لما تتبعتلك تاسك بتظهر شاشة «تاسك جديدة ليك» وفيها عداد (حوالي دقيقة).",
            "في «المطلوب منك» شايف اللغتين، ولو التاسك متقسمة على أكتر من مترجم هتلاقي الصفحات اللي عليك. اللغتين من الأوبريشن والصفحات من التيم ليدر ومش بتتغير من عندك. وعدد كلماتك بيكتبه التيم ليدر بعد ما تسلّم وبيظهر هنا.",
            "لو عايز تشوف الملفات الأول اضغط «شوف الملفات والتفاصيل الأول». فتح الصفحة مش استلام والعداد لسه شغال.",
            "اضغط «استلمت» قبل ما العداد يخلص.",
            "لو مش هتقدر اضغط «رفض» واكتب السبب (لازم).",
        ],
        [
            "When a task is sent to you the screen «A task is waiting for you» appears with a timer (about a minute).",
            "«Your part» shows the two languages, and when the task is split between several translators the pages that are yours. The operation set the languages and the team leader the pages, and they do not change from your side. Your number of words is written by the team leader after you hand in, and it shows here.",
            "To see the files first press «See the files and details first». Opening the page is not accepting and the timer keeps running.",
            "Press «Accept» before the timer runs out.",
            "If you cannot take it press «Decline» and write the reason (required).",
        ],
        note=(
            "لو العداد خلص من غير ما ترد بيتخصم من تقييمك.",
            "If the timer runs out with no answer a rating penalty is applied.",
        ),
        starter=True,
    ),
    _guide(
        "tr-work", (Role.TRANSLATOR,), "/translator",
        ("فين شغلي وإزاي أفتح التاسك", "Where is my work and how do I open a task"),
        (
            "شغلي، تاسكاتي، التاسكات الحالية، افتح التاسك، ابدأ تاسك، ابدأ شغل، ابدأ الترجمة، فين التاسك، ملفات العميل، متطلبات العميل، الديدلاين",
            "my work, my tasks, current tasks, open a task, start a task, start translating, client files, requirements, deadline",
        ),
        [
            "من قسم «الشغل» افتح «شغلي».",
            "تحت «التاسكات الحالية» اضغط «افتح التاسك» على التاسك اللي هتشتغل عليه.",
            "في صفحة التاسك نزّل «الملف الأصلي (من العميل)» واقرا «متطلبات العميل» قبل ما تبدأ، وخلّي بالك من الديدلاين اللي فوق.",
            "اشتغل على الملف، ولما تخلص ارفع الترجمة (شوف دليل: إزاي أسلّم الترجمة).",
        ],
        [
            "In the «Work» section open «My work».",
            "Under «Current tasks» press «Open the task» on the one you will work on.",
            "On the task page download the «Original (from the client)» and read the «Client requirements» before you start, and watch the deadline at the top.",
            "Do the work and upload the translation when you finish (see the guide: How do I hand in the translation).",
        ],
        starter=True,
    ),
    _guide(
        "tr-deliver", (Role.TRANSLATOR,), "/translator",
        ("إزاي أسلّم الترجمة (أخلّص التاسك)", "How do I hand in the translation"),
        (
            "سلّم الترجمة، تسليم، خلصت الترجمة، خلصت التاسك، ارفع الترجمة، ارفع ملف الترجمة، خلّص التاسك، ابعت الترجمة",
            "hand in the translation, deliver, finished, finish the task, upload the translation, send the translation",
        ),
        [
            "افتح التاسك من «شغلي».",
            "اضغط «ارفع ملف الترجمة» واختار ملف الترجمة النهائي. بيترفع وبيتبعت في الجروب مع التيم ليدر لوحده.",
            "بعد ما الملف يترفع بتتفتح «خلصت الترجمة»؛ اضغطها.",
            "أكّد بـ«أيوه، خلصت». التيم ليدر بيبدأ مراجعتها.",
        ],
        [
            "Open the task from «My work».",
            "Press «Upload the translation» and choose the final translated file. It is uploaded and posted in the group with your team leader on its own.",
            "Once the file is up «Finished» opens; press it.",
            "Confirm with «Yes, finished». Your team leader starts reviewing it.",
        ],
        note=(
            "«خلصت الترجمة» مابتتفتحش قبل رفع الملف. تقدر كمان تخلّص من الشات: افتح جروب الشغل مع التيم ليدر، اضغط «تحديد ملفات» واختار ملفات الترجمة وبعدها «خلصت التاسك».",
            "«Finished» does not open before the file is uploaded. You can also finish from the chat: open the work group with your team leader, press «Select files», pick the translated files and then «Task done».",
        ),
        starter=True,
    ),
    _guide(
        "tr-extension", (Role.TRANSLATOR,), "/translator",
        ("إزاي أطلب وقت أطول على تاسك", "How do I ask for more time on a task"),
        (
            "وقت أطول، وقت إضافي، تمديد، مد الديدلاين، عايز وقت زيادة، الديدلاين مش هلحق، تأخير التاسك",
            "more time, extra time, extension, extend the deadline, I will not make the deadline",
        ),
        [
            "افتح التاسك من «شغلي».",
            "اضغط «اطلب وقت أطول».",
            "اكتب المدة (يوم / ساعة / دقيقة) واكتب «السبب (اختياري)».",
            "اضغط «ابعت الطلب للتيم ليدر» وانتظر رده؛ الرد بيظهر في صفحة التاسك.",
        ],
        [
            "Open the task from «My work».",
            "Press «Ask for more time».",
            "Write the length (days / hours / minutes) and the «Why (optional)».",
            "Press «Ask the team leader» and wait for the answer; it shows on the task page.",
        ],
        note=(
            "التيم ليدر بيوافق أو بيرفض، والموافقة مابتعدّيش ديدلاين العميل.",
            "The team leader approves or declines, and an approval never goes past the client's deadline.",
        ),
    ),
    _guide(
        "tr-ai-check", (Role.TRANSLATOR,), "/translator",
        ("إزاي أراجع ترجمتي بالـAI قبل التسليم", "How do I check my translation with the AI before handing in"),
        (
            "مراجعة بالذكاء الاصطناعي، تشيك، اتشيك، راجع ترجمتي، فحص الترجمة، ai، الذكاء الاصطناعي، اغلاط الترجمة",
            "ai check, check my translation, review my translation, artificial intelligence, mistakes in my translation",
        ),
        [
            "افتح التاسك من «شغلي».",
            "في كارت «مراجعة الترجمة بالـ AI» اضغط «تشيك». لو مكتوب فيه «متوقفة من الأدمن» يبقى الأدمن مقفلها.",
            "استنى؛ التنبيه بيوصلك أول ما الفحص يخلص وهيقولك الأخطاء ومكانها من غير ما يعدّل الترجمة.",
            "صلّح بنفسك وارفع الملف تاني.",
        ],
        [
            "Open the task from «My work».",
            "In the card «AI translation check» press «Check». If it says «Disabled by admin» the admin has switched it off.",
            "Wait; you are notified when the check finishes. It tells you the mistakes and where they are, without editing the translation.",
            "Fix them yourself and upload the file again.",
        ],
    ),
    _guide(
        "tr-payroll", (Role.TRANSLATOR,), "/payroll",
        ("إزاي أشوف مستحقاتي", "How do I see my payroll"),
        (
            "مستحقات، مستحقاتي، مرتبي، راتبي، الراتب، كشف الحساب، بونص، خصومات، الصافي، كام هاخد",
            "payroll, my pay, my salary, payslip, bonus, deductions, net, how much will I get",
        ),
        [
            "من قسم «حسابي» افتح «مستحقاتي».",
            "اختار الشهر.",
            "هتلاقي «الراتب الأساسي» و«بونص الإنتاج» و«خصومات» و«الصافي»، وكلماتك وأيامك.",
            "«التفاصيل كاملة» بتفتح الحساب بالتفصيل.",
        ],
        [
            "In the «My account» section open «My payroll».",
            "Pick the month.",
            "You will find the «Base salary», «Production bonus», «Deductions» and «Net», with your words and days.",
            "«Full breakdown» opens the full working-out.",
        ],
        note=(
            "الشهر اللي لسه ماتحسبش مابيظهرش لحد ما الحسابات تشغّله.",
            "A month that has not been run yet does not show until accounts computes it.",
        ),
    ),
    _guide(
        "tr-rating", (Role.TRANSLATOR,), "/translator",
        ("إزاي أعرف تقييمي اتخصم منه ليه", "How do I see why my rating dropped"),
        (
            "تقييمي، التقييم، اتخصم من تقييمي، سجل التقييم، نجمة، خصم تقييم",
            "my rating, rating, rating penalty, rating history, stars",
        ),
        [
            "من قسم «الشغل» افتح «شغلي».",
            "اضغط على «سجل التقييم» تلاقي كل خصم وسببه.",
        ],
        [
            "In the «Work» section open «My work».",
            "Press «Rating history» to see every penalty and its reason.",
        ],
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # The client desk: operation and Sales (the owner can do all of it).
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "ops-mail-read", CLIENT_DESK, "/inbox",
        ("إزاي أقرا ميلات العملاء", "How do I read the client mail"),
        (
            "ميل، ميلات، الميلات الواردة، إيميل، اقرا الميل، صندوق البريد، الوارد، ميلات واردة، ميلاتي، فين الميلات",
            "mail, e-mail, inbox, incoming mail, read the mail, where is the mail",
        ),
        [
            "من قسم «الشغل» افتح «ميلات واردة» (الـSales بيفتح «ميلاتي»).",
            "الرقم الأحمر جنب الاسم هو عدد المحادثات اللي لسه ماتفتحتش.",
            "اختار من «الفلتر»: «كل الميلات» أو «اللي أنا استلمتها» أو «محادثات محدش استلمها».",
            "دوّر بالعنوان أو نص الميل أو كود العميل، واضغط على المحادثة وبعدها على الميل عشان يتفتح.",
        ],
        [
            "In the «Work» section open «Incoming mail» (Sales open «My mail»).",
            "The red number beside the name is how many conversations have not been opened.",
            "Pick from the «Filter»: «All mail», «Claimed by me» or «Conversations nobody has claimed».",
            "Search the subject, the text or a client code, press the conversation and then the letter to open it.",
        ],
        starter=True,
    ),
    _guide(
        "ops-mail-fetch", CLIENT_DESK, "/inbox",
        ("إزاي أجيب الميلات الجديدة دلوقتي", "How do I fetch new mail right now"),
        (
            "جيب الميلات، حدّث الميلات، الميل مش بيوصل، ميل جديد مجاش، تحديث الصندوق",
            "fetch mail, refresh the mail, mail not arriving, new mail has not come",
        ),
        [
            "افتح «ميلات واردة» (أو «ميلاتي»).",
            "اضغط «جيب الميلات دلوقتي».",
            "الميلات بتوصل لوحدها كمان؛ لو مكتوب «صندوق البريد مش متظبّط» كلّم الأدمن.",
        ],
        [
            "Open «Incoming mail» (or «My mail»).",
            "Press «Fetch mail now».",
            "Mail also arrives by itself; if it says «The mailbox is not configured» tell the admin.",
        ],
    ),
    _guide(
        "ops-mail-reply", CLIENT_DESK, "/inbox",
        ("إزاي أرد على ميل عميل", "How do I reply to a client's e-mail"),
        (
            "رد على ميل، ارد على العميل، رد، ابعت ميل للعميل، اكتب رد، ريبلاي",
            "reply to an e-mail, answer the client, reply, send the client a mail, write a reply",
        ),
        [
            "افتح المحادثة من «ميلات واردة» (أو «ميلاتي»).",
            "تحت الميلات اكتب ردك في «اكتب ردك هنا…». تقدر «ارفق ملفات» لحد 25 ميجا.",
            "اضغط «ابعت» (أو Ctrl+Enter).",
            "الرد بيظهر تحت «ردّنا»؛ لو فشل بيفضل في الصفحة ومكتوب سبب الفشل.",
        ],
        [
            "Open the conversation from «Incoming mail» (or «My mail»).",
            "Under the letters write your reply in «Write your reply…». You can «Attach files» up to 25 MB.",
            "Press «Send» (or Ctrl+Enter).",
            "The reply shows under «Our reply»; if it fails it stays on the page with the reason.",
        ],
    ),
    _guide(
        "ops-mail-receipt", CLIENT_DESK, "/inbox",
        ("إزاي أأكد للعميل إن ميله وصل (استلمت)", "How do I tell a client their mail arrived"),
        (
            "استلمت الميل، أكد استلام، تأكيد الاستلام، confirmed، استلمت ميل العميل، رد تلقائي بالاستلام",
            "confirm receipt, received the mail, acknowledge the client's mail, confirmed",
        ),
        [
            "افتح المحادثة من «ميلات واردة» (أو «ميلاتي») واضغط على الميل عشان يتفتح.",
            "اضغط «استلمت».",
            "أكّد بـ«ابعت». العميل بيجيله رد فيه كلمة confirmed، واسمك بيظهر على الميل («استلمها»).",
        ],
        [
            "Open the conversation from «Incoming mail» (or «My mail») and press the letter to open it.",
            "Press «Received».",
            "Confirm with «Send». The client gets a reply saying confirmed, and your name shows on the letter («Claimed by»).",
        ],
    ),
    _guide(
        "ops-task-from-mail", (Role.OPERATION, Role.ADMIN), "/inbox",
        ("إزاي أبدأ تاسك جديدة من ميل", "How do I start a task from an e-mail"),
        (
            "ابدأ تاسك، اعمل تاسك، تاسك جديدة، تاسك من ميل، حوّل الميل لتاسك، افتح تاسك، ابدا تاسك، تحويل لتاسك، تاسك جديد",
            "start a task, make a task, new task, task from an e-mail, convert the mail to a task, open a task",
        ),
        [
            "افتح المحادثة من «ميلات واردة» واضغط على الميل اللي فيه الشغل.",
            "علّم الملفات اللي هتروح للمترجم (لو ماعلّمتش حاجة بتروح كلها).",
            "اضغط «تحويل لتاسك».",
            "في الفورم اكتب «كود العميل» و«عنوان التاسك» و«من لغة» و«للغة» و«عدد الكلمات» و«الديدلاين (بتاخده من العميل)» و«الأولوية»، وراجع «متطلبات العميل».",
            "اضغط «اعمل التاسك». بعدها وزّعها على تيم ليدر (شوف دليل: إزاي أبعت التاسك لتيم ليدر).",
        ],
        [
            "Open the conversation from «Incoming mail» and press the letter with the work in it.",
            "Tick the files that go to the translator (nothing ticked means all of them).",
            "Press «Convert to task».",
            "In the form write the «Client code», «Task title», «Source language», «Target language», «Word count», «Deadline (agreed with the client)» and «Priority», and check the «Client requirements».",
            "Press «Create task». Then send it to a team leader (see the guide: How do I send a task to a team leader).",
        ],
        starter=True,
    ),
    _guide(
        "ops-task-from-chat", (Role.OPERATION, Role.ADMIN), "/chats",
        ("إزاي أحوّل رسايل عميل في الشات لتاسك", "How do I turn a client's chat messages into a task"),
        (
            "تاسك من الشات، حوّل رسايل الواتساب لتاسك، تحويل لتاسك، ملفات من الواتساب، تاسك من واتساب",
            "task from a chat, turn WhatsApp messages into a task, convert to task, files from WhatsApp",
        ),
        [
            "من «الشات» افتح تبويب «العملاء» وافتح محادثة العميل بالكود.",
            "اضغط «تحديد ملفات» وعلّم الملفات اللي هتروح للمترجم (تقدر تعلّم من أكتر من رسالة).",
            "اضغط «تحويل لتاسك» وبعدها «كمّل».",
            "كمّل الفورم واضغط «اعمل التاسك».",
        ],
        [
            "In «Chats» open the «Clients» tab and open the client's conversation by its code.",
            "Press «Select files» and tick the files that go to the translator (you can tick from several messages).",
            "Press «Convert to task» and then «Continue».",
            "Complete the form and press «Create task».",
        ],
    ),
    _guide(
        "ops-task-new", (Role.OPERATION, Role.ADMIN), "/tasks/new",
        ("إزاي أعمل تاسك جديدة من غير ميل", "How do I make a task without a message"),
        (
            "تاسك جديدة، اعمل تاسك جديدة، تاسك جديد، فورم التاسك، اضافة تاسك، ضيف تاسك",
            "new task, make a new task, task form, add a task",
        ),
        [
            "افتح «التاسكات» من قسم «الشغل».",
            "اضغط «تاسك جديدة».",
            "املا «كود العميل» و«عنوان التاسك» و«من لغة» و«للغة» و«عدد الكلمات» و«الديدلاين (بتاخده من العميل)» و«الأولوية».",
            "اضغط «اعمل التاسك».",
        ],
        [
            "In the «Work» section open «Tasks».",
            "Press «New task».",
            "Fill the «Client code», «Task title», «Source language», «Target language», «Word count», «Deadline (agreed with the client)» and «Priority».",
            "Press «Create task».",
        ],
        note=(
            "اللغتين (من لغة وللغة) لازم يتكتبوا: التيم ليدر والمترجم بيقروهم من التاسك ومابيكتبوهمش.",
            "Both languages must be written: the team leader and the translator read them off the task and never type them.",
        ),
    ),
    _guide(
        "ops-task-languages", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي أحدد أو أصحح لغة الترجمة على تاسك", "How do I set or correct the language pair of a task"),
        (
            "لغة الترجمة، من لغة وإلى لغة، اللغتين، غيّر اللغة، صحح اللغة، التيم ليدر بيقول اللغة مش متحددة، حدد اللغة",
            "language pair, from language to language, change the language, correct the language, the team leader says the language is not set",
        ),
        [
            "افتح التاسك من «التاسكات».",
            "في كارت «لغة الترجمة» اكتب «من لغة» و«إلى لغة» (كود زي EN أو AR أو الاسم).",
            "اضغط «حفظ اللغة». لو التاسك اتوزعت على مترجمين، اللغتين بتتغير عندهم كمان.",
        ],
        [
            "Open the task from «Tasks».",
            "In the «Language pair» card write «From language» and «To language» (a code like EN or AR, or the name).",
            "Press «Save the languages». If the task was already handed to translators, they read the new pair too.",
        ],
        note=(
            "التيم ليدر مابيقدرش يوزّع التاسك على مترجم قبل ما اللغتين يتحددوا. بعد التسليم للعميل اللغة مابتتغيرش.",
            "The team leader cannot hand the task to a translator before the pair is set. Once the task is delivered the pair no longer changes.",
        ),
    ),
    _guide(
        "ops-assign-lead", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي أبعت التاسك لتيم ليدر", "How do I send a task to a team leader"),
        (
            "وزّع التاسك، assign، اعمل assign لتيم ليدر، ابعت التاسك لليدر، توزيع التاسك، اختار تيم ليدر، تاسك جديدة محتاجة توزيع",
            "assign a task, send the task to the leader, distribute, pick a team leader, new task needs assigning",
        ),
        [
            "افتح «التاسكات» من قسم «الشغل»؛ التاسكات الجديدة بتظهر في «جديدة — محتاجة توزيع».",
            "افتح التاسك.",
            "من «اعمل assign لتيم ليدر» اختار تيم ليدر (قدّام كل اسم online أو offline وعدد تاسكاته).",
            "اضغط «ابعتها للتيم ليدر». بيظهر له عداد قصير عشان يستلم.",
        ],
        [
            "In the «Work» section open «Tasks»; new tasks show under «New — need assigning».",
            "Open the task.",
            "From «Assign a team leader» pick one (each name shows online or offline and their task count).",
            "Press «Send to team leader». A short timer starts for them to accept.",
        ],
        starter=True,
    ),
    _guide(
        "ops-deliver", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي أسلّم الترجمة للعميل", "How do I deliver the translation to the client"),
        (
            "سلّم للعميل، تسليم للعميل، ابعت للعميل، ابعت الشغل للعميل، ابعت الملفات للعميل، سلّم الشغل للعميل، استلمت التاسك، قفل التاسك، التسليم النهائي، ابعت الترجمة للعميل",
            "deliver to the client, send to the client, take over the task, close the task, final delivery",
        ),
        [
            "لما التيم ليدر يخلص المراجعة التاسك بتبقى «التاسك مستنية استلامك». افتحها من «التاسكات» (فلتر «جاهزة للتسليم»).",
            "اضغط «استلمت التاسك» وأكّد «أيوه، استلمتها». مفيش ملف بيروح للعميل قبل كده.",
            "في «الملفات اللي هتتبعت للعميل» علّم الملفات (ملف المترجم معلّم من الأول) واكتب «رسالة للعميل (اختياري)».",
            "اتأكد إن القناة ظاهرة (واتساب أو إيميل)؛ لو مكتوب «مفيش رقم ولا إيميل للعميل» ماينفعش تبعت.",
            "اضغط «ابعت للعميل وسلّم». ولو عايز تقفل من غير ما تبعت حاجة اضغط «قفل التاسك من غير إرسال».",
        ],
        [
            "When the team leader finishes the review the task is «Waiting for you to take it over». Open it from «Tasks» (filter «Ready to deliver»).",
            "Press «I have the task» and confirm «Yes, I have it». No file reaches the client before that.",
            "Under «Files to send to the client» tick the files (the translator's is ticked to begin with) and write a «Message to the client (optional)».",
            "Check the channel shows (WhatsApp or e-mail); if it says «No phone or e-mail on file» you cannot send.",
            "Press «Send to client & close». To close without sending anything press «Close without sending».",
        ],
        starter=True,
    ),
    _guide(
        "ops-deadline", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي أعدّل ديدلاين العميل على تاسك", "How do I change a task's client deadline"),
        (
            "ديدلاين، عدّل الديدلاين، الموعد، غيّر ميعاد التسليم، ديدلاين العميل",
            "deadline, change the deadline, due date, the client's date",
        ),
        [
            "افتح التاسك من «التاسكات».",
            "في «الديدلاين (من العميل)» اكتب المدة من دلوقتي بالأيام والساعات والدقايق.",
            "اضغط «حفظ الديدلاين». سيبها فاضية لو مش عايز تغيّر، وأصفار معناها من غير ديدلاين.",
        ],
        [
            "Open the task from «Tasks».",
            "In «Deadline (from the client)» write the time from now in days, hours and minutes.",
            "Press «Save the deadline». Leave it empty to keep it; zeros mean no deadline.",
        ],
    ),
    _guide(
        "ops-cancel-task", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي ألغي تاسك", "How do I cancel a task"),
        (
            "الغي التاسك، إلغاء تاسك، امسح التاسك، وقف التاسك، كانسل",
            "cancel a task, stop the task, cancel",
        ),
        [
            "افتح التاسك من «التاسكات».",
            "اضغط «إلغاء التاسك».",
            "أكّد بـ«ألغي التاسك».",
        ],
        [
            "Open the task from «Tasks».",
            "Press «Cancel task».",
            "Confirm with «Cancel the task».",
        ],
        note=(
            "الزرار مابيظهرش لو التاسك اتسلّمت أو مش من صلاحيتك تلغيها.",
            "The button does not show if the task was delivered or you may not cancel it.",
        ),
    ),
    _guide(
        "ops-client-codes", (Role.OPERATION, Role.TEAM_LEAD, Role.SALES), "/clients",
        ("إزاي ألاقي عميل بالكود", "How do I find a client by code"),
        (
            "عميل، كود العميل، أكواد العملاء، دوّر على عميل، ملف العميل، تاسكات العميل، بيانات العميل",
            "client, client code, client codes, find a client, client profile, client tasks",
        ),
        [
            "من قسم «الشغل» افتح «أكواد العملاء».",
            "اكتب الكود في «ابحث بالكود…» واضغط «بحث».",
            "اضغط «افتح» على العميل.",
            "هتلاقي «تاسكات العميل» و«المتطلبات والملاحظات».",
        ],
        [
            "In the «Work» section open «Client codes».",
            "Type the code in «Search by code…» and press «Search».",
            "Press «Open» on the client.",
            "You will find the «Client tasks» and the «Requirements & notes».",
        ],
        note=(
            "الأوبريشن والتيم ليدر بيشتغلوا بالكود؛ اسم العميل وأرقامه ظاهرة للأدمن والـSales بس.",
            "Operation and team leaders work by code; the client's name and numbers are shown to the admin and Sales only.",
        ),
    ),
    _guide(
        "ops-requirement", (Role.OPERATION,), "/clients",
        ("إزاي أضيف متطلب أو ملاحظة لعميل", "How do I add a requirement or note to a client"),
        (
            "متطلبات العميل، ضيف متطلب، ملاحظة على العميل، شروط العميل، طلبات العميل",
            "client requirements, add a requirement, note on the client, the client's conditions",
        ),
        [
            "افتح «أكواد العملاء» وادخل على العميل.",
            "في «المتطلبات والملاحظات» اختار «النوع» واكتب «المتطلب».",
            "اضغط «ضيف متطلب». هتظهر للمترجم في صفحة أي تاسك للعميل ده، فاكتب المتطلب نفسه من غير اسم العميل ولا بياناته.",
        ],
        [
            "Open «Client codes» and go into the client.",
            "In «Requirements & notes» pick the «Kind» and write the «Requirement».",
            "Press «Add requirement». The translator sees it on any task of that client, so write the requirement itself, without the client's name or details.",
        ],
    ),
    _guide(
        "ops-team-status", (Role.OPERATION, Role.ADMIN), "/team",
        ("إزاي أعرف مين من الفرق فاضي ومين مشغول", "How do I see which teams are free or busy"),
        (
            "حالة الفرق، مين فاضي، مين مشغول، التيم ليدرز، حالة المترجمين، مين أونلاين، الفرق",
            "team status, who is free, who is busy, team leaders, translator status, who is online",
        ),
        [
            "من قسم «الشغل» افتح «حالة الفرق».",
            "هتلاقي كل تيم ليدر ومترجميه، وحالتهم («نشط دلوقتي» / «فاضيين» / «مشغولين» / «أوفلاين») والتاسك الحالية.",
        ],
        [
            "In the «Work» section open «Team status».",
            "You will see every team leader and their translators, their state («Online now» / «Free» / «Busy» / «Offline») and the current task.",
        ],
    ),
    _guide(
        "ops-client-reply", CLIENT_DESK, "/chats",
        ("إزاي أرد على عميل في الواتساب", "How do I answer a client on WhatsApp"),
        (
            "رد على عميل، واتساب، رد واتساب، ابعت للعميل، رسالة للعميل، شات العميل، كلم العميل",
            "answer a client, WhatsApp, reply on WhatsApp, message the client, client chat, talk to the client",
        ),
        [
            "من «الشات» افتح تبويب «العملاء».",
            "دوّر بكود العميل واضغط على المحادثة.",
            "اكتب في «اكتب رسالتك للعميل...» واضغط «إرسال».",
        ],
        [
            "In «Chats» open the «Clients» tab.",
            "Search the client's code and press the conversation.",
            "Write in «Write your reply to the client...» and press «Send».",
        ],
        note=(
            "واتساب بيسمح بالرد خلال 24 ساعة من آخر رسالة من العميل. لو ظهر «نافذة الـ24 ساعة قفلت» ابعت «رسالة متابعة» ولما العميل يرد تكتب له عادي.",
            "WhatsApp allows a reply within 24 hours of the client's last message. If you see «The 24-hour window is closed» send a «Follow-up message», and once the client answers you write as usual.",
        ),
    ),
    _guide(
        "chat-followup", CLIENT_DESK, "/chats",
        ("إزاي أكمّل مع عميل عدّى على آخر رسالة منه 24 ساعة", "How do I go on with a client after 24 hours since their last message"),
        (
            "24 ساعة، نافذة، النافذة قفلت، رسالة متابعة، متابعة، العميل مابيردش، قالب، تمبليت، مش عارف ابعت للعميل",
            "24 hours, window, window closed, follow-up, follow up, template, client not answering, cannot send to the client",
        ),
        [
            "افتح شات العميل من «الشات» (تبويب «العملاء»).",
            "تحت «نافذة الـ24 ساعة قفلت» اضغط «رسالة متابعة».",
            "اختار «عربي» أو «English»، اتأكد من الكلام واضغط «ابعت».",
            "أول ما العميل يرد، النافذة بتتفتح 24 ساعة جديدة وتكتب له عادي.",
        ],
        [
            "Open the client's chat from «Chats» (the «Clients» tab).",
            "Under «The 24-hour window is closed» press «Follow-up message».",
            "Pick «عربي» or «English», check the words and press «Send».",
            "Once the client answers, the window opens for another 24 hours and you write as usual.",
        ],
        note=(
            "الرسالة متوافق عليها من واتساب وكلامها ثابت، وبتبدأ باسم شركة العميل. بتتبعت مرة واحدة في اليوم لحد ما العميل يرد.",
            "The message is approved by WhatsApp and its words are fixed; it opens with the client's company name. It goes once a day until the client answers.",
        ),
    ),
    _guide(
        "sales-line", (Role.SALES, Role.ADMIN), "/line",
        ("إزاي أظبّط رقمي وإيميلي (خط الـSales)", "How do I set my number and mail (the Sales line)"),
        (
            "رقمي وإيميلي، رقم الواتساب بتاعي، خط المبيعات، عنواني على ميل الشركة، رقم Sales، ظبط رقمي",
            "my number and mail, my WhatsApp number, sales line, my address on the company mailbox",
        ),
        [
            "من قسم «الشغل» افتح «رقمي وإيميلي».",
            "اكتب «رقم الواتساب» زي ما العميل بيكتبه واضغط «حفظ».",
            "«عنوانك على ميل الشركة» بيحدده الأدمن من صفحة الموظف، مش من هنا.",
            "بعد الحفظ أي عميل يكلمك على الرقم أو العنوان ده بيظهر عندك انت بس.",
        ],
        [
            "In the «Work» section open «My number & mail».",
            "Type your «WhatsApp number» as clients dial it and press «Save».",
            "«Your address on the company mailbox» is set by the admin on the staff page, not here.",
            "After saving, any client who writes to that number or address shows up for you only.",
        ],
        starter=True,
    ),
    _guide(
        "sales-sheets", (Role.SALES, Role.ADMIN), "/leads",
        ("إزاي أملا شيت الشركات وأتواصل معاهم", "How do I fill a company sheet and contact the companies"),
        (
            "شيت الشركات، شيتات، ليدز، b2b، شركات ترجمة، أتواصل مع شركة، أبعت واتساب لشركة، أسجل مكالمة، ألزق من جوجل شيت، أرفع اكسيل، أرفع ملف، استيراد، اتواصلت، أعدل خانة، الحالة، الأولوية، قيمة الصفقة",
            "company sheet, sheets, leads, b2b, translation agencies, contact a company, whatsapp a company, log a call, paste from google sheets, contacted, edit a cell, status, priority, deal value",
        ),
        [
            "من قسم «الشغل» افتح «شيتات الشركات» واضغط «افتح» على الشيت اللي المانجر بعتهولك.",
            "ضيف الشركات بـ«شركة جديدة»، أو اضغط «ارفع Excel أو Google Sheet» وارفع ملف Excel أو CSV، أو حط لينك الشيت واضغط «اقرا الشيت» (لازم يبقى مفتوح Anyone with the link)، أو الزق الصفوف، وعدّل أي خانة في الجدول قبل «ضيفهم». الأعمدة بتتعرف بأسمائها، والصف المنسوخ من غير عناوين كل خانة بتتعرف من اللي فيها (الإيميل والرقم واللينك والدولة). صف منسوخ تلزقه في خانة صف موجود بيتوزّع على خاناته.",
            "الشيت شكله زي شيت جوجل بتاع الفريق: دوس على أي خانة واكتب، وبتتحفظ لوحدها أول ما تخرج منها (أو Enter، وEsc يرجّعها). الحالة والأولوية بتختارهم من القايمة اللي في الخانة.",
            "في خانة رقم الهاتف وخانة الواتساب اكتب كل رقم في سطر (Enter). وفي الملاحظات اكتب في «+ ملاحظة جديدة» واضغط Enter: كل ملاحظة بتتسجل لوحدها بتاريخها.",
            "في آخر الصف زرار «ابعت رسالة»: اختار الرقم أو الإيميل، اكتب الرسالة واضغط «ابعت»، والرسالة بتتسجل في الصف لوحدها. مع الإيميل تقدر تضغط «ارفق ملفات» وتختار ملفات أو صور (لحد 10 ملفات و25 ميجا مع بعض)، وتشيل أي واحد قبل ما تبعت.",
            "الشركة اللي لسه ماكلّمتكش على واتساب في آخر 24 ساعة مابيوصلهاش غير الرسالة الافتتاحية: اضغط «ابعت الرسالة الافتتاحية» والشات بيتفتح.",
            "أي رسالة توصل للشركة من رقمك أو إيميلك بتتعلّم في الصف لوحدها بالوقت. المكالمة بتسجّلها انت من «سجّل مكالمة»، ونتيجة آخر مكالمة بتبان في الصف، ولو اخترت «تم التعاقد» الحالة بتبقى «تم التعاقد» لوحدها.",
            "لو كلّمت الشركة من موبايلك أو واتسابك برّه السيستم، غيّر حالتها (زي «call» أو «whatsapp») وهي بتتحسب إنك اتواصلت معاها. وتكبّر وتصغّر الشيت من زرار «كبّر» و«صغّر» فوقه. والشركة اللي بعتلها رسالة قبل كدا تفتح الشات بتاعها من زرار «افتح الشات» في صفها.",
        ],
        [
            "In the «Work» section open «Company sheets» and press «Open» on the sheet your manager sent you.",
            "Add companies with «New company», or press «Upload Excel or Google Sheets» and upload an Excel or CSV file, or paste the sheet's link and press «Read the sheet» (it must be open to anyone with the link), or paste the rows, correcting any cell in the grid before «Add them». Columns are found by their names, and a row copied without its headers has each cell placed by what it holds (the email, the number, the link, the country). A copied row pasted into a cell of an existing row is spread over its cells.",
            "The sheet looks like the team's Google Sheet: click any cell and type; it saves by itself when you leave it (or on Enter; Esc puts it back). Pick the status and the priority from the list in the cell.",
            "In the phone and WhatsApp cells write each number on its own line (Enter). In the notes write in «+ New note» and press Enter: each note is kept on its own with its date.",
            "At the end of the row is «Send a message»: pick the number or the address, write the message and press «Send»; it is marked on the row by itself. With the e-mail you can press «Attach files» and pick files or pictures (up to 10 files and 25 MB together), and take any of them off before sending.",
            "A company that has not written to you on WhatsApp in the last 24 hours gets only the opening message: press «Send the opening message» and the chat opens.",
            "Any message that reaches the company from your number or address marks the row by itself, with the time. A call you log yourself with «Log a call»; the last call's outcome shows on the row, and «Contracted» sets the status to Contracted by itself.",
            "If you called or wrote to the company from your own phone outside the system, set its status (such as «call» or «whatsapp») and it counts as contacted. Make the sheet bigger or smaller with «Zoom in» and «Zoom out» above it. A company you wrote to before opens its chat with «Open the chat» on its row.",
        ],
        note=(
            "واتساب مابيوصّلش لشركة عمرها ما كلمتنا غير الرسالة الافتتاحية المتوافق عليها. أول ما يردّوا تكلمهم عادي من الشات. والشركة اللي تكلّمك أول مرة ومش في أي شيت بتتضاف لوحدها لشيت «شركات كلّمتنا (تلقائي)» بتاعك.",
            "WhatsApp carries nothing to a company that never wrote to us but the approved opening message. Once they answer you write to them as usual from the chat. A company on no sheet that writes to you first is added by itself to your sheet «شركات كلّمتنا (تلقائي)».",
        ),
    ),
    _guide(
        "sales-manager-sheets", (Role.ADMIN,), "/leads",
        ("إزاي أعمل شيت شركات وأديه لـSales", "How do I make a company sheet and give it to a Sales person"),
        (
            "شيت جديد، أعمل شيت، أوزع شركات، أدي شيت لسيلز، مانجر السيلز، أغير السيلز بتاع الشيت، أمسح شيت",
            "new sheet, make a sheet, hand out companies, give a sheet to sales, sales manager, change the sheet's sales person, delete a sheet",
        ),
        [
            "من قسم «الشغل» افتح «شيتات الشركات».",
            "في «شيت جديد» اكتب «اسم الشيت»، واختار «الـSales اللي هياخده»، واضغط «اعمل الشيت». الـSales بيوصله تنبيه.",
            "مانجر السيلز يقدر يختار اسمه هو من «الـSales اللي هياخده» ويعمل شيت لنفسه، ويتواصل مع شركاته من رقمه وإيميله.",
            "تقدر تفتح أي شيت وتشوف مين اتواصلنا معاه وإمتى. التواصل نفسه من رقم وإيميل صاحب الشيت بس.",
            "عشان تغيّر الاسم أو الـSales أو تمسح الشيت: افتحه واضغط «إعدادات الشيت». شيت فيه شركة اتواصلنا معاها مابيتمسحش.",
            "عشان تنقل شركة واحدة لـSales تاني: اضغط «تعديل» على صفها، واختار الشيت من «انقلها لشيت تاني» واضغط «انقل».",
        ],
        [
            "In the «Work» section open «Company sheets».",
            "Under «New sheet» type the «Sheet name», choose the «Sales person» and press «Make the sheet». The Sales person is notified.",
            "The Sales manager may choose their own name under «Sales person» to make a sheet for themselves, and contact its companies from their own number and address.",
            "You can open any sheet and see who was contacted and when. The contacting itself is from the sheet owner's number and address only.",
            "To rename it, give it to another Sales person or delete it: open it and press «Sheet settings». A sheet with a contacted company is not deleted.",
            "To move one company to another Sales person: press «Edit» on its row, choose the sheet under «Move it to another sheet» and press «Move».",
        ],
        cap="is_sales_manager",
    ),
    _guide(
        "sales-follow-ups", (Role.SALES, Role.ADMIN), "/leads",
        ("فين متابعاتي النهارده والمتأخرة", "Where are my follow-ups for today and the overdue ones"),
        (
            "متابعة، متابعات، فولو اب، follow up، متأخرة، المتابعة الجاية، تذكير، مين رد، ردوا علينا، شركات مردتش",
            "follow-up, follow-ups, overdue, next follow-up, reminder, who answered, they answered, companies that did not reply",
        ),
        [
            "حدد «المتابعة الجاية» للشركة من «تعديل» على صفها أو وانت بتسجّل المكالمة.",
            "كل يوم الساعة 9 الصبح بيوصلك تنبيه بعدد متابعاتك النهارده والمتأخرة.",
            "افتح «شيتات الشركات»: فوق خالص «متابعاتك النهارده والمتأخرة»، وكل واحدة جنبها «افتح الشيت».",
            "المتابعة بتبقى «اتعملت» لوحدها أول ما تبعتلهم رسالة أو تسجّل مكالمة في يومها أو بعده. ردّهم هم مابيقفلهاش.",
            "جوه الشيت اختار من «اعرض»: «متابعة النهارده أو متأخرة» أو «ردّوا علينا» أو «لسه مردّوش» (اتواصلنا ومارجعش منهم حاجة) أو «لسه ماتواصلناش» أو «المهتمين» (آخر مكالمة معاهم نتيجتها «مهتم») أو «طلبوا عرض سعر» أو «تم التعاقد» أو «أرقام أرضي» (رقم مصري أرضي، كلّمه بدل الواتساب).",
        ],
        [
            "Set the company's «Next follow-up» from «Edit» on its row, or while logging a call.",
            "Every day at 9 in the morning a notice tells you how many follow-ups are due today and overdue.",
            "Open «Company sheets»: at the top is «Your follow-ups: today and overdue», each with «Open the sheet».",
            "A follow-up turns «Done» by itself once you message them or log a call on its day or after. Their own answer does not close it.",
            "Inside a sheet choose under «Show»: «Follow-up due or overdue», «They answered», «No answer yet» (reached, nothing back), «Not contacted yet», «Interested» (the last call's outcome was «Interested»), «Asked for a quotation», «Contracted» or «Landline numbers» (an Egyptian fixed line: call it, WhatsApp cannot reach it).",
        ],
        note=(
            "المانجر بيشوف متابعات الفريق كله، ومين صاحب كل واحدة، ومتابعات شيته هو لو عمل شيت لنفسه.",
            "The Sales manager sees the whole team's follow-ups, and whose each one is, and those of their own sheet if they made one for themselves.",
        ),
    ),
    _guide(
        "sales-duplicates", (Role.SALES, Role.ADMIN), "/leads",
        ("إزاي أمسح الصفوف المكررة في الشيت", "How do I delete the duplicate rows on a sheet"),
        (
            "مكرر، المكرر، صفوف مكررة، شركة متكررة، اتكررت مرتين، نفس الرقم، نفس الايميل، امسح المكرر، الرقم ده مكرر، ابحث عن رقم، امسح صف، مش مجال ترجمة، duplicate، duplicates",
            "duplicate, duplicates, duplicate rows, same company twice, same number, same e-mail, delete duplicates, remove copies, is this number there twice, delete a row",
        ),
        [
            "افتح الشيت واضغط «الصفوف المكررة».",
            "هتطلعلك كل شركة موجودة أكتر من مرة (نفس الرقم أو الإيميل أو اسم الشركة) في مجموعة، ومكتوب جنبها اتكررت بإيه.",
            "في كل مجموعة اختار من «يفضل» الصف اللي هيفضل، وشيل علامة «امسح» من أي صف مش مكرر فعلًا.",
            "اضغط «امسح» تحت المجموعة، أو «امسح كل المكرر» مرة واحدة.",
            "عايز تعرف رقم أو شركة مكررة ولا لا؟ اكتب الرقم أو الاسم في البحث فوق: كل صف بيطلع مكتوب جنبه إنه مكرر ومع كام صف، أو «مش مكرر».",
            "صف مش مكرر وعايز تمسحه (مثلًا طلع مش مجال ترجمة)؟ دوّر عليه واضغط «امسح الصف» وبعدها «أكّد المسح».",
        ],
        [
            "Open the sheet and press «Duplicate rows».",
            "Every company that is on it more than once (the same number, e-mail or company name) shows in a group, with what they share.",
            "In each group pick under «Stays» the row that stays, and untick «Delete» on any row that is not really a copy.",
            "Press «Delete» on the group, or «Delete all duplicates» at once.",
            "To know whether a number or a company is there twice, type it in the search on top: each row found says it is there twice (and in how many rows), or «Not twice».",
            "To delete a row that is not a copy (a company that turned out to be no translation work), find it and press «Delete the row», then «Confirm delete».",
        ],
        note=(
            "مفيش حاجة بتضيع: ملاحظات الصف اللي اتمسح وسجله وعروض أسعاره بتتنقل للصف اللي فضل، والخانة الفاضية فيه بتاخد اللي كان في المكرر. "
            "الشركة اللي اتواصلنا معاها مابتتمسحش بـ«امسح الصف»: غيّر حالتها لـLost.",
            "Nothing is lost: the deleted row's notes, timeline and quotations move to the row that stays, and an empty cell of it takes what the copy had. "
            "A company already contacted is not deleted with «Delete the row»: set it to Lost.",
        ),
    ),
    _guide(
        "b2c-sales-type", (Role.ADMIN,), "/hr/employees",
        ("إزاي أخلي Sales يشتغل B2C أونلاين أو ميداني", "How do I make a Sales person B2C online or field"),
        (
            "b2c، بي تو سي، سيلز ميداني، سيلز اونلاين، نوع شغل السيلز، شركات مصر، شركات جوه مصر، زيارات، مانجر b2c",
            "b2c, field sales, online sales, kind of sales work, companies in egypt, local companies, visits, b2c manager",
        ),
        [
            "افتح ملف الموظف من «الموظفين».",
            "من «شغل الـSales بتاعه» اختار: B2B (شركات برا مصر)، أو B2C أونلاين (شركات جوه مصر بالتليفون والرسايل)، أو B2C ميداني (بينزل الشركات ويأكد كل زيارة بمكانه).",
            "عشان يبقى مانجر فريق B2C: علّم «مانجر Sales» واختار له نوع B2C. هو اللي بيعمل شيتات B2C ويديها لفريقه ويعتمد الزيارات.",
            "احفظ. القايمة بتاعته بتتغيّر لوحدها: B2C بيشوف «شيتات B2C»، والميداني ومانجر B2C بيشوفوا «الزيارات» كمان.",
        ],
        [
            "Open the person's file from «الموظفين».",
            "Under «شغل الـSales بتاعه» choose B2B (companies abroad), B2C online (companies in Egypt, by phone and messages) or B2C field (visits the companies and confirms each visit with their place).",
            "To make them the B2C team's manager: tick «مانجر Sales» and choose a B2C kind. They make the B2C sheets, give them to the team and verify the visits.",
            "Save. Their menu changes by itself: B2C people see «B2C sheets», and the field people and the B2C manager see «Visits» too.",
        ],
        note=(
            "الشيت بيتدّي لفريقه بس: شيت B2C مابيروحش لـSales B2B ولا العكس. والتارجت والإعدادات (220 زيارة، 100 متر) من «الإعدادات و AI» في «المبيعات (B2C) والزيارات».",
            "A sheet goes to its own team only: a B2C sheet never goes to a B2B Sales person nor the other way round. The target and the rules (220 visits, 100 m) are in «Settings & AI» under «Sales (B2C) and visits».",
        ),
    ),
    _guide(
        "b2c-sheets", (Role.ADMIN,), "/b2c",
        ("إزاي أشتغل على شيت B2C", "How do I work on a B2C sheet"),
        (
            "شيت b2c، شركات مصر، المحافظة، العنوان، اللوكيشن، لينك جوجل ماب، خسرناه، سبب الخسارة، تفاوض، مستنيين رده، متابعة بعدين، جمعنا الطلب",
            "b2c sheet, egypt companies, governorate, address, location, google maps link, lost, lost reason, negotiation, waiting, follow-up later, requirement collected",
        ),
        [
            "من قسم «الشغل» افتح «شيتات B2C» واضغط «افتح» على الشيت بتاعك.",
            "الشيت زي شيت B2B: «شركة جديدة» أو «ارفع Excel أو Google Sheet»، وكل خانة بتتحفظ أول ما تخرج منها. فيه كمان «المحافظة» و«العنوان» و«اللوكيشن».",
            "في «اللوكيشن» الزق لينك الشركة الطويل من Google Maps أو الإحداثيات (رقمين بينهم فاصلة، من Google Maps لما تضغط على المكان). اللينك المختصر مابيقولش المكان.",
            "الحالة: لما تختار «خسرناه» بيسألك «سبب الخسارة»، ولما تختار «مستنيين رده» أو «متابعة بعدين» بيسألك «المتابعة الجاية». من غيرهم مابيتحفظش.",
            "التواصل بالرسايل والمكالمات زي B2B بالظبط من آخر الصف.",
        ],
        [
            "In the «Work» section open «B2C sheets» and press «Open» on your sheet.",
            "It works like a B2B sheet: «New company» or «Upload Excel or Google Sheets», and each cell saves when you leave it. It also has «Governorate», «Address» and «Location».",
            "In «Location» paste the company's long Google Maps link or its coordinates (two numbers with a comma, from Google Maps when you press the place). A short link does not say where the place is.",
            "The stage: «خسرناه» asks «Why it was lost», and «مستنيين رده» or «متابعة بعدين» ask the «Next follow-up». Without them nothing is saved.",
            "Messages and calls work exactly as on B2B, from the end of the row.",
        ],
        cap="is_b2c_sales",
    ),
    _guide(
        "b2c-visits", (Role.ADMIN,), "/b2c/visits",
        ("إزاي أسجّل زيارة لشركة وأأكد إني رحت", "How do I record a visit to a company and prove I went"),
        (
            "زيارة، زيارات، وصلت، خلصت، لوكيشن، اثبات الزيارة، اكد اني رحت، ميداني، تارجت الزيارات، 220 زيارة، الزيارة اترفضت",
            "visit, visits, i arrived, i am done, location, prove the visit, field, visits target, 220 visits, visit turned down",
        ),
        [
            "اعمل الزيارة: من زرار «زيارة» في آخر صف الشركة في الشيت، أو من «الزيارات» ثم «زيارة جديدة»، وبعدين «اعمل الزيارة».",
            "وانت عند الشركة افتح «الزيارات» واضغط «وصلت». الموبايل بيسألك تسمح باللوكيشن: اسمح. مكانك بيتاخد مرة واحدة بس مع الضغطة.",
            "وانت ماشي اضغط «خلصت»، اكتب «نتيجة الزيارة» و«ملخص المقابلة» والخطوة الجاية، واضغط «خلصت، ابعتها». الزيارة بتروح للمانجر.",
            "لو الموبايل مادّاش لوكيشن اكتب السبب واضغط «ابعت من غير لوكيشن»، والمانجر هيراجعها.",
            "فوق الصفحة «التارجت»: الزيارات المعتمدة من التارجت، وبيقل بأيام الإجازة المعتمدة.",
        ],
        [
            "Plan the visit: with «Visit» at the end of the company's row on the sheet, or from «Visits» then «New visit», then «Plan the visit».",
            "At the company open «Visits» and press «I arrived». The phone asks to allow the location: allow it. Your place is read once, at the press only.",
            "On leaving press «I am done», write «How it went» and «What was said» and the next step, and press «Done, send it». The visit goes to the manager.",
            "If the phone gives no location write why and press «Send without a location»; the manager reviews it.",
            "At the top is «The target»: your verified visits against the target, lowered by approved leave days.",
        ],
        note=(
            "لازم تبقى قريب من الشركة (100 متر في الإعدادات). البعيد أو اللوكيشن المش دقيق بيروح للمانجر بملاحظة، ومفيش زيارة بتتعتمد لوحدها. مفيش أي تتبع لمكانك غير الضغطتين دول.",
            "You must be near the company (100 m in the settings). A far press or an unsure location goes to the manager flagged, and no visit is verified by itself. Nothing follows your place but those two presses.",
        ),
        cap="is_field_sales",
    ),
    _guide(
        "b2c-visits-approve", (Role.ADMIN,), "/b2c/visits",
        ("إزاي أعتمد زيارات الفريق أو أرفضها", "How do I verify or turn down the team's visits"),
        (
            "اعتماد الزيارات، اعتمد زيارة، ارفض زيارة، زيارة بعيدة، زيارة مشكوك فيها، حولها للمالك، اعتمد السليمة، مراجعة الزيارات",
            "verify visits, approve a visit, reject a visit, far visit, doubtful visit, hand to the owner, verify the clean ones, review visits",
        ),
        [
            "افتح «الزيارات»: كل زيارة عليها مكان الضغطتين، والبُعد عن الشركة، ودقة اللوكيشن، والتقرير، والملاحظات لو فيه.",
            "الزيارة السليمة اضغط «اعتمد». اللي عليها ملاحظة (بعيدة، لوكيشن مش دقيق، من غير لوكيشن) لازم تكتب ليه هتعتمدها.",
            "«ارفض» محتاج سبب، والسبب بيوصل للـSales في تنبيه.",
            "الزيارة المشكوك فيها اضغط «حوّلها للمالك» واكتب ليه: المالك بس اللي يقرر فيها بعد كده.",
            "الزيارات اللي مفيش عليها أي ملاحظة تعتمدهم مرة واحدة من زرار اعتمد السليمة اللي فوق.",
        ],
        [
            "Open «Visits»: each visit shows where both presses were, how far from the company, how sure the location was, the report and any flags.",
            "A clean visit: press «Verify». A flagged one (far, not precise, no location) needs why you verify it.",
            "«Turn down» needs the reason, and the Sales person is told it.",
            "A doubtful visit: press «Hand it to the owner» and write why: only the owner decides it after that.",
            "The visits with no flag at all are verified in one go with the button at the top.",
        ],
        note=(
            "محدش بيعتمد زيارته هو. والشركة اللي مالهاش لوكيشن بتاخد مكان أول زيارة معتمدة ليها، فالزيارات اللي بعدها بتتقاس عليه.",
            "Nobody decides their own visit. A company with no location takes the place of its first verified visit, so later visits are measured against it.",
        ),
        cap="runs_b2c",
    ),
    _guide(
        "b2c-performance", (Role.ADMIN,), "/b2c/performance",
        ("فين أرقام B2C وأداء الفريق", "Where are the B2C numbers and the team's performance"),
        (
            "اداء b2c، ارقام b2c، مؤشرات، kpi، نسبة الكسب، تحويل الزيارات، تحقيق التارجت، الالتزام بالمتابعات، مصدر العملاء، المحافظات، تصدير، csv، اكسيل",
            "b2c performance, b2c numbers, kpis, win rate, lead conversion, visit achievement, follow-up compliance, lead source, governorates, export, csv, excel",
        ),
        [
            "من قسم «الشغل» افتح «أداء B2C».",
            "اختار الفترة من فوق، وصفّي بالـSales أو المصدر أو المحافظة لو عايز.",
            "كل نسبة مكتوب جنبها هي متحسبة من كام على كام. النسبة اللي مفيش حاجة تتقسم عليها مكتوب عليها «مش متقاس».",
            "تحت فيه المراحل دلوقتي، والشركات الجديدة حسب المصدر، والمحافظات، و«شركات لسه محدش كلمها» و«متابعات متأخرة»، وكل شركة جنبها «افتح الشيت».",
            "عشان تاخد الجدول على Excel اضغط «نزّل CSV»: بينزل بنفس الفترة والفلتر.",
        ],
        [
            "In the «Work» section open «B2C performance».",
            "Choose the period at the top, and narrow it by Sales person, source or governorate if you want.",
            "Each rate shows what it is made of. A rate with nothing to divide by reads «Not measured».",
            "Below are the stages now, the new leads by source, the governorates, «Companies nobody has contacted» and «Overdue follow-ups», each company with «Open the sheet».",
            "To take the table to Excel press «Download CSV»: it has the same period and filters.",
        ],
        note=(
            "الـSales بيشوف أرقامه هو بس. مانجر B2C والمالك بيشوفوا الفريق كله. الملف فيه أسماء الـSales بس، من غير أسماء شركات.",
            "A Sales person sees their own numbers only. The B2C manager and the owner see the whole team. The file holds the Sales people's names only, never a company's.",
        ),
        cap="is_b2c_sales",
    ),
    _guide(
        "commissions", (Role.ADMIN,), "/commissions",
        ("إزاي أحدد عمولة السيلز على الصفقة وأعتمدها وأصرفها", "How do I set, approve and pay the Sales commission on a deal"),
        (
            "عمولة، عمولات، نسبة العمولة، صفقة، ديل، قيمة الصفقة، اعتماد العمولة، صرف العمولة، اتنين على نفس الصفقة، عمولة كل واحد، commission",
            "commission, commissions, commission rate, deal, deal value, approve a commission, pay a commission, two people on one deal, each one's commission",
        ),
        [
            "من قسم «الحسابات» افتح «العمولات».",
            "أي شركة الـSales يخليها «تم التعاقد» بتظهر هنا لوحدها كصفقة بتفاصيلها: الشركة والمسؤول وعرض السعر وقيمة الصفقة والفاتورة ومين قفلها، وبيوصلك تنبيه.",
            "اضغط «ظبّط الصفقة»: صحّح قيمة الصفقة والعملة لو محتاجة، واختار الفاتورة لو ماتربطتش لوحدها، وقدام كل Sales اكتب عمولته في الميه من قيمة الصفقة. لو أكتر من واحد اضغط «ضيف Sales» واكتب لكل واحد نسبته، واضغط «احفظ الصفقة».",
            "النسبة الفاضية بتتحسب بنسبة الموظف أو «النسبة العامة» اللي في «نسب العمولة».",
            "العمولة بتستحق لما العميل يدفع الفاتورة كلها، وساعتها بيظهر زرار «اعتمد». بعد ما تصرفها اضغط «اتصرفت»، والموظف بيوصله تنبيه. لو اعتمدت بالغلط اضغط «رجّعها».",
            "لو الشركة اتعلّمت «تم التعاقد» بالغلط اضغط «الغي الصفقة». والفاتورة اللي اتعملت بالإيد من غير شيت بتظهر في «فواتير مش على صفقة»: اربطها من «ظبّط الصفقة» أو اضغط «اعمل صفقة منها».",
        ],
        [
            "In the «Accounts» section open «Commissions».",
            "Any company a Sales person marks «Contracted» shows here by itself as a deal with its details: the company, the contact, the quotation, the deal value, the invoice and who closed it, and you are notified.",
            "Press «Set up the deal»: correct the deal value and currency if needed, choose the invoice if it was not linked by itself, and beside each Sales person write their commission in percent of the deal value. For several people press «Add a Sales person» and write each one's percent, then press «Save the deal».",
            "An empty percent counts at the person's own rate or the «Company rate» under «Commission rates».",
            "A commission is due once the client pays the whole invoice, and then «Approve» appears. Once you pay it press «Paid», and the person is notified. Approved by mistake? Press «Take back».",
            "A company marked «Contracted» by mistake? Press «Cancel the deal». An invoice made by hand, off the sheets, shows under «Invoices on no deal»: link it under «Set up the deal» or press «Make a deal of it».",
        ],
        note=(
            "انت بس اللي بتحدد وتعتمد وتصرف. بعد الاعتماد المبلغ بيتثبت، فلو غيّرت النسبة أو القيمة بعدها مابيتغيرش. العمولة للفريقين B2B وB2C.",
            "You alone set, approve and pay. Approving fixes the amount, so a rate or value changed afterwards does not change it. Commissions are for both teams, B2B and B2C.",
        ),
    ),
    _guide(
        "usage-months", (Role.ADMIN, Role.SUPPORT), "/admin/usage-months",
        ("دفعنا كام للاشتراكات كل شهر", "What did the subscriptions cost each month"),
        (
            "سجل الدفع، فواتير الاشتراكات، دفعنا كام، الشهر اللي فات، استهلاك كل شهر، رندر، نيون، ميتا، واتساب، كلود، باني، اشتراك",
            "payment history, subscription bills, what did we pay, last month, monthly usage, render, neon, meta, whatsapp, claude, bunny, subscription",
        ),
        [
            "من قسم «الحسابات» افتح «سجل الدفع».",
            "كل سطر شهر، وكل عمود اشتراك: Render وNeon وواتساب (Meta) وClaude وBunny، وآخر عمود إجمالي الشهر. الشهر الحالي فوق، ورقمه لحد آخر مرة لوحة الاستهلاك بتاعة الأدمن اتقرت.",
            "أول ما الشهر يخلص بيتقفل لوحده برقمه كله. ≈ قبل الرقم يعني تقدير. «مش متقاس» يعني مافيش رقم نعرفه، و«مش متربط» يعني مفتاحه مش محطوط، و«مش متاح» يعني الشركة ماردّتش.",
        ],
        [
            "In the «Accounts» section open «Payment history».",
            "Each row is a month and each column a subscription: Render, Neon, WhatsApp (Meta), Claude and Bunny, with the month's total last. This month is on top, as of the last time the admin's usage panel was read.",
            "A month that is over closes by itself with its whole figure. ≈ before a figure means an estimate. «Not measured» means there is no figure to know, «Not linked» that its key is not saved, and «Unavailable» that the company did not answer.",
        ],
        note=(
            "Bunny بيقول فاتورة الشهر الحالي بس، فشهره بيتقفل بآخر رقم اتقرا فيه. Claude بيتعد من مكالمات السيستم نفسه، وRender تقدير من الخطط.",
            "Bunny tells this month's bill only, so its month closes with the last figure read during it. Claude is counted from the product's own calls, and Render is estimated from the plans.",
        ),
    ),
    _guide(
        "my-commissions", (Role.SALES,), "/commissions",
        ("فين عمولاتي", "Where are my commissions"),
        (
            "عمولتي، عمولاتي، العمولة بتاعتي، امتى العمولة تتصرف، عمولة اتصرفت، صفقاتي",
            "my commission, my commissions, when is my commission paid, commission paid, my deals",
        ),
        [
            "من قسم «الشغل» افتح «عمولاتي».",
            "كل شركة بتخليها «تم التعاقد» بتبقى صفقة هنا بتفاصيلها، وتحتها سطرك: نسبتك والمبلغ وحالته.",
            "المالك بيحدد نسبتك من قيمة الصفقة، والعمولة بتستحق لما العميل يدفع الفاتورة كلها، والمالك بيعتمدها ويصرفها، وبيوصلك تنبيه لما تتصرف.",
            "لو العميل دفع كله أو جزء أو لسه، اضغط «سجّل دفع العميل» واختار الحالة واكتب المبلغ، والمالك بيوصله تنبيه. ده بلاغ بس، والعمولة بتستحق لما الحسابات تسجّل دفع الفاتورة كلها.",
            "لو الشركة لغت التعاقد اضغط «الشركة لغت التعاقد» واكتب السبب لو حابب: الصفقة بتتلغى وتختفي من قايمتك والمالك بيوصله تنبيه. ماينفعش بعد ما العمولة تتعتمد، ساعتها كلّم المالك.",
        ],
        [
            "In the «Work» section open «My commissions».",
            "Each company you mark «Contracted» becomes a deal here with its details, and your line under it: your percent, the amount and where it stands.",
            "The owner sets your percent of the deal's value; a commission is due once the client pays the whole invoice; the owner approves and pays it, and you are notified when it is paid.",
            "If the client paid all, part or nothing yet, press «Record the client's payment», choose which and write the amount; the owner is notified. It is only a report: the commission is due once Accounting records the whole invoice as paid.",
            "If the company withdrew from the contract press «The company withdrew» and write the reason if you like: the deal is cancelled and leaves your list, and the owner is notified. Not possible once the commission is approved: ask the owner then.",
        ],
    ),
    _guide(
        "price-list", (Role.ADMIN,), "/price-list",
        ("إزاي أعمل قايمة الأسعار وحدود الخصم", "How do I make the price list and the discount limits"),
        (
            "قايمة الاسعار، الاسعار، سعر الكلمة، اصدار جديد، حد الخصم، حدود الخصم، خصم كبير، price list",
            "price list, prices, price per word, new version, discount limit, discount limits, big discount",
        ),
        [
            "من قسم «الشغل» افتح «قايمة الأسعار».",
            "اضغط «عدّل القايمة»: كل سطر خدمة ووحدة وعملة وسعر، وزوج اللغات لو السعر لزوج معيّن (زي EN>AR) أو سيبه فاضي لأي زوج. «ضيف سعر» لسطر جديد.",
            "اضغط «احفظ كإصدار جديد». الإصدار القديم بيفضل زي ما هو، وكل عرض سعر بيتسجّل عليه الإصدار اللي اتسعّر منه.",
            "في «حدود الخصم» اكتب حد الـSales وحد المانجر واضغط «احفظ الحدود». الخصم بيتحسب على سعر القايمة، فالسعر الأقل منها خصم برضه.",
        ],
        [
            "In the «Work» section open «Price list».",
            "Press «Edit the list»: each line is a service, a unit, a currency and a price, with the pair if the price is for one pair (like EN>AR) or empty for any pair. «Add a price» adds a line.",
            "Press «Save as a new version». The old version stays as it was, and each quotation keeps the version it was priced from.",
            "Under «Discount limits» write the Sales person's and the manager's limits and press «Save the limits». The discount is measured against the list price, so a lower price counts as discount too.",
        ],
    ),
    _guide(
        "discount-approve", (Role.ADMIN,), "/price-list",
        ("إزاي أعتمد خصم أكبر من حد الـSales", "How do I approve a discount beyond a Sales person's limit"),
        (
            "اعتماد الخصم، خصم مستني، الخصم اترفض، العرض مش بيتبعت، اعتمد الخصم",
            "approve a discount, discount waiting, discount turned down, quotation will not send",
        ),
        [
            "لما عرض سعر يبقى تحت القايمة أكتر من حد صاحبه، بيوصلك تنبيه والعرض مابيتبعتش.",
            "افتح «قايمة الأسعار»: فوق «خصومات مستنية اعتمادك»، وكل عرض جنبه سعره وسعر القايمة وتحت القايمة بكام.",
            "اضغط «اعتمد الخصم»، أو «ارفض» واكتب السبب. الـSales بيوصله القرار، والعرض المعتمد يقدر يبعته.",
        ],
        [
            "When a quotation is further under the list than its maker's limit, you are notified and it cannot be sent.",
            "Open «Price list»: at the top is «Discounts waiting for your approval», each with its price, the list price and how far under it is.",
            "Press «Approve the discount», or «Turn down» and write why. The Sales person is told, and an approved quotation may be sent.",
        ],
        note=(
            "المانجر بيعتمد لحد حده هو، والأكبر منه المالك بس. ومحدش بيعتمد عرضه هو.",
            "The manager approves up to their own limit; beyond it only the owner. Nobody approves their own quotation.",
        ),
        cap="is_sales_manager",
    ),
    _guide(
        "b2c-visit-appeal", (Role.ADMIN,), "/b2c/visits",
        ("إزاي أعترض على زيارة اترفضت", "How do I object to a turned-down visit"),
        (
            "اعتراض، اعترض، زيارة اترفضت، رفض الزيارة غلط، مراجعة الرفض",
            "object, objection, visit turned down, wrong rejection, review the rejection",
        ),
        [
            "افتح «الزيارات» ولاقي الزيارة اللي اترفضت.",
            "اضغط «اعترض»، اكتب سبب اعتراضك، واضغط «ابعت الاعتراض».",
            "الزيارة بترجع مستنية، والمالك هو اللي بيقرر فيها، وقراره نهائي.",
        ],
        [
            "Open «Visits» and find the turned-down visit.",
            "Press «Object», write why you object, and press «Send the objection».",
            "The visit waits again, the owner decides it, and that decision is final.",
        ],
        note=(
            "الاعتراض مرة واحدة بس لكل زيارة.",
            "You object once only for each visit.",
        ),
        cap="is_field_sales",
    ),
    _guide(
        "sales-quotations", (Role.SALES, Role.ADMIN), "/leads",
        ("إزاي أعمل عرض سعر لشركة وأبعته", "How do I make a quotation for a company and send it"),
        (
            "عرض سعر، عروض الاسعار، كوتيشن، quotation، rate sheet، ابعت سعر، سعر الكلمة، خصم، العرض اتقبل، العرض اترفض، won",
            "quotation, quote, rate sheet, send a price, rate per word, discount, quotation accepted, quotation turned down, won",
        ),
        [
            "افتح الشيت واضغط «عروض الأسعار» جنب الشركة، وبعدين «عرض سعر جديد».",
            "اكتب اللغتين والخدمة والكمية و«سعر الوحدة» والخصم والعملة والديدلاين، واضغط «اعمل المسودة». الإجمالي بيتحسب لوحده.",
            "اضغط «ابعته»: العرض بيروح للشركة بالإيميل من إيميلك، وحالته بتبان تحت حالة الشركة في الشيت.",
            "العرض اللي اتبعت مابيتغيّرش. لو السعر اتغيّر اضغط «نسخة جديدة» وعدّلها وابعتها.",
            "لما الشركة ترد اضغط «اتقبل» أو «اترفض». «اتقبل» بيخلي حالة الشركة تم التعاقد والأوبريشن بيوصله تنبيه يعمل التاسك.",
        ],
        [
            "Open the sheet, press «Quotations» beside the company, then «New quotation».",
            "Type the pair, the service, the quantity, the «Unit rate», the discount, the currency and the deadline, and press «Make the draft». The total is worked out for you.",
            "Press «Send it»: the quotation goes to the company by e-mail from your address, and where it stands shows under the company's status on the sheet.",
            "A sent quotation is never changed. If the price changes press «New copy», change it and send it.",
            "When the company answers press «Accepted» or «Turned down». «Accepted» makes the company Contracted and tells the operation to make the task.",
        ],
        note=(
            "الأوبريشن بيشوف كود العميل واللغتين والكمية والديدلاين بس: لا اسم الشركة ولا السعر.",
            "The operation sees the client's code, the pair, the size and the deadline only: never the company's name nor the price.",
        ),
    ),
    _guide(
        "ops-task-from-quotation", (Role.OPERATION, Role.ADMIN), "/tasks",
        ("إزاي أعمل التاسك من عرض سعر اتقبل", "How do I make the task from an accepted quotation"),
        (
            "عرض سعر اتقبل، تاسك من عرض، تاسك من السيلز، عميل جديد من السيلز، اعمل التاسك من العرض، QT",
            "accepted quotation, task from a quotation, task from sales, new client from sales, make the task from the quotation",
        ),
        [
            "لما الـSales يسجّل إن عرض اتقبل بيوصلك تنبيه «عرض سعر اتقبل: اعمل التاسك».",
            "اضغط «افتح»: فورم التاسك بتتفتح متعبّية من العرض، فيها كود العميل واللغتين وعدد الكلمات والديدلاين.",
            "راجعها واضغط «اعمل التاسك». التاسك بتبقى بتاعتك زي أي تاسك، وبتترفع الملفات عليها لما العميل يبعتها.",
        ],
        [
            "When a Sales person records that a quotation was accepted, you get «A quotation was accepted: make the task».",
            "Press «Open»: the task form opens filled from the quotation, with the client's code, the pair, the words and the deadline.",
            "Check it and press «Create task». The task is yours like any other; the files go on it when the client sends them.",
        ],
    ),
    _guide(
        "accounts-invoices", (Role.ACCOUNTING, Role.ADMIN), "/accounts/invoices",
        ("إزاي أبعت فاتورة لعميل وأسجّل الدفع", "How do I send a client an invoice and record the payment"),
        (
            "فاتورة، فواتير، فواتير العملاء، invoice، تحصيل، العميل دفع، اتدفعت، متأخرة، سعر الصرف، ربح المشروع، تكلفة المترجم",
            "invoice, invoices, client invoices, billing, collection, client paid, overdue, exchange rate, project profit, translator cost",
        ),
        [
            "من قسم «الحسابات» افتح «فواتير العملاء». الفاتورة بتتعمل مسودة لوحدها لما تاسك جاية من عرض سعر تتسلّم.",
            "تاسك اتسلّمت ومالهاش عرض سعر: من تحت «تاسكات اتسلّمت ومالهاش فاتورة» اضغط «اعمل فاتورة» واكتب المبلغ والعملة.",
            "افتح الفاتورة، اكتب سعر الصرف وبيانات الدفع واضغط «احفظ»، وبعدين «ابعت الفاتورة للعميل».",
            "لما الفلوس توصل اكتب المبلغ واضغط «سجّل الدفع». الفاتورة بتبقى «اتدفع جزء» أو «اتدفعت» لوحدها.",
            "تحت في «التكلفة والربح (بالجنيه)» تكلفة المترجم محسوبة لوحدها. ضيف أي تكلفة تانية (مراجعة، DTP) والربح بيتحسب.",
        ],
        [
            "In the «Accounts» section open «Client invoices». An invoice is drafted by itself when a task made from a quotation is delivered.",
            "A delivered task with no quotation: under «Delivered tasks with no invoice» press «Make an invoice» and type the amount and the currency.",
            "Open the invoice, write the exchange rate and the payment details and press «Save», then «Send the invoice to the client».",
            "When the money arrives type the amount and press «Record the payment». The invoice turns «Partly paid» or «Paid» by itself.",
            "Below, under «Cost and profit (EGP)», the translator's cost is worked out for you. Add any other cost (review, DTP) and the profit follows.",
        ],
        note=(
            "تكلفة المترجم = كلماته ÷ 250 × السعر المتفق عليه معاه، والأدمن بيكتبه من صفحة الموظف. لو مش مكتوب الربح بيبان «مش متقاس». والفاتورة المتأخرة بيوصل عنها تنبيه مرة واحدة.",
            "A translator's cost = their words ÷ 250 × the price agreed with them, which the admin writes on the employee page. Without it the profit reads «Not measured». An overdue invoice is announced once.",
        ),
    ),
    _guide(
        "ceo-board", (Role.ADMIN,), "/admin/ceo",
        ("فين أشوف الشركة كلها: المبيعات والشغل والفلوس والربح", "Where do I see the whole company: sales, work, money and profit"),
        (
            "لوحة الـCEO، لوحة المدير، داشبورد، أرقام الشركة، الربح، الإيراد، كام كسبنا، المشاريع المتأخرة، ضغط المترجمين، الفواتير المتأخرة",
            "CEO board, dashboard, company numbers, profit, revenue, how much we made, late projects, translator workload, overdue invoices",
        ),
        [
            "من قسم «الشغل» افتح «لوحة الـCEO».",
            "اختار الفترة: «الشهر ده» أو «الشهر اللي فات» أو «آخر 7 أيام»، أو حط التاريخين بإيدك.",
            "فيها المبيعات وأداء كل Sales، والمشاريع الشغالة والمتأخرة والجودة، وضغط كل مترجم، والفلوس: اللي اتفوتر واتحصّل ولسه ماتدفعش، والإيراد والتكلفة والربح بالجنيه.",
            "تحت الربح حسب العميل وحسب المشروع. اضغط على الفاتورة عشان تفتحها.",
        ],
        [
            "In the «Work» section open «CEO board».",
            "Choose the period: «This month», «Last month» or «Last 7 days», or type the two dates.",
            "It holds sales and each Sales person, the running and late projects and quality, each translator's load, and the money: invoiced, collected, still owed, and the revenue, costs and profit in EGP.",
            "Below, profit by client and by project. Press an invoice to open it.",
        ],
        note=(
            "الفلوس كل عملة لوحدها. الربح بيبان «مش متقاس» لو فاتورة مالهاش سعر صرف أو مترجم مالوش سعر الـ250 كلمة.",
            "Money is per currency. Profit reads «Not measured» if an invoice has no exchange rate or a translator has no price per 250 words.",
        ),
    ),
    _guide(
        "sales-targets", (Role.SALES, Role.ADMIN), "/sales-performance",
        ("إزاي أحط تارجت للـSales وأتابعه", "How do I set a Sales target and follow it"),
        (
            "تارجت، التارجت، هدف الشهر، أهداف المبيعات، وصلت للتارجت، متأخر عن التارجت، target، targets، goal",
            "target, targets, monthly goal, sales goals, reached the target, behind the target",
        ),
        [
            "افتح «أداء المبيعات»: فوق خالص كارت التارجت للشهر، وتقدر تختار شهر تاني من خانة الشهر.",
            "المانجر (أو الأدمن) يضغط «حدد التارجت» جنب الـSales، ويكتب الأرقام اللي عايزها (الخانة الفاضية يعني مفيش تارجت ليها) ويضغط «احفظ التارجت».",
            "الـSales بيشوف تارجته هو بس وكام وصل منه.",
            "أول ما حد يوصل لتارجت بيوصله تنبيه هو والمانجر. ومن يوم 20، اللي لسه تحت نص التارجت بيتبلّغ مرة واحدة.",
        ],
        [
            "Open «Sales performance»: the month's targets card is at the top; pick another month from the month box.",
            "The manager (or the owner) presses «Set the target» beside a Sales person, types the figures wanted (an empty box is no target for it) and presses «Save the target».",
            "A Sales person sees their own target and how far they are.",
            "Whoever reaches a target is told, and so is the manager. From the 20th, anyone still under half a target is told once.",
        ],
    ),
    _guide(
        "sales-performance", (Role.SALES, Role.ADMIN), "/sales-performance",
        ("فين أرقام المبيعات وأداء كل Sales", "Where are the Sales numbers and each Sales person's performance"),
        (
            "اداء المبيعات، ارقامي، ارقام السيلز، داشبورد المبيعات، كام won، نسبة التحويل، كام مكالمة، اداء الفريق، تقرير الشهر",
            "sales performance, my numbers, sales numbers, sales dashboard, how many won, conversion rate, how many calls, team performance, monthly report",
        ),
        [
            "من قسم «الشغل» افتح «أداء المبيعات».",
            "اختار الفترة: «الشهر ده» أو «الشهر اللي فات» أو «آخر 7 أيام»، أو حط التاريخين بإيدك.",
            "فوق الإجمالي، وتحت جدول فيه الشركات الجديدة واللي اتواصلنا معاهم والواتساب والإيميلات والمكالمات واللي ردّوا والزيارات واللي اتعاقدنا معاهم واللي رفضوا.",
            "«نسبة التحويل» = اللي اتعاقدنا معاهم من الشركات اللي اتحسمت في الفترة، و«الالتزام بالمتابعة» = المتابعات اللي اتعملت في يومها.",
            "لو فيه «رسايل فشلت»، تحت الجدول كارت «ليه الرسايل فشلت» فيه كل سبب وعدده لكل Sales (زي حد ميتا لرسايل التسويق أو رقم مالوش واتساب).",
        ],
        [
            "In the «Work» section open «Sales performance».",
            "Choose the period: «This month», «Last month» or «Last 7 days», or type the two dates.",
            "The totals are on top, and below them a table of new leads, contacted, WhatsApp, e-mails, calls, answers, visits, contracted and refused.",
            "«Conversion» = the contracted among the companies decided in the period, and «Follow-up on time» = the follow-ups done on their day.",
            "When «Messages failed» is not zero, the «Why messages failed» card under the table gives each reason and how many, per Sales person (Meta's marketing limit, a number with no WhatsApp...).",
        ],
        note=(
            "الـSales بيشوف أرقامه هو بس، والمانجر بيشوف كل Sales والفريق كله. رقم مالوش داتا بيتكتب «مش متقاس» مش صفر.",
            "A Sales person sees their own numbers only; the manager sees each Sales person and the whole team. A number with no data reads «Not measured», never zero.",
        ),
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # The team leader.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "lead-my-tasks", (Role.TEAM_LEAD,), "/lead",
        ("فين تاسكاتي اللي عندي", "Where are the tasks I hold"),
        (
            "تاسكاتي، التاسكات اللي عندي، لوحة التيم ليدر، تاسكات مفتوحة، فريقي، مترجمين فاضيين",
            "my tasks, the tasks I hold, team leader board, open tasks, my team, free translators",
        ),
        [
            "من قسم «الشغل» افتح «تاسكاتي».",
            "تحت «التاسكات اللي عندي» كل تاسك وحالته وديدلاينه. التاسك الجديدة عليها «وزّع على مترجم» والمخلّصة عليها «راجع الترجمة».",
            "«فريقي» بيقولك مين من مترجميك فاضي ومين مشغول.",
        ],
        [
            "In the «Work» section open «My tasks».",
            "Under «My tasks» (the list) each task shows its state and deadline. A new one has «Assign a translator» and a finished one has «Review».",
            "«My team» tells you which of your translators is free and which is busy.",
        ],
        starter=True,
    ),
    _guide(
        "lead-task-new", (Role.TEAM_LEAD,), "/tasks/new",
        ("إزاي أعمل تاسك بنفسي", "How do I make a task myself"),
        (
            "اعمل تاسك، تاسك جديدة، تاسك جديد، اضافة تاسك، ضيف تاسك، ارفع ملفات التاسك، تاسك من عندي",
            "make a task, new task, add a task, upload the task's files, a task of my own",
        ),
        [
            "افتح «تاسكاتي» واضغط «تاسك جديدة».",
            "اختار «كود العميل» واكتب «عنوان التاسك» و«من لغة» و«للغة» و«الديدلاين (بتاخده من العميل)».",
            "من «ملفات التاسك» ارفع الملفات اللي هتتترجم من جهازك (ملف واحد على الأقل). لو اخترت ملف غلط اضغط علامة الشيل جنبه.",
            "اضغط «اعمل التاسك». التاسك بتبقى بتاعتك على طول، فوزّعها على المترجمين من صفحتها زي أي تاسك. الملفات بتوصل للمترجم في الشات معاك.",
            "لو نسيت ملف افتح التاسك ومن «ضيف ملف للتاسك» ارفعه واضغط «ارفع الملف»، وبيوصل للمترجمين اللي عليها على طول.",
            "بعد ما تراجعها الملفات بتروح للأدمن مش للأوبريشن، والأدمن هو اللي بيسلّمها للعميل.",
        ],
        [
            "Open «My tasks» and press «New task».",
            "Choose the «Client code» and write the «Task title», «Source language», «Target language» and «Deadline (agreed with the client)».",
            "In «The task's files» upload the files to translate from your computer (at least one). A file picked by mistake comes off with the remove mark beside it.",
            "Press «Create task». The task is yours at once, so hand it out to the translators from its page like any task. The files reach the translator in their chat with you.",
            "If you forgot a file, open the task, pick it in «Add a file to the task» and press «Upload the file»; it reaches the translators on the task at once.",
            "After your review the files go to the admin, not the operation, and the admin delivers them to the client.",
        ],
        note=(
            "عدد الكلمات مش في الفورم: بتكتبه لكل مترجم وانت بتراجع.",
            "The word count is not on the form: you write it for each translator while you review.",
        ),
    ),
    _guide(
        "lead-assign-translator", (Role.TEAM_LEAD, Role.ADMIN), "/lead",
        ("إزاي أوزّع تاسك على مترجم", "How do I assign a task to a translator"),
        (
            "وزّع على مترجم، اعمل assign لمترجم، ابعت التاسك لمترجم، اختار مترجم، ديدلاين المترجم، ابعتها للمترجم",
            "assign to a translator, send the task to a translator, pick a translator, the translator's deadline",
        ),
        [
            "افتح «تاسكاتي» واضغط «وزّع على مترجم» على التاسك (أو افتح التاسك).",
            "من «اعمل assign لمترجم من فريقك» اختار المترجم؛ قدّام كل اسم فاضي أو مشغول أو أوفلاين وتقييمه.",
            "لغة الترجمة (من لغة وإلى لغة) بتتقري من التاسك والأوبريشن هو اللي بيحددها، فمابتكتبهاش انت ولا المترجم. لو لسه ماتحددتش هيظهر تنبيه والإرسال يقف لحد ما الأوبريشن يحددها. وعدد الكلمات مابتكتبوش هنا: بتكتبه بعد ما المترجم يسلّم وانت بتراجع.",
            "لو التاسك كبيرة اضغط «إضافة مترجم تاني على نفس التاسك» لكل مترجم زيادة. وقتها لازم تكتب لكل واحد «من صفحة» و«لحد صفحة» والصفحات ماينفعش تتداخل. «شيل المترجم ده» بيمسح الصف.",
            "في «الديدلاين اللي هتديه للمترجمين» شايف ديدلاين الأوبريشن وعدّاده التنازلي. لازم تختار: «نفس ديدلاين الأوبريشن» أو «ديدلاين أقل».",
            "لو اخترت «ديدلاين أقل» اكتب بعد كام يوم أو ساعة أو دقيقة من دلوقتي، ولازم يكون أقل من الوقت الباقي عشان يفضلك وقت تراجع. المترجمين بيشوفوا العد التنازلي بالديدلاين اللي حطيته.",
            "اضغط «ابعتها للمترجم» (أو «ابعتها للمترجمين» لو أكتر من واحد) ومابتتفتحش قبل ما تكمّل كل الخانات. بيظهر لكل مترجم عداد يستلم جزءه. اللي يرفض أو ماياخدش في الوقت جزءه بس هو اللي يرجعلك، والباقي بيكمّل.",
            "التاسك الشغالة ممكن تضيف عليها مترجم برضه من نفس الصندوق، والأجزاء اللي اتاخدت مابتتأثرش. وكل مترجم بيسلّم جزءه لوحده والتاسك بتروح للمراجعة لما آخر واحد يسلّم.",
            "لو جزء اترفض أو الوقت خلص عليه بعد ما الباقي سلّم، وزّعه على مترجم تاني من نفس الصندوق، أو اضغط «اقفل الترجمة وراجع اللي اتسلّم» عشان تراجع اللي موجود (الجزء الناقص مش في الملفات).",
            "لو عايز تغيّر ديدلاينهم بعدين اكتب المدة واضغط «حفظ ديدلاين المترجم».",
        ],
        [
            "Open «My tasks» and press «Assign a translator» on the task (or open the task).",
            "From «Assign a translator from your team» pick the translator; each name shows free, busy or offline and their rating.",
            "The language pair (from and to) is read off the task and the operation sets it, so neither you nor the translator types it. If it is not set yet a warning shows and the send waits until the operation sets it. The words are not typed here either: you write them after the translator hands in, while you review.",
            "For a big task press «Add another translator to this task» for each extra one. Every translator then needs «From page» and «To page», and the pages cannot overlap. «Remove this translator» deletes the row.",
            "In «The deadline you are giving the translators» you see the operation's deadline and its countdown. You have to choose: «The same as the operation's deadline» or «A shorter deadline».",
            "If you choose «A shorter deadline» write how many days, hours or minutes from now; it has to be less than the time left, so you keep time to review. The translators count down to the deadline you gave.",
            "Press «Send to translator» (or «Send to the translators» for several); it stays off until every box is filled. A timer for accepting starts for each of them. Whoever declines or misses the time sends back only their own part; the others carry on.",
            "A task already being translated takes one more translator from the same box, and the parts already taken are not touched. Each translator hands in their own part, and the task goes to review when the last one has.",
            "If a part was declined or timed out after the rest had handed in, give it to another translator from the same box, or press «Close the translation and review what was handed in» to review what there is (the missing part is not in the files).",
            "To change their deadline later write the time and press «Save the translator's deadline».",
        ],
        starter=True,
    ),
    _guide(
        "lead-ai-translate", (Role.TEAM_LEAD, Role.ADMIN), "/lead",
        ("إزاي أترجم تاسك بالـAI بدل المترجم", "How do I have the AI translate a task instead of a translator"),
        (
            "ترجمها بالـAI، ترجمة بالذكاء الاصطناعي، ابعتها للـAI، من غير مترجم، الـAI يترجم، ترجمة آلية، كلود يترجم",
            "translate with the AI, AI translation, send it to the AI, without a translator, machine translation, Claude translates",
        ),
        [
            "افتح التاسك من «تاسكاتي». لو الأدمن فاتح الترجمة بالـAI هتلاقي في الإجراءات «ترجمها بالـAI» وتحتها «أو ابعتها لمترجم من فريقك:».",
            "لو عايز حاجة معيّنة اكتبها في «عايز إيه من الـAI» (مثلًا ترجمة قانونية رسمية، أو سيب أسماء الشركات بالإنجليزي، أو مصطلح بعينه). اختياري.",
            "اضغط «ترجمها بالـAI» وأكّد «أيوه، ترجمها». الملفات الأصلية بتتبعت لـ Claude بلغة الترجمة اللي الأوبريشن حددها، ولحد ما يخلص مينفعش تبعتها لمترجم.",
            "هيوصلك تنبيه أول ما يخلص، والتاسك بتبقى عندك للمراجعة. هتلاقي ملف Word منسّق زي الأصل (عناوين وبولد وقوايم وجداول وفواصل صفحات) تحت «ترجمة الـAI (مسودة للمراجعة)»: نزّله وراجعه.",
            "لو عدّلت فيه: من «الملف اللي ظبطته» اختار ملفك واضغط «احفظ الملف المعدّل». لو ماعدّلتش هيروح ملف الـAI زي ما هو.",
            "لما تبقى تمام اضغط «تمت المراجعة» وأكّد «أيوه، خلصت». التاسك بتروح للأوبريشن تسلّمها للعميل.",
        ],
        [
            "Open the task from «My tasks». If the admin has the AI translation on, the actions have «Translate it with the AI» with «Or send it to a translator of your team:» under it.",
            "If you want something particular write it in «What you want from the AI» (a formal legal translation, keep company names in English, a given term). Optional.",
            "Press «Translate it with the AI» and confirm «Yes, translate it». The source files go to Claude with the language pair the operation set, and until it is done the task cannot go to a translator.",
            "You are told as soon as it is done, and the task is yours to review. A Word file laid out like the source (headings, bold, lists, tables, page breaks) is under «The AI's translation (a draft to review)»: download it and review it.",
            "If you change it: under «The file you corrected» choose your file and press «Save the corrected file». If you do not, the AI's file goes as it is.",
            "When it is right press «Review completed» and confirm «Yes, it is done». The task goes to the operation to deliver to the client.",
        ],
        note=(
            "لو الـAI وقف قبل آخر الملف أو فيه ملف ماقدرش يقراه، الصفحة بتقولك: كمّل الناقص بنفسك أو ابعته لمترجم. التاسك اللي اتترجمت بالـAI ماينفعش ترجع لمترجم بعد المراجعة، ومحدش بيتحسب له كلمات عليها.",
            "If the AI stopped before the end, or could not read a file, the page says so: finish what is missing yourself or give it to a translator. A task the AI translated cannot be sent back to a translator after the review, and nobody is paid words for it.",
        ),
    ),
    _guide(
        "lead-extension", (Role.TEAM_LEAD, Role.ADMIN), "/lead",
        ("إزاي أرد على طلب وقت إضافي من مترجم", "How do I answer a translator's request for more time"),
        (
            "وقت إضافي، المترجم طالب وقت، وافق على التمديد، ارفض التمديد، طلب تمديد، مد ديدلاين",
            "extra time request, the translator asks for time, approve the extension, decline the extension",
        ),
        [
            "افتح التاسك من «تاسكاتي»؛ فوق هتلاقي «المترجم طالب وقت إضافي» والمدة والسبب والديدلاين الجديد.",
            "اضغط «موافق»، أو «رفض» وأكّد «أيوه، ارفض».",
        ],
        [
            "Open the task from «My tasks»; at the top you will find «The translator asks for more time» with the length, reason and new deadline.",
            "Press «Approve», or «Decline» and confirm «Yes, decline».",
        ],
        note=(
            "الموافقة مابتعدّيش ديدلاين العميل.",
            "An approval never goes past the client's deadline.",
        ),
        starter=True,
    ),
    _guide(
        "lead-review", (Role.TEAM_LEAD, Role.ADMIN), "/lead",
        ("إزاي أراجع ترجمة وأخلّص المراجعة", "How do I review a translation and finish the review"),
        (
            "راجع الترجمة، مراجعة الترجمة، تمت المراجعة، خلصت المراجعة، ملاحظات الـ AI، اراجع شغل المترجم",
            "review the translation, finish the review, review completed, AI notes, check the translator's work",
        ),
        [
            "افتح «تاسكاتي» واضغط «راجع الترجمة» على التاسك.",
            "قارن «ملف الترجمة (من المترجم)» بـ«الملف الأصلي (من العميل)».",
            "لو الـAI مفعّل هتلاقي «ملاحظات الـ AI على الترجمة» (وفيها «أعد الفحص»)؛ دي اقتراحات بس والقرار ليك. على التاسك اللي عليها أكتر من مترجم بيتعمل فحص لكل مترجم أول ما يسلّم جزءه، على جزءه بس (الصفحات اللي حددتها)، وملاحظاته بتظهر في قسم باسمه والنجوم بتتخصم منه هو.",
            "علّم «اقبلها» على الملاحظات اللي صح واضغط زرار قبول المحدد، أو «اقبل الكل» لو كلها صح. كل ملاحظة بتتقبل بتخصم نجوم من تقييم المترجم بس، وبيطلع لك سؤال بعدد النجوم قبل ما يتنفذ.",
            "لو فيه ملاحظات كلّم المترجم في جروب الشغل من «الشات» واستنى الملف المعدّل.",
            "لو انت اللي عدّلت الملف: من «الملف اللي ظبطته» اختار ملفك واضغط «احفظ الملف المعدّل». ده اللي هيروح للأوبريشن مع المراجعة بدل ملف المترجم. لو مارفعتش ملف هيروح ملف المترجم زي ما هو.",
            "اكتب كام كلمة ترجم كل مترجم: من «عدد كلمات كل مترجم» اكتب الرقم قدّام اسم كل واحد واضغط «حفظ عدد الكلمات». الحسابات بتحسب إنتاج المترجم من الرقم ده، و«تمت المراجعة» مابتشتغلش قبل ما كل مترجم يبقى له رقم.",
            "لما تبقى تمام اضغط «تمت المراجعة» وأكّد «أيوه، خلصت». التاسك بتروح للأوبريشن تستلمها وتسلّمها للعميل.",
        ],
        [
            "Open «My tasks» and press «Review» on the task.",
            "Compare the «Translation (from the translator)» with the «Original (from the client)».",
            "If the AI is on you will find «AI notes on the translation» (with «Check again»); they are suggestions only and the decision is yours. A task with several translators is checked for each one the moment they hand their part in, on their own part only (the pages you set); the notes show in a section with their name, and any stars come off them alone.",
            "Tick «Accept» on the notes that are right and press the accept-selected button, or «Accept all» if all are. Each accepted note takes stars off the translator's rating only, and you are asked how many before it is done.",
            "If there are notes, talk to the translator in the work group from «Chats» and wait for the corrected file.",
            "If you corrected the file yourself: under «The file you corrected» choose your file and press «Save the corrected file». That is what the operation gets with the review, in place of the translator's file. With none put there, the translator's file goes as it is.",
            "Write how many words each translator translated: under «Each translator's words» type the number beside each name and press «Save the words». The translator's production is counted from it, and «Review completed» does not work until every translator has a number.",
            "When it is right press «Review completed» and confirm «Yes, it is done». The task goes to operation to take over and deliver to the client.",
        ],
        starter=True,
    ),
    _guide(
        "lead-send-corrected-file", (Role.TEAM_LEAD, Role.ADMIN), "/lead",
        ("إزاي أبعت للأوبريشن الملف اللي أنا ظبطته", "How do I send the operation the file I corrected"),
        (
            "ملفي المعدّل، الملف اللي عدلته، ابعت ملفي مش ملف المترجم، نسختي بعد المراجعة، ملف معدل، غيرت الملف",
            "my corrected file, the file I edited, send my file not the translator's, my version after review, corrected file",
        ),
        [
            "افتح التاسك من «تاسكاتي». وانت في مرحلة المراجعة هتلاقي في «الإجراءات» خانة «الملف اللي ظبطته».",
            "اختار ملفك (أو أكتر من ملف) واضغط «احفظ الملف المعدّل». ملفك هو اللي هيتبعت للأوبريشن، مش ملف المترجم.",
            "اضغط «تمت المراجعة» وأكّد «أيوه، خلصت». الأوبريشن بيستلم ملفك في الشات بتاعك معاه، وهو اللي بيتعلّم تلقائيًا لما يسلّم للعميل.",
            "لو افتكرت تعديل بعد ما ضغطت «تمت المراجعة»: ارفع الملف الجديد من نفس الخانة واضغط «ابعت الملف المعدّل للأوبريشن». بيوصله على طول ومكتوب إنه بدل اللي قبله.",
        ],
        [
            "Open the task from «My tasks». While it is under review you will find «The file you corrected» in «Actions».",
            "Choose your file (or several) and press «Save the corrected file». Your file is what goes to the operation, not the translator's.",
            "Press «Review completed» and confirm «Yes, it is done». The operation receives your file in their chat with you, and it is the one ticked for the client.",
            "If you notice a fix after pressing «Review completed»: put the new file in the same box and press «Send the corrected file to the operation». It reaches them at once and says it replaces the first.",
        ],
    ),
    _guide(
        "hr-incentive", (Role.ADMIN,), "/hr/employees",
        ("إزاي أضيف حوافز (زيادة مرتب) لموظف", "How do I add an incentive (a pay raise) to an employee"),
        (
            "حوافز، زيادة مرتب، علاوة، حافز شهري، ضيف على المرتب، مبلغ يدوي على المرتب",
            "incentive, pay raise, monthly bonus, add to the salary, manual amount on the salary",
        ),
        [
            "افتح «ملفات الموظفين» واختار الموظف.",
            "تحت «خطة الراتب» هتلاقي «الحوافز (زيادة مرتب)». اكتب المبلغ الشهري واضغط «سجّل».",
            "المبلغ بيتضاف على مرتب الموظف كل شهر لحد ما تغيّره، بالإيد من غير أي قاعدة بتحسبه. اكتب صفر عشان تشيله.",
            "الشهر اللي اتحسب قبل كده بيفضل زي ما اتدفع، والحوافز بتظهر في كشف المرتب.",
        ],
        [
            "Open «Employee files» and choose the person.",
            "Under «Salary plan» you will find «Incentive (pay raise)». Type the monthly amount and press «Record».",
            "The amount is added to the person's pay every month until you change it, by hand, with no rule working it out. Type zero to take it off.",
            "A month that was already run stays as it was paid, and the incentive shows on the payslip.",
        ],
    ),
    _guide(
        "hr-penalty-change", (Role.ADMIN,), "/hr/employees",
        ("إزاي أغيّر قرار خصم نجوم اتاخد قبل كده", "How do I change a decision on a star penalty"),
        (
            "خصم التقييم، خصومات التقييم، سامح الخصم، اطبق الخصم تاني، غيّر قرار الخصم، رجّع النجوم",
            "rating penalty, forgive a penalty, apply the penalty again, change the decision, give the stars back",
        ),
        [
            "افتح «ملفات الموظفين» واختار الموظف وانزل لـ«خصومات التقييم».",
            "الخصم اللي اتطبق عليه زرار «سامحه وارجّع النجوم». اضغطه والنجوم بترجع للموظف وبيتبلّغ.",
            "الخصم اللي اتسامح عليه زرار «طبّق الخصم تاني». اضغطه والنجوم بتتخصم تاني وبيتبلّغ.",
            "القرار اللي بيتاخد من الـHR بيفضل مرة واحدة؛ انت بس اللي بتقدر تغيّره بعد كده.",
        ],
        [
            "Open «Employee files», choose the person and scroll to «Rating penalties».",
            "A penalty that was applied has the button «Forgive and give the stars back». Press it and the stars go back to the person, who is told.",
            "A penalty that was forgiven has the button «Apply it again». Press it and the stars come off again, and the person is told.",
            "A decision HR takes stands once; only you can change it afterwards.",
        ],
    ),
    _guide(
        "lead-translators-board", (Role.TEAM_LEAD, Role.ADMIN), "/lead/translators",
        ("إزاي أعرف مين من المترجمين اللي عندي فاضي", "How do I see which of my translators is free"),
        (
            "حالة المترجمين، مين فاضي، مين مشغول، المترجمين اللي عندي، فريقي، الحِمل، مين أوفلاين، آخر ظهور، آخر مرة دخل، حضور المترجمين، مين غاب",
            "translator status, who is free, who is busy, my translators, my team, workload, who is offline, last seen, translators attendance, who was absent",
        ),
        [
            "من قسم «الشغل» افتح «حالة المترجمين».",
            "هتلاقي «فاضيين دلوقتي» و«مشغولين» وقدّام كل مترجم تقييمه وحمله وأقرب ديدلاين.",
            "عمود «آخر ظهور» بيقولك آخر مرة المترجم فتح إيجل: من قد إيه والساعة بالظبط.",
            "حضور وانصراف المترجمين بيجيلك في التنبيهات أول بأول، ولو حد مسجلش حضور أو غاب أو مسجلش انصراف بيجيلك تنبيه بصوت.",
        ],
        [
            "In the «Work» section open «Translator status».",
            "You will find «Free now» and «Busy», with each translator's rating, load and next deadline.",
            "The «Last seen» column says when each translator last had Eagle open: how long ago and the exact time.",
            "Your translators' check-ins and check-outs reach your notifications as they happen; no check-in, an absence or no check-out rings an alert.",
        ],
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # HR (and the owner, who can do it all). The attendance guides also open to an attendance manager of another role.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "hr-board", (Role.HR, Role.ADMIN), "/hr/attendance",
        ("إزاي أتابع حضور الموظفين النهارده", "How do I follow today's attendance"),
        (
            "لوحة الحضور، حضور الموظفين، مين حضر، مين اتأخر، مين مجاش، متابعة الحضور، مسجلوش حضور",
            "attendance board, staff attendance, who is in, who is late, who did not come, follow attendance, no check-in",
        ),
        [
            "من قسم «الموظفين» افتح «لوحة الحضور».",
            "اختار اليوم وضيّق بالفلاتر (الموظف والدور والنظام والشيفت والحالة).",
            "«مسجلوش حضور النهارده» بيقولك مين لسه ما سجلش، و«محتاج مراجعة» بيعرض الأيام المعلّمة.",
            "اضغط «عدّل» على أي يوم لتصحيحه، و«السجل» في آخر الصف يفتح حضور الموظف ده الشهر كله واختار الشهر من فوق.",
        ],
        [
            "In the «People» section open «Attendance board».",
            "Pick the day and narrow it with the filters (employee, role, mode, shift and status).",
            "«No check-in today» tells you who has not checked in, and «Needs review» lists the flagged days.",
            "Press «Edit» on any day to correct it, and «Record» at the end of the row opens that person's whole month; pick the month at the top.",
        ],
        cap="can_manage_attendance",
        starter=True,
    ),
    _guide(
        "hr-fix-day", (Role.HR, Role.ADMIN), "/hr/attendance",
        ("إزاي أصحّح يوم حضور لموظف", "How do I correct an employee's attendance day"),
        (
            "عدّل اليوم، صحح الحضور، عدل الحضور، يوم غلط، نسي يسجل، تعديل يوم، حضور اتسجل غلط",
            "correct the day, fix attendance, edit attendance, wrong day, forgot to check in, edit a day",
        ),
        [
            "من «لوحة الحضور» اضغط «عدّل» على اليوم (أو «مراجعة» لو معلّم).",
            "في «عدّل اليوم» غيّر الخانات المطلوبة.",
            "اكتب «السبب» (لازم) واضغط «احفظ».",
            "كل تعديل بيتسجل في «سجل التعديلات» ومابيتمسحش.",
        ],
        [
            "From the «Attendance board» press «Edit» on the day (or «Review» if flagged).",
            "In «Correct the day» change the boxes you need.",
            "Write the «Reason» (required) and press «Save».",
            "Every change is recorded in the «Audit trail» and is never erased.",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-schedules", (Role.HR, Role.ADMIN), "/hr/schedules",
        ("إزاي أظبط جدول شغل موظف", "How do I set an employee's work schedule"),
        (
            "جدول الموظف، جداول العمل، الجدول الأسبوعي، شيفت الموظف، ضيف يوم للجدول، أجازة أسبوعية، عدّل يوم واحد",
            "work schedule, schedules, weekly roster, employee's shift, add a roster day, weekly day off, override one day",
        ),
        [
            "من قسم «الموظفين» افتح «جداول العمل» واختار الموظف.",
            "في «الجدول الأسبوعي» اضغط «ضيف يوم للجدول» واختار اليوم والشيفت. اليوم اللي مالوش سطر = أجازة.",
            "لتغيير يوم واحد بس استخدم «عدّل يوم واحد» واكتب السبب.",
            "اضغط «احفظ».",
        ],
        [
            "In the «People» section open «Schedules» and pick the employee.",
            "In the «Weekly roster» press «Add a roster day» and pick the day and the shift. A day with no row is a day off.",
            "To change one day only use «Override one day» and write the reason.",
            "Press «Save».",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-shifts", (Role.HR, Role.ADMIN), "/hr/shifts",
        ("إزاي أضيف أو أعدّل شيفت", "How do I add or edit a shift"),
        (
            "شيفت جديد، الشيفتات، عدّل شيفت، مواعيد الشيفت، شيفتات الشركة، ضيف شيفت",
            "new shift, shifts, edit a shift, shift hours, company shifts, add a shift",
        ),
        [
            "من قسم «الموظفين» افتح «الشيفتات».",
            "اضغط «شيفت جديد» واكتب الاسم والمواعيد (لو بيعدّي نص الليل علّمه) واضغط «احفظ».",
            "للتعديل اضغط «عدّل» على الشيفت. «احذف» مابتشتغلش لو الشيفت عليه موظفين.",
        ],
        [
            "In the «People» section open «Shifts».",
            "Press «New shift», write the name and hours (tick it if it crosses midnight) and press «Save».",
            "To change one press «Edit» on it. «Delete» refuses while staff are on the shift.",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-leave", (Role.HR, Role.ADMIN), "/hr/leave",
        ("إزاي أوافق على إجازة أو أرفضها", "How do I approve or reject a leave request"),
        (
            "طلبات الإجازة، وافق على إجازة، ارفض إجازة، قرار الإجازة، إجازات الموظفين",
            "leave requests, approve leave, reject leave, decide on leave, staff leave",
        ),
        [
            "من قسم «الموظفين» افتح «طلبات الإجازة».",
            "الطلبات المستنية فوق («مستني قرار»). راجع الأيام والسبب.",
            "اضغط «وافق» أو «ارفض».",
        ],
        [
            "In the «People» section open «Leave requests».",
            "The waiting ones are at the top («Waiting»). Check the dates and the reason.",
            "Press «Approve» or «Reject».",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-overtime", (Role.HR, Role.ADMIN), "/hr/overtime",
        ("إزاي أعتمد الأوفرتايم", "How do I approve overtime"),
        (
            "اعتمد الأوفرتايم، أوفرتايم، الأوفرتايم، ساعات إضافية، ارفض الأوفرتايم، اكسترا",
            "approve overtime, overtime, extra hours, reject overtime, extra",
        ),
        [
            "من قسم «الموظفين» افتح «الأوفرتايم».",
            "راجع الوقت والمبلغ لكل مطالبة «مستنية اعتماد».",
            "اضغط «اعتمد» أو «ارفض».",
        ],
        [
            "In the «People» section open «Overtime».",
            "Check the time and the amount of each claim «Waiting for approval».",
            "Press «Approve» or «Reject».",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-report", (Role.HR, Role.ADMIN), "/hr/report",
        ("إزاي أطلّع تقرير حضور شهري لموظف", "How do I get an employee's monthly attendance report"),
        (
            "التقرير الشهري، تقرير الحضور، تقرير موظف، حضور الشهر، يوم بيوم",
            "monthly report, attendance report, employee report, the month's attendance, day by day",
        ),
        [
            "من قسم «الموظفين» افتح «التقرير الشهري».",
            "اختار الموظف والشهر.",
            "هتلاقي «الملخص» و«يوم بيوم». لو فيه أيام لسه محتاجة مراجعة بيتنبّهك فوق.",
        ],
        [
            "In the «People» section open «Monthly report».",
            "Pick the employee and the month.",
            "You will find the «Summary» and «Day by day». A warning at the top says if some days still need review.",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-offices", (Role.HR, Role.ADMIN), "/hr/offices",
        ("إزاي أضيف موقع مكتب لفحص الحضور", "How do I add an office location for the attendance check"),
        (
            "مواقع المكاتب، موقع المكتب، نطاق الحضور، الجيو، اضافة مكتب، فحص الموقع",
            "office locations, office, attendance radius, geofence, add an office, location check",
        ),
        [
            "من قسم «الإعدادات» افتح «مواقع المكاتب».",
            "اضغط «ضيف مكتب»، اكتب الاسم و«النطاق» بالمتر.",
            "وانت في المكتب اضغط «استخدم موقعي الحالي» (أو اكتب الإحداثيات بإيدك) واضغط «احفظ».",
        ],
        [
            "In the «Settings» section open «Office locations».",
            "Press «Add an office» and write the name and the «Radius» in metres.",
            "While at the office press «Use my current location» (or type the coordinates) and press «Save».",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-devices", (Role.HR, Role.ADMIN), "/hr/devices",
        ("إزاي أوافق على جهاز موظف للحضور", "How do I approve an employee's device for attendance"),
        (
            "أجهزة الحضور، جهاز الموظف، وافق على جهاز، اعتمد الجهاز، موبايل الموظف",
            "attendance devices, employee's device, approve a device, phone",
        ),
        [
            "من قسم «الإعدادات» افتح «أجهزة الحضور».",
            "الأجهزة «مستنية موافقة» هتلاقيها فوق.",
            "اضغط «اعتمد» أو «ارفض».",
        ],
        [
            "In the «Settings» section open «Attendance devices».",
            "The devices «Waiting for approval» are at the top.",
            "Press «Approve» or «Reject».",
        ],
        cap="can_manage_attendance",
    ),
    _guide(
        "hr-employee-file", (Role.HR, Role.ADMIN), "/hr/employees",
        ("إزاي أفتح ملف موظف", "How do I open an employee's file"),
        (
            "ملف الموظف، ملفات الموظفين، بيانات الموظف، حضور الموظف، سجل الراتب، الموظفين، فتح ملف موظف",
            "employee file, employee files, employee details, employee's attendance, salary history, staff, open an employee's file",
        ),
        [
            "من قسم «الموظفين» افتح «ملفات الموظفين».",
            "فلتر بالقسم أو الحالة، واضغط على الموظف.",
            "هتلاقي «البيانات» و«حضور الشهر ده» و«إجازات» و«فترة الاختبار» و«سجل الراتب»، وفوقهم «التقرير الكامل».",
        ],
        [
            "In the «People» section open «Employee files».",
            "Filter by department or status and press the employee.",
            "You will find the «Details», «Attendance this month», «Leave», «Probation» and «Salary history», with the «Full report» above them.",
        ],
        cap="can_recruit",
    ),
    _guide(
        "hr-star-penalties", (Role.HR, Role.ADMIN), "/hr/employees",
        ("إزاي أقرر في خصم نجوم من موظف", "How do I decide on stars taken off an employee"),
        (
            "خصم نجوم، خصم التقييم، سامح الموظف، طبّق الخصم، خصومات مستنية، تقييم الموظف، النجوم",
            "stars taken off, rating penalty, forgive an employee, apply a penalty, waiting penalties, employee rating, stars",
        ),
        [
            "افتح «الموظفين». فوق السجل هتلاقي «خصومات نجوم مستنية قرار» فيها اسم الموظف وعدد النجوم والسبب والتاسك.",
            "النجوم اتخصمت فعلًا. اضغط «طبّق الخصم» عشان يفضل زي ما هو، أو «سامحه وارجّع النجوم» عشان النجوم ترجع للموظف ويتبلّغ.",
            "تقدر تكتب ملاحظة قبل ما تقرر. الخصم بيتقرر فيه مرة واحدة، وبيفضل ظاهر في ملف الموظف تحت «خصومات التقييم» بإسم اللي قرر.",
        ],
        [
            "Open «Employees». Above the register you will find «Star penalties waiting for a decision» with the employee, the stars, the reason and the task.",
            "The stars are already off. Press «Apply it» to keep the penalty, or «Forgive and give the stars back» to return the stars to the employee, who is told.",
            "You may write a note first. A penalty is decided once, and stays on the employee's file under «Rating penalties» with who decided it.",
        ],
        cap="can_recruit",
    ),
    _guide(
        "hr-complaint", (Role.HR, Role.ADMIN), "/hr/complaints",
        ("إزاي أسجّل شكوى عميل على مترجم", "How do I log a client complaint about a translator"),
        (
            "شكوى، شكاوى العملاء، سجل شكوى، شكوى على مترجم، اقفل الشكوى",
            "complaint, client complaints, log a complaint, complaint about a translator, resolve the complaint",
        ),
        [
            "من قسم «الموظفين» افتح «شكاوى العملاء».",
            "اضغط «سجّل شكوى»، اختار المترجم والتاسك (بالكود) واكتب الشكوى والدرجة.",
            "اضغط «سجّل». لما تتحل اضغط «اقفلها».",
        ],
        [
            "In the «People» section open «Complaints».",
            "Press «Log a complaint», pick the translator and the task (by code) and write the complaint and its severity.",
            "Press «Log». When it is settled press «Resolve».",
        ],
        cap="can_recruit",
    ),
    _guide(
        "hr-salary-request", (Role.HR, Role.ADMIN), "/hr/salary-requests",
        ("إزاي أطلب تغيير راتب موظف", "How do I ask for a change to an employee's salary"),
        (
            "تغيير الراتب، زيادة الراتب، طلب راتب، طلبات تغيير الراتب، اطلب زيادة، علاوة",
            "salary change, raise, salary request, ask for a raise, pay rise",
        ),
        [
            "من قسم «الموظفين» افتح «طلبات تغيير الراتب».",
            "اضغط «اطلب تغيير»، اختار الموظف واكتب الراتب الجديد و«ساري من» والسبب.",
            "اضغط «ابعت للمالك». المالك هو اللي بيوافق؛ مفيش حد غيره بيحدد الراتب.",
        ],
        [
            "In the «People» section open «Salary requests».",
            "Press «Request a change», pick the employee and write the new salary, «Effective» date and the reason.",
            "Press «Send to the owner». Only the owner decides; nobody else sets a salary.",
        ],
        cap="can_recruit",
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # Accounting.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "acc-month", (Role.ACCOUNTING, Role.ADMIN), "/accounts",
        ("إزاي أحسب مستحقات الشهر وأقفله", "How do I run the month's payroll and lock it"),
        (
            "كشف الشهر، احسب الشهر، حسابات المترجمين، اعتماد الشهر، اقفل الشهر، المرتبات، مرتبات الشهر، قفل الشهر",
            "the month, run the month, translator payroll, approve the month, lock the month, salaries, close the month",
        ),
        [
            "من قسم «الحسابات» افتح «كشف الشهر» واختار الشهر.",
            "اضغط «احسب الشهر». لو فيه مترجمين من غير راتب مسجل هيتنبّهك (سطرهم هيطلع بصفر).",
            "راجع الأسطر و«خصومات مستنية الاعتماد» الأول.",
            "اضغط «اعتماد». وبعد ما تتأكد خالص اضغط «اقفل الشهر» وأكّد.",
        ],
        [
            "In the «Accounts» section open «Monthly payroll» and pick the month.",
            "Press «Run the month». If some translators have no salary on record you are warned (their line computes to zero).",
            "Check the lines and the «Deductions awaiting approval» first.",
            "Press «Approve». When you are completely sure press «Lock it» and confirm.",
        ],
        note=(
            "الشهر المقفول مابيتحسبش تاني ومفيش رجوع.",
            "A locked month is never computed again and there is no way back.",
        ),
        starter=True,
    ),
    _guide(
        "acc-violation", (Role.ACCOUNTING, Role.HR, Role.ADMIN), "/accounts/violations",
        ("إزاي أسجّل مخالفة أو خصم وأعتمده", "How do I record a violation or deduction and approve it"),
        (
            "مخالفة، خصم، المخالفات والخصومات، سجل مخالفة، احط مخالفة، مخالفة لموظف، جزاء، اعتمد الخصم، ارفض الخصم، سامح التأخير، خصم من المترجم، خصم من موظف",
            "violation, deduction, violations and deductions, record a violation, give an employee a violation, penalty, approve the deduction, reject the deduction",
        ),
        [
            "من قسم «الحسابات» افتح «المخالفات والخصومات».",
            "اضغط «سجل مخالفة» واختار الموظف والنوع والتاريخ والتاسك (بالكود) والسبب، واضغط «سجل». بتتسجل «مستنية الاعتماد».",
            "في «مستنية الاعتماد» اضغط «اعتماد» أو «رفض».",
        ],
        [
            "In the «Accounts» section open «Violations».",
            "Press «Record a violation» and pick the employee, kind, date, task (by code) and reason, then press «Record». It is saved «Awaiting approval».",
            "Under «Awaiting approval» press «Approve» or «Reject».",
        ],
        note=(
            "مفيش خصم بيتطبق قبل اعتماده.",
            "No deduction applies before it is approved.",
        ),
        starter=True,
    ),
    _guide(
        "hr-month", (Role.HR,), "/accounts",
        ("إزاي أراجع مرتبات الموظفين", "How do I review the employees' pay"),
        (
            "مرتبات الموظفين، المرتبات، كشف الشهر، راجع المرتبات، صافي المرتب، خصومات الموظف، راتب موظف، سجل الراتب",
            "employees' pay, salaries, the month's sheet, review the pay, net pay, an employee's deductions, salary history",
        ),
        [
            "من قسم «الحسابات» افتح «كشف الشهر» واختار الشهر.",
            "هتلاقي سطر لكل مترجم فيه الراتب والأيام والكلمات والبونص والخصومات والصافي، والخصومات اللي مستنية قرار تحت.",
            "سجل راتب أي موظف في ملفه: من قسم «الموظفين» افتح «ملفات الموظفين» وادخل عليه، هتلاقي «سجل الراتب».",
        ],
        [
            "In the «Accounts» section open «Monthly payroll» and pick the month.",
            "Each translator has a line with the salary, the days, the words, the bonus, the deductions and the net, and the deductions waiting are below.",
            "Anyone's salary history is on their file: in the «People» section open «Employee files» and go into theirs, under «Salary history».",
        ],
        note=(
            "الكشف عندك للمراجعة: حسابه واعتماده وقفله شغل الحسابات والمالك.",
            "The sheet is yours to review: running, approving and locking it is accounting's and the owner's.",
        ),
        starter=True,
    ),
    _guide(
        "acc-salary", (Role.ACCOUNTING, Role.ADMIN), "/accounts",
        ("إزاي أشوف راتب مترجم وتاريخه", "How do I see a translator's salary and its history"),
        (
            "راتب المترجم، سجل الراتب، الرواتب، الراتب القديم، تاريخ الراتب، راتب جديد",
            "translator's salary, salary history, salaries, old salary, new salary",
        ),
        [
            "افتح «كشف الشهر» من قسم «الحسابات».",
            "اضغط على المترجم وبعدين «سجل الراتب».",
            "هتلاقي «الشهور المحسوبة» وكل راتب وساري من إمتى. الراتب القديم مابيتمسحش.",
        ],
        [
            "Open «Monthly payroll» in the «Accounts» section.",
            "Press the translator and then «Salary history».",
            "You will find the «Computed months» and every salary with its effective date. An old salary is never overwritten.",
        ],
        note=(
            "الراتب بيحدده المالك بس. الحسابات بتقراه وبتصرفه، وأي تغيير بيطلبه الـHR والمالك بيوافق.",
            "Only the owner sets a salary. Accounts reads and pays it, and a change is asked for by HR and approved by the owner.",
        ),
    ),
    _guide(
        "acc-rules", (Role.ADMIN,), "/accounts/rules",
        ("إزاي أغيّر قواعد حساب المستحقات", "How do I change the payroll rules"),
        (
            "قواعد الحساب، قواعد المستحقات، شرائح البونص، التارجت، الحد اليومي، بونص الإنتاج",
            "payroll rules, bonus bands, target, daily floor, production bonus",
        ),
        [
            "من قسم «الإعدادات» افتح «قواعد الحساب».",
            "عدّل الأرقام (التارجت الشهري والحد اليومي والشرائح) أو اضغط «ضيف شريحة».",
            "اضغط «حفظ». الأرقام بتتغيّر من غير ما حد يفتح الكود.",
        ],
        [
            "In the «Settings» section open «Payroll rules».",
            "Change the numbers (the monthly target, the daily floor and the bands) or press «Add a band».",
            "Press «Save». The numbers change without anyone touching the code.",
        ],
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # The owner.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "admin-overview", (Role.ADMIN,), "/admin",
        ("فين نظرة عامة على الشغل", "Where is the overview of the work"),
        (
            "نظرة عامة، لوحة الأدمن، الأوفرفيو، تاسكات متأخرة، تاسكات جديدة، تأكيدات مستنية، سلم للعميل، الغي التاسك",
            "overview, admin panel, late tasks, new tasks, pending confirmations, deliver to client, cancel task",
        ),
        [
            "من قسم «الشغل» افتح «نظرة عامة».",
            "هتلاقي عدد «تاسكات جديدة» و«تاسكات عدّت الديدلاين» و«تأكيدات مستنية»، و«آخر التاسكات»، والرسايل المحجوبة عن الأوبريشن.",
            "جنب أي تاسك حالتها بانتظار التسليم للعميل في «آخر التاسكات» اضغط «سلّم للعميل» وأكّد: التاسك بتتستلم باسمك والملفات النهائية بتتبعت للعميل. لو مفيش ملف نهائي افتح التاسك واختار الملفات من صفحتها.",
            "جنب أي تاسك في «تاسكات عدّت الديدلاين» اضغط «الغِ التاسك» وأكّد بـ«ألغي التاسك».",
        ],
        [
            "In the «Work» section open «Overview».",
            "You will find the counts of «New tasks», «Late tasks» and «Pending confirmations», the «Latest tasks», and the messages hidden from Operation.",
            "Beside a task awaiting delivery to the client in «Latest tasks» press «Deliver to client» and confirm: the task is taken over in your name and its final files go to the client. With no final file, open the task and pick the files on its page.",
            "Beside a task in «Late tasks» press «Cancel task» and confirm with «Cancel the task».",
        ],
    ),
    _guide(
        "admin-employee-new", (Role.ADMIN,), "/hr/employees/new",
        ("إزاي أضيف موظف جديد", "How do I add a new staff member"),
        (
            "موظف جديد، اضافة موظف، اعمل حساب لموظف، ضيف موظف، يوزر جديد، حساب جديد",
            "new staff member, add an employee, make an account, add staff, new user",
        ),
        [
            "من قسم «الموظفين» افتح «ملفات الموظفين».",
            "اضغط «موظف جديد».",
            "اكتب اسم المستخدم والاسم والإيميل والموبايل واختار الدور، والتيم ليدر للمترجم، واكتب كلمة السر مرتين.",
            "اضغط «حفظ». سلّم الموظف كلمة السر بنفسك؛ هو يقدر يغيّرها من البروفايل.",
        ],
        [
            "In the «People» section open «Employee files».",
            "Press «New staff member».",
            "Write the username, name, e-mail and phone, pick the role (and the team leader for a translator) and type the password twice.",
            "Press «Save». Give the employee the password yourself; they can change it from their profile.",
        ],
        starter=True,
    ),
    _guide(
        "admin-employee-delete", (Role.ADMIN,), "/hr/employees",
        ("إزاي أمسح موظف", "How do I delete an employee"),
        (
            "امسح موظف، حذف موظف، شيل موظف، موظف ساب الشغل، رجّع موظف، المحذوفين، الموظفين الممسوحين",
            "delete an employee, remove staff, someone left, restore an employee, deleted staff",
        ),
        [
            "افتح «ملفات الموظفين» وادخل على الموظف.",
            "اضغط «امسح الموظف» وبعدين «امسح».",
            "مش هيقدر يدخل السيستم ومش هيظهر في الموظفين. التاسكات اللي عملها فاضلة باسمه بلون مختلف.",
            "عشان ترجّعه: اضغط «المحذوفين» في صفحة الموظفين، ادخل عليه واضغط «رجّعه».",
        ],
        [
            "Open «Employee files» and go into the person.",
            "Press «Delete employee», then «Delete».",
            "They cannot sign in and leave the staff list. The tasks they worked keep their name, in a different colour.",
            "To bring them back: press «Deleted» on the employees page, open them and press «Restore».",
        ],
        note=(
            "لو معاه تاسكات لسه شغالة السيستم بيرفض: انقلها لحد تاني الأول. ومينفعش تمسح أدمن ولا نفسك.",
            "If they still hold tasks in progress it is refused: move them first. An admin, or yourself, cannot be deleted.",
        ),
    ),
    _guide(
        "admin-support-account", (Role.ADMIN,), "/hr/employees",
        ("إزاي أعمل حساب الدعم الفني", "How do I make the technical-support account"),
        (
            "الدعم الفني، حساب الدعم، حساب دعم فني، موظف دعم، سبورت، ادّي حد دعم فني، account الدعم",
            "technical support, support account, make a support account, support staff, give someone support",
        ),
        [
            "من قسم «الموظفين» افتح «ملفات الموظفين» واضغط «موظف جديد».",
            "اكتب اسم المستخدم والاسم وكلمة السر، واختار الدور «دعم فني».",
            "اضغط «حفظ». الموظفين كلهم هيلاقوا الحساب ده في «الشات» تحت «الزمايل» وعليه شارة «دعم فني»، وفي المساعد زرار «تواصل مع الدعم الفني».",
        ],
        [
            "In the «People» section open «Employee files» and press «New staff member».",
            "Write the username, name and password, and pick the role «Technical support».",
            "Press «Save». Everybody will find the account in «Chats» under «Colleagues» with a «Technical support» tag, and the assistant has a «Contact technical support» button.",
        ],
        note=(
            "الحساب ده بيشوف التاسكات (مين عليها وحالتها وديدلاينها) من غير ملفات العميل ولا رسايله ولا اسمه، ومابيعدّلش حاجة. ومالوش حضور ولا جدول ولا إجازات ولا حسابات، وريستارت الموظفين مابيمسحوش.",
            "This account reads the tasks (who has them, their state and deadlines) without the client's files, messages or name, and changes nothing. It has no attendance, schedule, leave or pay, and the staff reset leaves it alone.",
        ),
    ),
    _guide(
        "admin-mail-alias", (Role.ADMIN,), "/hr/employees",
        ("إزاي أحدد إيميل لموظف أوبريشن أو Sales", "How do I give an operation or Sales person their own mail address"),
        (
            "إيميل الموظف، عنوان الميل، alias، بيستقبل ميلات العنوان ده، ميل خاص بالموظف، ربط إيميل بموظف",
            "employee's e-mail, mail address, alias, receives mail for this address, a person's own mailbox, assign an address",
        ),
        [
            "افتح «ملفات الموظفين» وادخل على الموظف (أوبريشن أو Sales).",
            "في كارت «الحساب والصلاحيات» اختار العنوان من «بيستقبل ميلات العنوان ده».",
            "اضغط «حفظ». الميل على العنوان ده بيروحله هو والأدمن، وردّه بيطلع منه.",
        ],
        [
            "Open «Employee files» and go into the person (operation or Sales).",
            "In the «Account and access» card pick the address under «Receives mail for».",
            "Press «Save». Mail to that address goes to them and to the admin, and their reply leaves from it.",
        ],
        note=(
            "عنوان واحد لكل موظف. القايمة من العناوين الموجودة على ميل الشركة في الإعدادات، وأي عنوان جديد لازم يتضاف alias في Google الأول.",
            "One address per person. The list comes from the aliases on the company mailbox in the settings, and a new address must first be added as an alias in Google.",
        ),
        starter=True,
    ),
    _guide(
        "admin-identity-access", (Role.ADMIN,), "/hr/employees",
        ("إزاي أدّي حد صلاحية يشوف هوية العميل", "How do I let someone see a client's identity"),
        (
            "هوية العميل، اسم العميل، صلاحية الهوية، يشوف اسم العميل، صلاحية الحسابات، إخفاء الاسم",
            "client identity, client name, identity access, see the client's name, accounting access, hidden name",
        ),
        [
            "افتح «ملفات الموظفين» وادخل على الشخص.",
            "في «الحساب والصلاحيات» علّم خانة يشوف هوية العميل الحقيقية.",
            "اضغط «حفظ». كل تغيير وكل فتح بعده بيتسجل في سجل السيستم.",
        ],
        [
            "Open «Employee files» and go into the person.",
            "In «Account and access» tick the box that lets them see the client's real identity.",
            "Press «Save». Every change and every opening afterwards is written to the system's log.",
        ],
        note=(
            "الصلاحية دي لـAccounting بس. الأوبريشن والتيم ليدر والمترجم مستحيل يشوفوا الهوية حتى لو الخانة معلّمة، والـSales بيشوفها دايمًا.",
            "It is for Accounting only. Operation, team leaders and translators can never see it even if the box is ticked, and Sales always do.",
        ),
    ),
    _guide(
        "admin-settings", (Role.ADMIN,), "/admin/settings",
        ("فين الإعدادات (واتساب والإيميل والـAI)", "Where are the settings (WhatsApp, e-mail, AI)"),
        (
            "الإعدادات، إعدادات النظام، واتساب، إعداد الإيميل، مفتاح Claude، الـ AI، التوكن، IMAP، SMTP، فعّل المراجعة",
            "settings, system settings, WhatsApp, e-mail setup, Claude key, AI, token, IMAP, SMTP, switch on the check",
        ),
        [
            "من قسم «الإعدادات» افتح «الإعدادات و AI».",
            "الصفحة أقسام: «مراجعة الترجمة بالـ AI» و«قواعد الشغل» و«واتساب» و«الإيميل».",
            "عدّل واضغط حفظ. الأسرار (التوكنات والباسوردات ومفتاح Claude) بتلصقها انت بنفسك؛ مابتظهرش تاني بعد الحفظ، وسيبها فاضية لو مش عايز تغيّرها.",
        ],
        [
            "In the «Settings» section open «Settings & AI».",
            "The page has sections: «AI translation check», «Workflow rules», «WhatsApp» and «Email».",
            "Change and save. You paste the secrets (tokens, passwords and the Claude key) yourself; they are never shown again after saving, and leaving one empty keeps it.",
        ],
        starter=True,
    ),
    _guide(
        "admin-ai-assistant", (Role.ADMIN,), "/admin/settings",
        ("إزاي أشغّل المساعد بالـAI", "How do I switch the assistant's AI on"),
        (
            "المساعد، شات بوت، المساعد الذكي، فعّل المساعد، المساعد بالـ AI، بوت المساعدة",
            "the assistant, chatbot, help bot, switch on the assistant, assistant AI",
        ),
        [
            "افتح «الإعدادات و AI» من قسم «الإعدادات».",
            "في «مراجعة الترجمة بالـ AI» تأكد إن مفتاح Claude محفوظ (لصقه بإيدك).",
            "في «مساعد النظام» علّم «خلّي المساعد يرد بالـ AI» واحفظ.",
        ],
        [
            "Open «Settings & AI» in the «Settings» section.",
            "In «AI translation check» make sure the Claude key is saved (you paste it yourself).",
            "In «The help assistant» tick «Let the assistant answer with the AI» and save.",
        ],
        note=(
            "المساعد بيرد من دليل الخطوات حتى من غير ده. لو فعّلته بيبعت سؤال الموظف ودليل دوره بس لـ Claude، بعد ما بيشيل منه الإيميلات والأرقام والمفاتيح وأسماء العملاء المعروفة (بتتحوّل لكود العميل). ومفيش حاجة من الشغل بتتبعت. نبّه الموظفين ما يكتبوش بيانات عملاء. الأسئلة اللي ملهاش رد بتشوفها في لوحة Django (Help questions).",
            "The assistant answers from the step guides even without this. When on it sends only the person's question and their role's guides to Claude, after taking out e-mails, numbers, keys and known clients' names (a name becomes the client's code). Nothing from the work is sent. Tell staff not to type client details. Questions with no answer are in Django's admin (Help questions).",
        ),
    ),
    _guide(
        "admin-assistant-orders", (Role.ADMIN,), "/admin/settings",
        ("إزاي أخلّي المساعد ينفّذ أوامر (شيفت، خصم، إجازة...)", "How do I let the assistant carry out orders (a shift, a deduction, leave...)"),
        (
            "أوامر المساعد، نفّذ أمر، خلي البوت ينفذ، اعمل شيفت بالمساعد، اخصم بالمساعد، الشات بوت ينفذ أوامر، تنفيذ الأوامر، أمر للمساعد",
            "assistant orders, carry out an order, let the bot do it, make a shift with the assistant, deduct with the assistant, give the assistant an order",
        ),
        [
            "افتح «الإعدادات و AI». في «مساعد النظام» علّم «خلّي المساعد يرد بالـ AI» وبعدها «خلّي المساعد ينفّذ أوامري (للأدمن بس)» واحفظ. مفتاح Claude لازم يكون محفوظ (بتلصقه انت).",
            "اضغط «المساعد» في الشريط اللي فوق واكتب الأمر بكلامك، مثلًا: اعمل شيفت من 9 لـ 5، أو اخصم يوم من (اسم المترجم) بسبب كذا.",
            "بيظهر كارت فيه اللي هيتنفّذ بالظبط. راجعه واضغط «نفّذ»، أو «إلغاء» لو مش عايزه.",
            "الأوامر المتاحة: عمل شيفت، تسجيل خصم، أجازة أو ساعات مختلفة ليوم واحد، قرار في طلب إجازة، إلغاء تاسك، إسناد تاسك لتيم ليدر، متطلب لعميل، إيقاف أو تفعيل حساب، وعنوان ميل لموظف.",
        ],
        [
            "Open «Settings & AI». Under «The help assistant» tick «Let the assistant answer with the AI» and then «Let the assistant carry out my orders (admin only)», and save. The Claude key must be saved (you paste it yourself).",
            "Press «Assistant» in the bar at the top and write the order in your own words, for example: make a shift from 9 to 5, or deduct a day from (the translator's name) for this reason.",
            "A card shows exactly what will be done. Check it and press «Run», or «Cancel» if you do not want it.",
            "The orders it can take: make a shift, record a deduction, a day off or other hours for one day, decide a leave request, cancel a task, give a task to a team leader, add a client requirement, switch an account off or on, and give an employee a mail address.",
        ],
        note=(
            "ماينفّذش حاجة من غير ضغطتك. الخصم بيتسجل «مستنية الاعتماد» زي أي خصم ومابيتعتمدش لوحده. كل أمر بيتنفّذ بيتسجل في سجل السيستم، والخيار ده ليك انت بس.",
            "Nothing runs without your press. A deduction is recorded as waiting for approval like any other and is never approved by itself. Every order that ran is written to the system's log, and this works for you alone.",
        ),
    ),
    _guide(
        "admin-google", (Role.ADMIN,), "/admin/settings",
        ("إزاي أربط Google لقايمة عناوين الميل", "How do I link Google for the mail address list"),
        (
            "اربط Google، جوجل، قايمة العناوين، aliases، مزامنة العناوين، ربط جوجل",
            "connect Google, Google, address list, aliases, sync addresses, link Google",
        ),
        [
            "افتح «الإعدادات و AI» ثم قسم «الإيميل».",
            "في «مزامنة العناوين مع Google» املا «Client ID» و«Client Secret» (بتلصقهم انت) واحفظ.",
            "انسخ عنوان إعادة التوجيه اللي بتحطه في Authorized redirect URIs في Google Cloud.",
            "اضغط «اربط Google» ووافق على قراءة العناوين بس.",
        ],
        [
            "Open «Settings & AI» and then the «Email» section.",
            "Under «Sync aliases with Google» fill the «Client ID» and «Client Secret» (you paste them) and save.",
            "Copy the redirect address and add it to Authorized redirect URIs in Google Cloud.",
            "Press «Connect Google» and allow read access to the addresses only.",
        ],
    ),
    _guide(
        "admin-clients", (Role.ADMIN,), "/admin/clients",
        ("إزاي أشوف أو أعدّل بيانات العملاء الحقيقية", "How do I see or edit the clients' real details"),
        (
            "بيانات العملاء، أكواد العملاء، كود العميل، دوّر على عميل، اسم العميل الحقيقي، عميل جديد، عدّل عميل، رقم العميل، "
            "إيميل العميل، ملف العميل، تاسكات العميل",
            "client records, client codes, client code, find a client, the client's real name, new client, edit a client, "
            "the client's number, the client's e-mail, client profile, client tasks",
        ),
        [
            "افتح «بيانات العملاء» من قسم «الشغل».",
            "دوّر بالكود أو الاسم أو التليفون أو الإيميل. جنب كل عميل «عدد التاسكات» و«المتطلبات».",
            "اضغط «ملف» تفتح ملف العميل («تاسكات العميل» و«المتطلبات والملاحظات»).",
            "اضغط «تعديل» لتعديل عميل، أو «عميل جديد» لإضافة واحد، واحفظ.",
        ],
        [
            "Open «Client records» in the «Work» section.",
            "Search by code, name, phone or e-mail. Each client shows «Tasks» and «Requirements».",
            "Press «Profile» to open the client's profile («Client tasks» and «Requirements & notes»).",
            "Press «Edit» to change a client, or «New client» to add one, and save.",
        ],
        note=(
            "الصفحة دي للأدمن بس وفيها الأسماء والأرقام الحقيقية. كل فتح للهوية بيتسجل في سجل السيستم.",
            "This page is the admin's only and holds the real names and numbers. Every opening of an identity is written to the system's log.",
        ),
    ),
    _guide(
        "admin-requirement", (Role.ADMIN,), "/admin/clients",
        ("إزاي أضيف متطلب أو ملاحظة لعميل", "How do I add a requirement or note to a client"),
        (
            "متطلبات العميل، ضيف متطلب، ملاحظة على العميل، شروط العميل، طلبات العميل",
            "client requirements, add a requirement, note on the client, the client's conditions",
        ),
        [
            "افتح «بيانات العملاء» واضغط «ملف» على العميل.",
            "في «المتطلبات والملاحظات» اختار «النوع» واكتب «المتطلب».",
            "اضغط «ضيف متطلب». هتظهر للمترجم في صفحة أي تاسك للعميل ده، فاكتب المتطلب نفسه من غير اسم العميل ولا بياناته.",
        ],
        [
            "Open «Client records» and press «Profile» on the client.",
            "In «Requirements & notes» pick the «Kind» and write the «Requirement».",
            "Press «Add requirement». The translator sees it on any task of that client, so write the requirement itself, without the client's name or details.",
        ],
    ),
    _guide(
        "admin-delete-clients", (Role.ADMIN,), "/admin/clients",
        ("إزاي أمسح عملاء", "How do I delete clients"),
        (
            "امسح عميل، مسح العملاء، احذف عميل، امسح المحدّد، مسح نهائي للعملاء",
            "delete a client, delete clients, remove a client, delete selected",
        ),
        [
            "افتح «بيانات العملاء» وعلّم العملاء (أو «حدّد الكل»).",
            "اضغط «امسح المحدّد» وراجع اللي هيتمسح.",
            "علّم خانة الفهم (إن ده مسح نهائي)، واكتب «باسورد الأدمن بتاعك»، واضغط «امسح العملاء دول». هتنزل نسخة احتياطية.",
        ],
        [
            "Open «Client records» and tick the clients (or «Select all»).",
            "Press «Delete selected» and check what goes.",
            "Tick the box saying you understand it is permanent, type «Your admin password» and press «Delete these clients». A backup downloads.",
        ],
        note=(
            "مفيش رجوع. العميل اللي عليه تاسكات شغالة مش بيتمسح.",
            "There is no undo. A client with running tasks is not deleted.",
        ),
    ),
    _guide(
        "admin-reset", (Role.ADMIN,), "/admin",
        ("إزاي أمسح كل التاسكات أو الميلات أو الموظفين (ريستارت)", "How do I wipe all tasks, mail or staff (reset)"),
        (
            "ريستارت، امسح كل التاسكات، امسح كل الميلات، امسح كل الموظفين، ابدأ من الأول، تصفير النظام، منطقة خطر",
            "reset, delete every task, delete all mail, delete all staff, start over, wipe, danger zone",
        ),
        [
            "في قسم «منطقة خطر» اختار «ريستارت التاسكات» أو «مسح الميلات» أو «ريستارت الموظفين».",
            "راجع «اللي هيتمسح» و«اللي بيفضل».",
            "علّم خانة الفهم، واكتب «باسورد الأدمن بتاعك»، واضغط زرار المسح. بينزل لك ملف JSON فيه كل اللي اتمسح.",
        ],
        [
            "In the «Danger zone» section pick «Reset all tasks», «Delete all mail» or «Reset all staff».",
            "Check «What goes» and «What stays».",
            "Tick the understanding box, type «Your admin password» and press the delete button. A JSON file of everything deleted downloads to you.",
        ],
        note=(
            "مفيش رجوع، والملف مابيتحفظش على السيرفر: احتفظ بيه. 5 محاولات باسورد غلط في 15 دقيقة بتقفل الباب.",
            "There is no undo and the file is not kept on the server: keep it. Five wrong passwords in 15 minutes shut the door.",
        ),
    ),
    # ------------------------------------------------------------------------------------------------------------------
    # CRM: the real-estate branch's sheets (09/11/2026), nothing to do with the translation side.
    # ------------------------------------------------------------------------------------------------------------------
    _guide(
        "crm-sheet-new", (Role.ADMIN,), "/crm",
        ("إزاي أعمل شيت CRM وأديه لحد من الفريق", "How do I make a CRM sheet and give it to someone"),
        (
            "شيت crm، شيت جديد، عقارات، اعمل شيت، ادي الشيت، وزع الشيت، ضيف صفوف، الصق اسماء وارقام، مدير crm",
            "crm sheet, new sheet, real estate, make a sheet, give the sheet, hand out, add rows, paste names and numbers, crm manager",
        ),
        [
            "من قسم «الشغل» افتح «شيتات CRM» واضغط «شيت جديد».",
            "اكتب اسم الشيت واختار مين من الفريق هياخده (ممكن نفسك) واضغط «اعمل الشيت».",
            "افتح الشيت واضغط «ضيف صفوف»: اكتب أو الصق كل واحد في سطر، الاسم والرقم، وتقدر تزود تجاري أو سكني واسم المشروع والملاحظات.",
            "تقدر تصحح الاسم والرقم من الخانة نفسها، وتحوّل الشيت لحد تاني من «صاحب الشيت».",
        ],
        [
            "In the «Work» section open «CRM sheets» and press «New sheet».",
            "Write the sheet's name, pick who on the team gets it (you may pick yourself) and press «Make the sheet».",
            "Open the sheet and press «Add rows»: type or paste one person per line, the name and the number, and you may add commercial or residential, the project and the feedback.",
            "You can correct a name or a number in its cell, and hand the sheet to someone else from «Sheet holder».",
        ],
        cap="runs_crm",
        starter=(Role.CRM,),
    ),
    _guide(
        "crm-status", (Role.CRM, Role.ADMIN), "/crm",
        ("إزاي أغيّر حالة حد في شيت CRM وأكتب ملاحظاته", "How do I set where someone stands on a CRM sheet and write their feedback"),
        (
            "الحالة، المرحلة، عميل جديد، مردش، متابعة، ميتنج، متابعة بعد الميتنج، الغاء، مبقاش مهتم، متابعة بعد 10 ايام، "
            "تجاري، سكني، اسم المشروع، ملاحظات العميل، فيدباك، غير الحالة، شيتي، مين اكلمه النهارده",
            "status, stage, fresh lead, no answer, follow up, meeting, follow up after meeting, cancellation, not interested, "
            "after 10 days, commercial, residential, project, feedback, change the status, my sheet, who to call today",
        ),
        [
            "من قسم «الشغل» افتح «شيتات CRM» واضغط «افتح» على الشيت بتاعك.",
            "في عمود «الحالة» اختار المرحلة: «عميل جديد» أو «عميل جديد مردّش» أو «متابعة» أو «ميتنج» أو «متابعة بعد الميتنج» أو "
            "«إلغاء (مبقاش مهتم)» أو «متابعة ومردّش» أو «متابعة بعد 10 أيام». بتتحفظ أول ما تختار.",
            "بعد المكالمة اختار «تجاري / سكني» واكتب «اسم المشروع» و«ملاحظات العميل»؛ بيتحفظوا أول ما تسيب الخانة.",
            "اللي اخترتله «متابعة بعد 10 أيام» بيظهر تحت حالته يوم مكالمته، ومن «اعرض» اختار «جه ميعاد مكالمتهم» تشوف اللي لازم تكلمهم.",
        ],
        [
            "In the «Work» section open «CRM sheets» and press «Open» on your sheet.",
            "In the «Status» column pick the stage: Fresh lead, No answer - fresh lead, Follow up, Meeting, Follow up after meeting, "
            "Cancellation, Follow up - no answer or Follow up after 10 days. It saves as soon as you pick.",
            "After the call pick «Commercial / Residential» and write the «Project name» and the «Feedback»; they save when you leave the box.",
            "A lead set to Follow up after 10 days shows their call day under the stage, and «Show» > «Due for a call» lists who to call now.",
        ],
        starter=(Role.CRM,),
    ),
    _guide(
        "crm-contact", (Role.CRM,), "/crm",
        ("إزاي أكلّم حد من شيت CRM", "How do I contact someone from a CRM sheet"),
        (
            "اتصل، كلمه، واتساب، رقمي، التواصل، ابعتله، رقم الشركة، مش عارف ابعت واتساب",
            "call, phone them, whatsapp, my number, contact, write to them, cannot send whatsapp",
        ),
        [
            "افتح الشيت بتاعك من «شيتات CRM».",
            "في عمود «التواصل»: «اتصل» بيفتح الاتصال من موبايلك على الرقم، و«واتساب» بيفتح الشات معاه على رقم الواتساب اللي الأدمن حدده ليك.",
            "واتساب مابيسمحش نبدأ إحنا الكلام من غير قالب متوافق عليه: لو الشخص لسه مابعتلكش، «واتساب» بيقولك كده، وأول ما يبعت الشات بيفتح.",
        ],
        [
            "Open your sheet from «CRM sheets».",
            "In the «Contact» column: «Call» dials the number from your phone, and «WhatsApp» opens the chat with them on the WhatsApp number the owner set for you.",
            "WhatsApp does not let us write first without an approved template: if the person has not written to you yet, «WhatsApp» says so, and the chat opens once they do.",
        ],
        starter=(Role.CRM,),
    ),
)

BY_ID = {guide.id: guide for guide in GUIDES}


def for_user(user):
    """The guides this person may be told, in the catalog's order."""
    return [guide for guide in GUIDES if guide.shown_to(user)]
