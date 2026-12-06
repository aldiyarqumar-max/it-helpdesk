"""Демо деректер: python manage.py seed_demo

Барлық демо пайдаланушылардың құпиясөзі DEMO_PASSWORD орта айнымалысынан
алынады (әдепкі: Demo12345!). Жарияланған нұсқада оны міндетті түрде өзгертіңіз.
"""
import os
import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Department, Profile
from tickets.models import Category, Comment, Ticket, TicketHistory


class Command(BaseCommand):
    help = "Демо бөлімдер, санаттар, пайдаланушылар мен өтінімдер жасайды"

    def handle(self, *args, **options):
        password = os.environ.get("DEMO_PASSWORD", "Demo12345!")
        random.seed(31)

        deps = {}
        for name, floor in [("Бухгалтерия", "2-қабат"), ("Кадр бөлімі", "3-қабат"),
                            ("Сату бөлімі", "1-қабат"), ("IT бөлімі", "4-қабат")]:
            deps[name], _ = Department.objects.get_or_create(name=name, defaults={"floor": floor})

        def make_user(username, first, last, role, dep, superuser=False):
            user, created = User.objects.get_or_create(
                username=username, defaults={"first_name": first, "last_name": last,
                                             "email": f"{username}@demo.kz"})
            if created:
                user.set_password(password)
                if superuser:
                    user.is_staff = user.is_superuser = True
                user.save()
            user.profile.role = role
            user.profile.department = deps[dep]
            user.profile.save()
            return user

        R = Profile.Role
        manager = make_user("manager", "Ерлан", "Басшыбаев", R.MANAGER, "IT бөлімі", superuser=True)
        it1 = make_user("it_aidos", "Айдос", "Серікұлы", R.SPECIALIST, "IT бөлімі")
        it2 = make_user("it_dana", "Дана", "Нұрланқызы", R.SPECIALIST, "IT бөлімі")
        emp1 = make_user("employee", "Асель", "Жұмабаева", R.EMPLOYEE, "Бухгалтерия")
        emp2 = make_user("bolat", "Болат", "Қасымов", R.EMPLOYEE, "Кадр бөлімі")
        emp3 = make_user("madina", "Мадина", "Ахметова", R.EMPLOYEE, "Сату бөлімі")

        cats = {}
        for name, desc, assignee in [
            ("Компьютер / ноутбук", "Іске қосылмайды, баяу жұмыс істейді", None),
            ("Принтер / сканер", "Басып шығару, картридж, сканерлеу", it2),
            ("Желі және интернет", "Wi-Fi, кабель, VPN", it1),
            ("Электрондық пошта", "Outlook, пошта жәшігі", None),
            ("1С / бағдарламалар", "Бағдарлама орнату, лицензия", None),
            ("Қолжетімділік / құпиясөз", "Құпиясөзді қалпына келтіру, жаңа аккаунт", it1),
        ]:
            cats[name], _ = Category.objects.get_or_create(
                name=name, defaults={"description": desc, "default_assignee": assignee})

        if Ticket.objects.exists():
            self.stdout.write(self.style.WARNING("Өтінімдер бұрыннан бар - тек пайдаланушылар жаңартылды."))
            return

        S, P = Ticket.Status, Ticket.Priority
        samples = [
            (emp1, "Принтер басып шығармайды", "Принтер HP LaserJet қағазды тартпайды, экранда 'Paper jam' қатесі шығады.", "Принтер / сканер", P.HIGH, S.IN_PROGRESS, it2, "", 3),
            (emp1, "1С бағдарламасы ашылмайды", "Таңертеңнен бері 1С:Бухгалтерия іске қосылғанда лицензия қатесін береді.", "1С / бағдарламалар", P.CRITICAL, S.NEW, None, "", 5),
            (emp2, "Wi-Fi жиі үзіледі", "3-қабаттағы кабинетте Wi-Fi әр 10 минут сайын үзіліп қалады.", "Желі және интернет", P.MEDIUM, S.WAITING, it1, "", 30),
            (emp2, "Поштаға кіре алмаймын", "Outlook құпиясөзді қайта-қайта сұрайды, хаттар келмейді.", "Электрондық пошта", P.HIGH, S.CLOSED, it1,
             "Домен құпиясөзі мерзімі өткен. Құпиясөз ауыстырылып, Outlook профилі қайта бапталды. Хаттар келіп жатыр.", 50),
            (emp3, "Ноутбук өте баяу жұмыс істейді", "Ноутбук қосылуына 10 минут кетеді, Excel қатып қалады.", "Компьютер / ноутбук", P.LOW, S.NEW, None, "", 10),
            (emp3, "Жаңа қызметкерге аккаунт ашу", "Сату бөліміне жаңа маман келді, пошта мен 1С аккаунты керек.", "Қолжетімділік / құпиясөз", P.MEDIUM, S.CLOSED, it1,
             "Домен аккаунты, пошта жәшігі және 1С пайдаланушысы құрылды. Деректер қызметкерге берілді.", 80),
            (emp1, "Сканер құжатты PDF-ке сақтамайды", "Сканерлегенде файл бос болып сақталады.", "Принтер / сканер", P.LOW, S.CANCELLED, None, "", 100),
            (emp2, "Мониторда жолақтар пайда болды", "Мониторда тік жасыл жолақтар бар, кабельді ауыстырып көрдім.", "Компьютер / ноутбук", P.MEDIUM, S.IN_PROGRESS, it2, "", 40),
        ]
        now = timezone.now()
        for author, title, desc, cat, prio, status, assignee, resolution, hours_ago in samples:
            t = Ticket.objects.create(
                title=title, description=desc, category=cats[cat], priority=prio,
                status=status, created_by=author, assigned_to=assignee, resolution=resolution,
                location=author.profile.department.floor,
            )
            created = now - timedelta(hours=hours_ago)
            fields = {"created_at": created, "due_at": created + timedelta(hours=Ticket.SLA_HOURS[prio])}
            if status == S.CLOSED:
                fields["closed_at"] = created + timedelta(hours=random.randint(1, 6))
                fields["rating"] = random.choice([4, 5])
            Ticket.objects.filter(pk=t.pk).update(**fields)
            TicketHistory.objects.create(ticket=t, user=author, action="Өтінім құрылды")
            if assignee:
                TicketHistory.objects.create(ticket=t, user=assignee, action="Өтінімді өзіне алды")
                Comment.objects.create(ticket=t, author=assignee, text="Өтініміңіз қабылданды, қарап жатырмын.")
            if status == S.WAITING:
                Comment.objects.create(ticket=t, author=assignee,
                                       text="Роутерге жақын отырсаңыз да үзіле ме? Жауап беріңізші.")
                Comment.objects.create(ticket=t, author=assignee, is_internal=True,
                                       text="3-қабаттағы access point ескі, ауыстыру керек болуы мүмкін.")
            if status == S.CLOSED:
                TicketHistory.objects.create(ticket=t, user=assignee, action="Өтінім жабылды")

        self.stdout.write(self.style.SUCCESS(
            f"Демо деректер дайын! Пайдаланушылар: manager, it_aidos, it_dana, employee, bolat, madina "
            f"(құпиясөз: {password})"))
