from __future__ import annotations

import sys
from werkzeug.security import generate_password_hash

from app import create_app
from app.db import get_db


def one(db, sql, params=()):
    return db.execute(sql, params).fetchone()


def ensure_user(db, email, name, phone, city, role, password_hash):
    row = one(db, "SELECT id FROM users WHERE email=?", (email,))
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO users(email,password_hash,full_name,phone,city,role) VALUES (?,?,?,?,?,?)",
        (email, password_hash, name, phone, city, role),
    )
    return cur.lastrowid


def ensure_category(db, name, slug, description, sort_order, parent_id=None):
    row = one(db, "SELECT id FROM categories WHERE slug=?", (slug,))
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO categories(parent_id,name,slug,description,sort_order,is_active) VALUES (?,?,?,?,?,1)",
        (parent_id, name, slug, description, sort_order),
    )
    return cur.lastrowid


def ensure_service(db, specialist_id, category_id, title, description, price_from, price_unit="за услугу", is_active=1):
    row = one(db, "SELECT id FROM services WHERE specialist_id=? AND title=?", (specialist_id, title))
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO services(specialist_id,category_id,title,description,price_from,price_unit,is_active) "
        "VALUES (?,?,?,?,?,?,?)",
        (specialist_id, category_id, title, description, price_from, price_unit, is_active),
    )
    return cur.lastrowid


def ensure_task(
    db, customer_id, category_id, title, description, city, budget_min, budget_max,
    status="open", deadline=None, source_service_id=None,
):
    row = one(db, "SELECT id FROM tasks WHERE customer_id=? AND title=?", (customer_id, title))
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO tasks(customer_id,category_id,source_service_id,title,description,city,budget_min,budget_max,deadline,status) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (customer_id, category_id, source_service_id, title, description, city, budget_min, budget_max, deadline, status),
    )
    return cur.lastrowid


def ensure_proposal(db, task_id, specialist_id, cover_letter, price, estimated_days, status="pending"):
    row = one(db, "SELECT id FROM proposals WHERE task_id=? AND specialist_id=?", (task_id, specialist_id))
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO proposals(task_id,specialist_id,cover_letter,price,estimated_days,status) VALUES (?,?,?,?,?,?)",
        (task_id, specialist_id, cover_letter, price, estimated_days, status),
    )
    return cur.lastrowid


def ensure_order(db, task_id, proposal_id, customer_id, specialist_id, agreed_price, status="active", completed=False):
    row = one(db, "SELECT id FROM orders WHERE task_id=?", (task_id,))
    if row:
        return row["id"]
    if completed:
        cur = db.execute(
            "INSERT INTO orders(task_id,proposal_id,customer_id,specialist_id,agreed_price,status,completed_at) "
            "VALUES (?,?,?,?,?,?,Now())",
            (task_id, proposal_id, customer_id, specialist_id, agreed_price, status),
        )
    else:
        cur = db.execute(
            "INSERT INTO orders(task_id,proposal_id,customer_id,specialist_id,agreed_price,status) "
            "VALUES (?,?,?,?,?,?)",
            (task_id, proposal_id, customer_id, specialist_id, agreed_price, status),
        )
    return cur.lastrowid


def ensure_message(db, order_id, sender_id, body):
    if not one(db, "SELECT id FROM messages WHERE order_id=? AND sender_id=? AND body=?", (order_id, sender_id, body)):
        db.execute("INSERT INTO messages(order_id,sender_id,body) VALUES (?,?,?)", (order_id, sender_id, body))


def ensure_review(db, order_id, reviewer_id, reviewee_id, rating, comment):
    if not one(db, "SELECT id FROM reviews WHERE order_id=? AND reviewer_id=?", (order_id, reviewer_id)):
        db.execute(
            "INSERT INTO reviews(order_id,reviewer_id,reviewee_id,rating,comment) VALUES (?,?,?,?,?)",
            (order_id, reviewer_id, reviewee_id, rating, comment),
        )


