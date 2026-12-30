"""Paneldagi yo'riqnoma: har bir bo'lim qanday ishlashi, qadamma-qadam.

Matnlar o'zbekcha kalit sifatida yoziladi, tarjimasi core/locales kataloglarida.
"""
from django.urls import reverse


def _s(id, icon, tone, title, intro, steps, links=(), tip="", roles="abt"):
    return {"id": id, "icon": icon, "tone": tone, "title": title, "intro": intro, "steps": steps,
            "links": links, "tip": tip, "roles": roles}


SECTIONS = [
    _s("start", "sparkles", "o", "Ishni nimadan boshlash kerak",
       "Yangi tizimni to'liq ishga tushirish tartibi.", [
           "Bosh filialni va qolgan filiallarni qo'shing.",
           "Fanlarni tekshiring: logistika, matematika, ona tili, kimyo, ingliz tili tayyor, boshqasini o'zingiz qo'shasiz.",
           "Kurs yarating, ichiga darslik va darslarni joylang.",
           "O'qituvchi qo'shing, guruh oching va guruhga kurs, o'qituvchi, oylik to'lovni belgilang.",
           "O'quvchilarni qo'shing: bittalab, ko'plab yoki Excel orqali.",
           "Lid forma yarating va havolasini Instagram profilingizga qo'ying.",
       ], [("Filiallar", "crm_branches"), ("Kurslar", "courses"), ("Guruhlar", "groups")], roles="a"),
    _s("branches", "branch", "", "Filiallar",
       "Cheklanmagan sonda filial ochiladi, hammasi bitta bosh filialga bog'lanadi.", [
           "«Filial qo'shish» tugmasini bosing, nom, shahar va telefonni kiriting.",
           "Filial adminini yarating va unga filialni tanlang. U faqat o'z filialini ko'radi.",
           "Filial sahifasida «O'quvchi biriktirish» orqali o'quvchilarni bir vaqtda ko'chiring.",
           "Filial hisobotida kirim, xarajat, foyda, lid, guruh va qarzdorlar ko'rinadi. Uni Excel yoki PDF qilib yuklab oling.",
       ], [("Filiallar", "crm_branches"), ("Filial adminlari", "crm_branch_admins")], roles="a"),
    _s("leads", "leads", "o", "Lidlar: Instagramdan o'quvchigacha",
       "Mijoz ma'lumoti avtomatik CRMga tushadi, siz faqat bosqichini surib borasiz.", [
           "Lid formalar bo'limida forma yarating: sarlavha, narx, afzallik va savolni o'zingiz yozasiz.",
           "Havolani Instagram profili (bio), story, target reklama yoki QR kodga qo'ying. Reklama to'xtasa ham havola ishlaydi.",
           "Mijoz ism va telefonini qoldirsa, lid doskaning «Yangi» ustunida chiqadi va Telegramga xabar keladi.",
           "Mijoz botni ochsa, bot tanlangan kurs haqida ma'lumotni o'zi yuboradi.",
           "Qo'ng'iroq qiling, izoh yozing, keyingi aloqa vaqtini belgilang va kartani keyingi bosqichga suring.",
           "Kelishilsa, «O'quvchiga aylantirish» tugmasi login va parolni o'zi yaratadi.",
       ], [("Lidlar", "landing_leads"), ("Lid formalar", "crm_lead_forms")],
       "Har bir reklama uchun alohida forma oching: qaysi biri ko'proq o'quvchi keltirganini ko'rasiz.", roles="ab"),
    _s("instagram", "instagram", "r", "Instagram Lead Ads ulash",
       "Bu ixtiyoriy. Instagramning o'zidagi formani to'ldirgan mijozlar ham CRMga tushadi.", [
           "developers.facebook.com saytida ilova yarating va Webhooks xizmatini qo'shing.",
           "Integratsiya sahifasidagi Callback URL va Verify token qiymatlarini Metaga nusxalang.",
           "Page obyekti uchun leadgen maydoniga obuna bo'ling.",
           "App secret va sahifa tokenini integratsiya sahifasiga kiriting.",
           "Metaning Lead Ads testlash vositasidan sinov lid yuboring. U «So'nggi so'rovlar» ro'yxatida chiqadi.",
       ], [("Instagram va webhook", "integrations")], roles="a"),
    _s("bot", "bot", "", "Telegram bot",
       "Bot sayt bilan bitta bazada ishlaydi va o'zbek, rus, ingliz tillarida javob beradi.", [
           "@BotFather orqali bot oching va tokenni bot sahifasiga kiriting.",
           "Botga /myid yozing, chiqqan raqamni Chat ID maydoniga qo'ying: yangi lidlar shu chatga keladi.",
           "Har bir filialning o'z chatini filial sozlamasida ulash mumkin.",
           "Mijoz botda filial va kursni tanlab ariza qoldiradi, o'quvchi esa natijasini ko'radi.",
       ], [("Telegram bot", "bot_settings")], roles="a"),
    _s("courses", "course", "g", "Kurs, darslik va darslar",
       "Kurs ichida darsliklar, darslik ichida video, matn va fayl darslar turadi.", [
           "Kurs yarating va fanini tanlang.",
           "Kursga darslik qo'shing.",
           "Darslikda «Video dars», «Matnli dars» yoki «Fayl dars» tugmasini bosing.",
           "Darslar tartibini o'q tugmalari bilan o'zgartiring.",
           "Kursni guruhga biriktiring. Guruhdagi hamma o'quvchi darslarni ko'radi.",
       ], [("Kurslar", "courses"), ("Darsliklar", "textbooks")]),
    _s("tests", "test", "o", "Testlar va baholash",
       "Variantli va rasmli savollarni tizim, yozma javoblarni o'qituvchi tekshiradi.", [
           "Test yarating: vaqt, o'tish foizi va urinishlar sonini belgilang.",
           "Savollarni qo'shing va to'g'ri javobni belgilang.",
           "Test holatini «Ochiq» qiling.",
           "«Ruxsat berish» tugmasi orqali guruhga yoki alohida o'quvchilarga ruxsat bering.",
           "Yozma javoblar «Tekshirish» belgisi bilan chiqadi. Ball va izoh qo'ying, o'quvchiga xabar boradi.",
       ], [("Testlar", "tests"), ("Statistika", "stats")]),
    _s("final", "lock", "r", "Yakuniy test va yopiq guruh",
       "Testdan o'tgan o'quvchi yopiq Telegram guruhga faqat o'z akkaunti bilan, belgilangan marta kira oladi.", [
           "Yopiq guruh oching va botni admin qiling. «Foydalanuvchilarni taklif qilish» huquqini bering.",
           "Test sozlamasida «Yakuniy test» belgisini yoqing, guruh ID va havola sonini kiriting (odatda 2 marta).",
           "Bot sahifasida «Tekshirish» tugmasi bilan huquqlar to'g'riligini ko'ring.",
           "O'quvchi testdan o'tgach Telegramini bog'laydi va shaxsiy havolasini oladi.",
           "Havolani boshqa odam ishlatsa, bot so'rovni rad etadi va urinish hisobotda ko'rinadi.",
       ], [("Yopiq guruh havolalari", "crm_telegram_invites")],
       "Kerak bo'lsa, havolalar sahifasida o'quvchiga qo'shimcha imkoniyat berasiz.", roles="ab"),
    _s("money", "money", "g", "To'lov, xarajat va foyda",
       "Moliya filiallar kesimida o'zi hisoblanadi.", [
           "Guruhda oylik to'lov summasini kiriting. Qarzdorlik shu summadan hisoblanadi.",
           "To'lovni kiriting: o'quvchi, guruh, oy va to'lov turi.",
           "Ijara, maosh, reklama kabi xarajatlarni kategoriyasi bilan yozing.",
           "«Foyda va zarar» sahifasida kirim, xarajat, sof foyda va marjani oyma-oy ko'ring.",
           "Qarzdorlar ro'yxatidan bir bosishda to'lov kiritiladi.",
       ], [("To'lovlar", "crm_payments"), ("Qarzdorlar", "crm_debtors"), ("Foyda va zarar", "crm_pnl")], roles="ab"),
    _s("students", "users", "", "O'quvchi, guruh va davomat",
       "O'quvchining darsi, testi, davomati va to'lovi bitta sahifada.", [
           "O'quvchini qo'shing. Login va parol bir marta ko'rsatiladi, nusxalab bering.",
           "Guruh sahifasida o'quvchini qo'shing, chiqaring yoki boshqa guruhga o'tkazing.",
           "Har dars kuni «Davomat» tugmasini bosing, kelmaganlarni belgilab saqlang.",
           "O'quvchi sahifasida o'zlashtirish foizi, test natijalari va davomatni ko'ring.",
       ], [("O'quvchilar", "students"), ("Guruhlar", "groups")]),
    _s("site", "globe", "y", "Sayt va tarjimalar",
       "Bosh sahifadagi matn, rasm, yangilik va savollar paneldan o'zgaradi.", [
           "«Sayt kontenti» bo'limida kerakli yorliqni oching va matnni tahrirlang.",
           "Kurs, yangilik, ustoz va fikrlarni qo'shing yoki yashirib qo'ying.",
           "«Tarjimalar» yorlig'ida o'zingiz yozgan matnlarning ruscha va inglizchasini kiriting.",
       ], [("Sayt kontenti", "landing_settings"), ("Tarjimalar", "landing_translations")], roles="a"),
]


def sections_for(user):
    role = "a" if user.is_admin_role else "b" if user.is_branch_admin_role else "t"
    admin_only = {"crm_branches", "crm_branch_admins"}
    out = []
    for s in SECTIONS:
        if role in s["roles"]:
            links = [(label, reverse("panel:" + name)) for label, name in s["links"]
                     if role == "a" or name not in admin_only]
            out.append({**s, "links": links})
    return out