def ensure_favorite(db, user_id, specialist_id):
    if not one(db, "SELECT user_id FROM favorites WHERE user_id=? AND specialist_id=?", (user_id, specialist_id)):
        db.execute("INSERT INTO favorites(user_id,specialist_id) VALUES (?,?)", (user_id, specialist_id))


def ensure_notification(db, user_id, title, body, url, is_read=0):
    if not one(db, "SELECT id FROM notifications WHERE user_id=? AND title=? AND body=?", (user_id, title, body)):
        db.execute(
            "INSERT INTO notifications(user_id,title,body,url,is_read) VALUES (?,?,?,?,?)",
            (user_id, title, body, url, is_read),
        )


def ensure_report(db, reporter_id, target_user_id, task_id, reason, status="new", admin_comment=""):
    if not one(db, "SELECT id FROM reports WHERE reporter_id=? AND reason=?", (reporter_id, reason)):
        db.execute(
            "INSERT INTO reports(reporter_id,target_user_id,task_id,reason,status,admin_comment) VALUES (?,?,?,?,?,?)",
            (reporter_id, target_user_id, task_id, reason, status, admin_comment),
        )


def ensure_admin_action(db, admin_id, action, target_type, target_id, details):
    if not one(
        db,
        "SELECT id FROM admin_actions WHERE admin_id=? AND [action]=? AND target_type=? AND target_id=? AND details=?",
        (admin_id, action, target_type, target_id, details),
    ):
        db.execute(
            "INSERT INTO admin_actions(admin_id,[action],target_type,target_id,details) VALUES (?,?,?,?,?)",
            (admin_id, action, target_type, target_id, details),
        )


def seed_demo(password: str = "DemoPass123!") -> None:
    db = get_db()
    password_hash = generate_password_hash(password)

    accounts = {
        "customer": ("customer@example.local", "Анна Смирнова", "+7 916 420-11-05", "Москва", "customer"),
        "dmitry": ("dmitry@example.local", "Дмитрий Козлов", "+7 912 855-32-19", "Ижевск", "customer"),
        "elena": ("elena@example.local", "Елена Морозова", "+7 917 204-88-40", "Казань", "customer"),
        "sergey": ("sergey@example.local", "Сергей Новиков", "+7 921 530-77-12", "Санкт-Петербург", "customer"),
        "master": ("master@example.local", "Иван Петров", "+7 915 310-44-21", "Москва", "specialist"),
        "designer": ("designer@example.local", "Мария Волкова", "+7 921 890-15-64", "Санкт-Петербург", "specialist"),
        "tutor": ("tutor@example.local", "Ольга Соколова", "+7 916 742-90-11", "Москва", "specialist"),
        "pc": ("pc@example.local", "Алексей Орлов", "+7 912 401-65-80", "Ижевск", "specialist"),
        "photo": ("photo@example.local", "Ксения Лебедева", "+7 917 612-39-08", "Казань", "specialist"),
        "cleaner": ("cleaner@example.local", "Наталья Егорова", "+7 903 288-54-17", "Москва", "specialist"),
        "delivery": ("delivery@example.local", "Павел Фёдоров", "+7 921 445-23-90", "Санкт-Петербург", "specialist"),
        "admin": ("admin@example.local", "Администратор системы", "+7 495 100-00-01", "Москва", "admin"),
    }
    ids = {
        key: ensure_user(db, email, name, phone, city, role, password_hash)
        for key, (email, name, phone, city, role) in accounts.items()
    }

    categories = {r["slug"]: r["id"] for r in db.execute("SELECT id,slug FROM categories").fetchall()}
    subcategories = [
        ("Сборка мебели", "furniture-assembly", "Сборка корпусной и встроенной мебели на дому", 15, "remont"),
        ("Генеральная уборка", "deep-cleaning", "Комплексная уборка квартир и уборка после ремонта", 25, "home"),
        ("Подготовка к ЕГЭ и ОГЭ", "exam-prep", "Индивидуальные занятия по математике и информатике", 35, "education"),
        ("Веб-дизайн и интерфейсы", "web-design", "Проектирование сайтов, лендингов и UI-китов", 45, "design-dev"),
        ("Настройка ПК и сетей", "pc-networks", "Диагностика компьютеров, установка ОС и Wi-Fi", 95, "computer-help"),
    ]
    for name, slug, desc, order_num, parent_slug in subcategories:
        categories[slug] = ensure_category(db, name, slug, desc, order_num, categories.get(parent_slug))

    profiles = [
        ("master", "Мастер по ремонту и сборке мебели", "Сборка мебели, установка полок, розеток и мелкий бытовой ремонт. Работаю аккуратно, привожу собственный инструмент.", 7, "В течение часа"),
        ("designer", "Веб-дизайнер и UX-специалист", "Проектирую понятные интерфейсы, адаптивные лендинги и дизайн-системы для малого бизнеса и сервисов.", 5, "В течение дня"),
        ("tutor", "Репетитор по математике и информатике", "Готовлю школьников к ОГЭ и ЕГЭ, помогаю подтянуть алгебру, геометрию и программирование на Python.", 8, "В течение часа"),
        ("pc", "Компьютерный мастер и сетевой инженер", "Диагностика ПК и ноутбуков, замена термопасты, настройка Windows, домашних роутеров и локальных сетей.", 6, "В течение часа"),
        ("photo", "Фотограф и видеомонтажёр", "Репортажная и предметная съёмка, цветокоррекция, монтаж роликов для бизнеса и мероприятий.", 4, "В течение дня"),
        ("cleaner", "Специалист по клинингу и помощи по дому", "Поддерживающая и генеральная уборка квартир, мытьё окон, уборка после ремонта с безопасной химией.", 5, "В течение часа"),
        ("delivery", "Грузоперевозки и аккуратные переезды", "Квартирные и офисные переезды, доставка мебели и техники по городу с погрузкой и подъёмом.", 9, "В течение часа"),
    ]
    for key, headline, about, years, response_time in profiles:
        if not one(db, "SELECT user_id FROM specialist_profiles WHERE user_id=?", (ids[key],)):
            db.execute(
                "INSERT INTO specialist_profiles(user_id,headline,about,experience_years,response_time) VALUES (?,?,?,?,?)",
                (ids[key], headline, about, years, response_time),
            )

    services_data = [
        ("master", "furniture-assembly", "Сборка мебели и установка полок", "Сборка шкафов, комодов, кухонных модулей и монтаж полок по уровню.", 4500, "за услугу", 1),
        ("master", "remont", "Мелкий бытовой ремонт за час", "Замена розеток, замков, смесителей и регулировка дверей.", 1600, "в час", 1),
        ("designer", "web-design", "Дизайн лендинга под ключ", "Прототип, адаптивный макет для десктопа и мобильных, подготовка UI-кита.", 14000, "за услугу", 1),
        ("designer", "design-dev", "Аудит и редизайн интерфейса", "Разбор текущего сайта и подготовка улучшенных экранов в Figma.", 8500, "за услугу", 1),
        ("tutor", "exam-prep", "Подготовка к ЕГЭ по математике", "Индивидуальные занятия по профильной математике с разбором второй части.", 1800, "в час", 1),
        ("tutor", "education", "Репетитор по информатике и Python", "Алгоритмы, структуры данных, школьная программа и экзаменационные задачи.", 1600, "в час", 1),
        ("pc", "pc-networks", "Диагностика и чистка ПК или ноутбука", "Полная диагностика, чистка от пыли, замена термопасты, проверка температур.", 2200, "за услугу", 1),
        ("pc", "computer-help", "Настройка Wi-Fi роутера и домашней сети", "Оптимизация покрытия, настройка безопасности и подключение всех устройств.", 1500, "за услугу", 1),
        ("photo", "photo-video", "Предметная фотосъёмка для каталога", "Съёмка товаров на нейтральном фоне с ретушью и цветокоррекцией.", 6500, "за услугу", 1),
        ("photo", "photo-video", "Монтаж видеоролика для презентации", "Склейка, титры, цветокоррекция и сведение звука.", 4000, "за услугу", 1),
        ("cleaner", "deep-cleaning", "Генеральная уборка квартиры", "Комплексная уборка комнат, кухни и санузла с инвентарём и средствами.", 5200, "за услугу", 1),
        ("cleaner", "home", "Поддерживающая уборка и мытьё окон", "Регулярная уборка квартиры, глажка и уход за поверхностями.", 2800, "за услугу", 1),
        ("delivery", "delivery", "Квартирный переезд по городу", "Подача фургона, упаковка, погрузка и аккуратная доставка мебели.", 7500, "в день", 1),
        ("delivery", "delivery", "Курьерская доставка крупной техники", "Бережная перевозка бытовой техники и электроники до двери.", 2400, "за услугу", 1),
        ("designer", "business", "Оформление коммерческой презентации", "Дизайн презентации компании или учебного проекта до 15 слайдов.", 5500, "за услугу", 1),
        ("master", "other", "Сезонная подготовка дачного участка", "Временно скрытая сезонная услуга для проверки фильтра активности.", 9000, "в день", 0),
    ]
    service_ids = {}
    for key, slug, title, desc, price, unit, active in services_data:
        service_ids[title] = ensure_service(db, ids[key], categories[slug], title, desc, price, unit, active)

    t_wardrobe = ensure_task(
        db, ids["customer"], categories["furniture-assembly"],
        "Нужно собрать шкаф и установить полки",
        "Требуется собрать двухстворчатый шкаф из готового комплекта, проверить геометрию и повесить две настенные полки.",
        "Москва", 3500, 6000, status="in_progress", deadline="2027-01-15",
    )
    t_landing = ensure_task(
        db, ids["customer"], categories["web-design"],
        "Нужен дизайн небольшого сайта",
        "Ищу специалиста для дизайна одностраничного сайта небольшой компании. Нужны адаптивные макеты и аккуратная типографика.",
        "Москва", 10000, 18000, status="completed", deadline="2026-12-28",
    )
    t_wifi = ensure_task(
        db, ids["dmitry"], categories["pc-networks"],
        "Настроить домашний Wi-Fi и роутер",
        "В трёхкомнатной квартире пропадает сигнал в дальней комнате. Нужно настроить роутер и проверить скорость подключения.",
        "Ижевск", 1200, 2500, status="open", deadline="2027-01-20",
    )
    t_pc_clean = ensure_task(
        db, ids["dmitry"], categories["pc-networks"],
        "Услуга: Диагностика и чистка ПК или ноутбука",
        "Прямой заказ услуги диагностики и чистки системного блока от пыли с заменой термопасты.",
        "Ижевск", 2200, 2200, status="in_progress", deadline="2027-01-12",
        source_service_id=service_ids["Диагностика и чистка ПК или ноутбука"],
    )
    t_ege = ensure_task(
        db, ids["customer"], categories["exam-prep"],
        "Репетитор по профильной математике на 4 занятия",
        "Нужно разобрать сложные задачи по параметрам и стереометрии, составить план повторения.",
        "Москва", 6000, 8000, status="completed", deadline="2026-12-25",
    )
    t_cleaning = ensure_task(
        db, ids["elena"], categories["deep-cleaning"],
        "Генеральная уборка двухкомнатной квартиры",
        "Требуется полная уборка квартиры 54 кв. м после сдачи в аренду: кухня, ванная, окна и шкафы.",
        "Казань", 4500, 6500, status="completed", deadline="2026-12-24",
    )
    t_photo = ensure_task(
        db, ids["elena"], categories["photo-video"],
        "Предметная съёмка коллекции керамики",
        "Нужно отснять 25 изделий ручной работы для интернет-магазина на светлом фоне с обработкой.",
        "Казань", 5000, 8000, status="open", deadline="2027-01-25",
    )
    t_move = ensure_task(
        db, ids["sergey"], categories["delivery"],
        "Перевезти диван и коробки в соседний район",
        "Нужен вместительный фургон и помощь с погрузкой с 4 этажа на грузовом лифте.",
        "Санкт-Петербург", 4000, 6500, status="open", deadline="2027-01-18",
    )
    t_audit_ui = ensure_task(
        db, ids["sergey"], categories["design-dev"],
        "Сделать презентацию для инвесторов",
        "Нужно оформить 12 слайдов с графиками и единой визуальной сеткой по готовому тексту.",
        "Санкт-Петербург", 4500, 7000, status="open", deadline="2027-01-28",
    )
    t_no_props_1 = ensure_task(
        db, ids["dmitry"], categories["business"],
        "Проверить договор оказания услуг",
        "Нужна консультация юриста по типовому договору подряда для небольшого ИП и список правок.",
        "Ижевск", 2500, 4000, status="open", deadline="2027-01-30",
    )
    t_cancelled_1 = ensure_task(
        db, ids["elena"], categories["beauty"],
        "Персональная программа тренировок дома",
        "Отменено заказчиком: перенесено на следующий месяц.",
        "Казань", 3000, 5000, status="cancelled",
    )
    t_cancelled_2 = ensure_task(
        db, ids["sergey"], categories["remont"],
        "Покраска стен на балконе",
        "Заказчик решил выполнить покраску самостоятельно, заказ отменён по соглашению сторон.",
        "Санкт-Петербург", 5000, 7500, status="cancelled",
    )

    p_wardrobe_acc = ensure_proposal(db, t_wardrobe, ids["master"], "Готов собрать шкаф, проверить геометрию и надёжно закрепить полки. Инструмент принесу с собой.", 5200, 2, status="accepted")
    ensure_proposal(db, t_wardrobe, ids["delivery"], "Могу помочь со сборкой шкафа и выносом упаковки, если потребуется.", 5800, 2, status="rejected")
    p_landing_acc = ensure_proposal(db, t_landing, ids["designer"], "Подготовлю адаптивную концепцию, главную страницу и набор основных компонентов с исходниками.", 14500, 5, status="accepted")
    p_pc_acc = ensure_proposal(db, t_pc_clean, ids["pc"], "Прямой заказ услуги из каталога: полная диагностика, чистка и замена термопасты.", 2200, 1, status="accepted")
    p_ege_acc = ensure_proposal(db, t_ege, ids["tutor"], "Проведу 4 интенсивных занятия по параметрам и стереометрии с домашними заданиями и проверкой.", 7200, 7, status="accepted")
    p_cleaning_acc = ensure_proposal(db, t_cleaning, ids["cleaner"], "Привезу профессиональные средства и технику, выполню генеральную уборку за один день.", 5500, 1, status="accepted")
    p_cancelled_acc = ensure_proposal(db, t_cancelled_2, ids["master"], "Подготовлю стены, загрунтую и выполню покраску в два слоя.", 6200, 2, status="accepted")
    ensure_proposal(db, t_wifi, ids["pc"], "Проверю уровень сигнала по комнатам, настрою каналы Wi-Fi и стабильную работу всех устройств.", 1700, 1, status="pending")
    ensure_proposal(db, t_photo, ids["photo"], "Отсниму все 25 позиций на белом и текстурном фоне, отдам готовые кадры через 3 дня.", 6500, 3, status="pending")
    ensure_proposal(db, t_photo, ids["designer"], "Могу дополнительно подготовить баннеры для маркетплейсов после съёмки.", 7800, 4, status="withdrawn")
    ensure_proposal(db, t_move, ids["delivery"], "Подам чистый фургон с ремнями крепления, бережно перевезём мебель за 3 часа.", 5200, 1, status="pending")

    o_wardrobe = ensure_order(db, t_wardrobe, p_wardrobe_acc, ids["customer"], ids["master"], 5200, status="active", completed=False)
    o_pc = ensure_order(db, t_pc_clean, p_pc_acc, ids["dmitry"], ids["pc"], 2200, status="completion_requested", completed=False)
    o_landing = ensure_order(db, t_landing, p_landing_acc, ids["customer"], ids["designer"], 14500, status="completed", completed=True)
    o_ege = ensure_order(db, t_ege, p_ege_acc, ids["customer"], ids["tutor"], 7200, status="completed", completed=True)
    o_cleaning = ensure_order(db, t_cleaning, p_cleaning_acc, ids["elena"], ids["cleaner"], 5500, status="completed", completed=True)
    o_cancelled = ensure_order(db, t_cancelled_2, p_cancelled_acc, ids["sergey"], ids["master"], 6200, status="cancelled", completed=False)

    for oid, sender, body in [
        (o_wardrobe, ids["customer"], "Здравствуйте! Подскажите, пожалуйста, когда сможете приступить к сборке?"),
        (o_wardrobe, ids["master"], "Добрый день! Могу приехать в субботу в 10:00. Перед выездом уточню крепёж для полок."),
        (o_wardrobe, ids["customer"], "Отлично, суббота в 10:00 полностью подходит."),
        (o_pc, ids["dmitry"], "Компьютер шумит под нагрузкой, хотелось бы почистить и поменять термопасту."),
        (o_pc, ids["pc"], "Почистил систему охлаждения, заменил термопасту и прогнал стресс-тест. Температуры снизились на 18 градусов."),
        (o_pc, ids["pc"], "Отправил заказ на подтверждение — проверьте работу ПК и закройте заказ, когда будет удобно."),
        (o_landing, ids["customer"], "Спасибо, макеты получены. Особенно понравилась адаптивная версия для телефона."),
        (o_landing, ids["designer"], "Рада, что результат подошёл! Ссылку на исходники в Figma и экспорт прикрепила."),
        (o_ege, ids["customer"], "Ольга, спасибо за понятное объяснение задач с параметрами!"),
        (o_ege, ids["tutor"], "Пожалуйста! Конспект и подборку тренировочных вариантов отправила, успехов на экзамене."),
        (o_cleaning, ids["elena"], "Квартира сияет, огромное спасибо за аккуратную работу!"),
        (o_cleaning, ids["cleaner"], "Была рада помочь. Обращайтесь снова, если понадобится поддерживающая уборка."),
        (o_cancelled, ids["sergey"], "Извините, планы поменялись — решили пока отложить ремонт балкона."),
        (o_cancelled, ids["master"], "Ничего страшного, отменяем заказ. Если вернётесь к задаче позже — пишите."),
    ]:
        ensure_message(db, oid, sender, body)

    for oid, reviewer, reviewee, rating, comment in [
        (o_landing, ids["customer"], ids["designer"], 5, "Всё выполнено в срок, коммуникация понятная, макеты аккуратные."),
        (o_landing, ids["designer"], ids["customer"], 5, "Заказчик быстро давал обратную связь и чётко формулировал задачи."),
        (o_ege, ids["customer"], ids["tutor"], 5, "Отличный преподаватель: за 4 занятия закрыли все пробелы по параметрам."),
        (o_ege, ids["tutor"], ids["customer"], 5, "Внимательный и пунктуальный заказчик, комфортно заниматься."),
        (o_cleaning, ids["elena"], ids["cleaner"], 5, "Идеальная чистота на кухне и в ванной, приехала точно ко времени."),
        (o_cleaning, ids["cleaner"], ids["elena"], 4, "Хороший заказчик, всё прошло спокойно и по договорённости."),
    ]:
        ensure_review(db, oid, reviewer, reviewee, rating, comment)

    for uid, sp_id in [
        (ids["customer"], ids["master"]), (ids["customer"], ids["designer"]), (ids["customer"], ids["tutor"]),
        (ids["dmitry"], ids["pc"]), (ids["dmitry"], ids["designer"]),
        (ids["elena"], ids["cleaner"]), (ids["elena"], ids["photo"]), (ids["sergey"], ids["delivery"]),
    ]:
        ensure_favorite(db, uid, sp_id)

    for uid, title, body, url, is_read in [
        (ids["master"], "Назначен заказ", "Заказ №1 по сборке шкафа и установке полок передан вам в работу.", f"/orders/{o_wardrobe}", 0),
        (ids["dmitry"], "Исполнитель завершил работу", "Алексей Орлов просит подтвердить выполнение заказа по чистке ПК.", f"/orders/{o_pc}", 0),
        (ids["dmitry"], "Новый отклик на задание", "На задание «Настроить домашний Wi-Fi и роутер» поступил отклик.", f"/tasks/{t_wifi}", 0),
        (ids["elena"], "Новый отклик на задание", "Ксения Лебедева откликнулась на задание по предметной съёмке.", f"/tasks/{t_photo}", 0),
        (ids["sergey"], "Новый отклик на задание", "Павел Фёдоров предложил помощь с перевозкой дивана.", f"/tasks/{t_move}", 0),
        (ids["customer"], "Заказ завершён", "Заказ по дизайну сайта успешно завершён.", f"/orders/{o_landing}", 1),
        (ids["designer"], "Новый отзыв", "Анна Смирнова оставила вам оценку 5★.", f"/orders/{o_landing}", 1),
        (ids["tutor"], "Новый отзыв", "По заказу на подготовку к ЕГЭ добавлен положительный отзыв.", f"/orders/{o_ege}", 0),
    ]:
        ensure_notification(db, uid, title, body, url, is_read)

    ensure_report(db, ids["customer"], ids["master"], t_wardrobe, "Демонстрационное обращение: уточнение графика приезда мастера по активному заказу.", status="new", admin_comment="")
    ensure_report(db, ids["elena"], ids["photo"], t_photo, "Проверка сроков сдачи фотографий по заявленному предложению.", status="reviewing", admin_comment="Запрошены уточнения у обеих сторон.")
    ensure_report(db, ids["sergey"], None, t_cancelled_2, "Вопрос по корректному закрытию отменённого задания в архиве.", status="resolved", admin_comment="Статус задания и заказа синхронизирован.")
    ensure_report(db, ids["dmitry"], ids["pc"], None, "Ошибочно отправленное обращение, претензий к специалисту нет.", status="rejected", admin_comment="Закрыто по просьбе автора.")

    admin_id = ids["admin"]
    ensure_admin_action(db, admin_id, "init_database", "database", 0, "Проверена структура БД Access (13 таблиц, 25 FK, 20 запросов)")
    ensure_admin_action(db, admin_id, "create_category", "category", categories["furniture-assembly"], "Добавлена подкатегория «Сборка мебели»")
    ensure_admin_action(db, admin_id, "verify_specialist", "user", ids["designer"], "Подтверждён профиль специалиста Мария Волкова")
    ensure_admin_action(db, admin_id, "update_report", "report", 3, "resolved: Статус задания и заказа синхронизирован")
    ensure_admin_action(db, admin_id, "toggle_service", "service", service_ids["Сезонная подготовка дачного участка"], "Сезонная услуга переведена в скрытые")

    db.commit()
    print("Полные демонстрационные данные для всех 13 таблиц готовы.")
    print("Заказчик:      customer@example.local")
    print("Специалист:    master@example.local")
    print("Специалист:    designer@example.local")
    print("Администратор: admin@example.local")
    print("Пароль новых аккаунтов:", password)


if __name__ == "__main__":
    password = sys.argv[1] if len(sys.argv) > 1 else "DemoPass123!"
    if len(password) < 12:
        raise SystemExit("Пароль должен содержать не менее 12 символов.")
    with create_app().app_context():
        seed_demo(password)
