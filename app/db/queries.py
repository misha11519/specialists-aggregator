from pathlib import Path


LEGACY_QUERY_NAMES = (
    "q01_active_service_catalog",
    "q02_specialist_rating",
    "q03_open_tasks",
    "q04_task_proposal_comparison",
    "q05_order_details",
    "q06_category_demand",
    "q07_specialist_workload",
    "q08_specialist_revenue",
    "q09_review_summary",
    "q10_unread_notifications",
    "q11_new_reports",
    "q12_customers_activity",
    "q13_tasks_without_proposals",
    "q14_order_message_statistics",
    "q15_top_specialists",
    "q16_service_price_by_category",
    "q17_order_status_summary",
    "q18_favorite_specialists",
    "q19_admin_action_journal",
    "q20_task_conversion",
    "01 Каталог активных услуг",
    "02 Рейтинг специалистов",
    "03 Открытые задания",
    "04 Сравнение откликов по заданиям",
    "05 Подробности заказов",
    "06 Спрос по категориям",
    "07 Загрузка специалистов",
    "08 Доход специалистов",
    "09 Сводка отзывов",
    "10 Непрочитанные уведомления",
    "11 Активные жалобы на модерации",
    "12 Активность заказчиков",
    "13 Задания без откликов",
    "14 Статистика переписки по заказам",
    "15 Топ-10 специалистов",
    "16 Цены услуг по категориям",
    "17 Сводка заказов по статусам",
    "18 Популярные специалисты в избранном",
    "19 Журнал действий администратора",
    "20 Конверсия заданий по категориям",
)

# Все запросы написаны на чистом Access/ACE/ODBC SQL:
# - без смешивания INNER JOIN и LEFT JOIN в одном FROM;
# - без VBA-функций, недоступных через драйвер ODBC;
# - без округления потенциальных Null-значений в SQL;
# - имена запросов соответствуют правилам Access (без точек, восклицательных знаков и скобок).
QUERIES = {
    "Каталог активных услуг": (
        "SELECT s.id, s.title, s.description, s.price_from, s.price_unit, "
        "u.id AS specialist_id, u.full_name AS specialist_name, u.city, c.name AS category_name "
        "FROM (services AS s INNER JOIN users AS u ON s.specialist_id = u.id) "
        "INNER JOIN categories AS c ON s.category_id = c.id "
        "WHERE s.is_active = 1 AND u.is_active = 1 AND c.is_active = 1 "
        "ORDER BY s.created_at DESC"
    ),
    "Рейтинг специалистов": (
        "SELECT u.id AS specialist_id, u.full_name, u.city, sp.headline, "
        "Count(r.id) AS review_count, Avg(r.rating) AS average_rating "
        "FROM (specialist_profiles AS sp LEFT JOIN users AS u ON sp.user_id = u.id) "
        "LEFT JOIN reviews AS r ON sp.user_id = r.reviewee_id "
        "WHERE u.is_active = 1 "
        "GROUP BY u.id, u.full_name, u.city, sp.headline "
        "ORDER BY Avg(r.rating) DESC, Count(r.id) DESC"
    ),
    "Открытые задания": (
        "SELECT t.id, t.title, t.city, t.budget_min, t.budget_max, t.deadline, t.created_at, "
        "u.full_name AS customer_name, c.name AS category_name "
        "FROM (tasks AS t INNER JOIN users AS u ON t.customer_id = u.id) "
        "INNER JOIN categories AS c ON t.category_id = c.id "
        "WHERE t.status = 'open' AND u.is_active = 1 "
        "ORDER BY t.created_at DESC"
    ),
    "Сравнение откликов по заданиям": (
        "SELECT t.id AS task_id, t.title AS task_title, p.id AS proposal_id, "
        "u.full_name AS specialist_name, p.price, p.estimated_days, "
        "p.status AS proposal_status, p.created_at AS proposal_date "
        "FROM (tasks AS t INNER JOIN proposals AS p ON t.id = p.task_id) "
        "INNER JOIN users AS u ON p.specialist_id = u.id "
        "ORDER BY t.id, p.price"
    ),
    "Подробности заказов": (
        "SELECT o.id AS order_id, o.status AS order_status, o.agreed_price, "
        "o.started_at, o.completed_at, t.title AS task_title, "
        "cu.full_name AS customer_name, sp.full_name AS specialist_name, p.estimated_days "
        "FROM (((orders AS o INNER JOIN tasks AS t ON o.task_id = t.id) "
        "INNER JOIN users AS cu ON o.customer_id = cu.id) "
        "INNER JOIN users AS sp ON o.specialist_id = sp.id) "
        "INNER JOIN proposals AS p ON o.proposal_id = p.id "
        "ORDER BY o.started_at DESC"
    ),
    "Спрос по категориям": (
        "SELECT c.id AS category_id, c.name AS category_name, Count(t.id) AS task_count "
        "FROM categories AS c LEFT JOIN tasks AS t ON c.id = t.category_id "
        "GROUP BY c.id, c.name "
        "ORDER BY Count(t.id) DESC"
    ),
    "Загрузка специалистов": (
        "SELECT u.id AS specialist_id, u.full_name, Count(o.id) AS total_orders, "
        "Sum(IIf(o.status='completed',1,0)) AS completed_orders, "
        "Sum(IIf(o.status='active' Or o.status='completion_requested',1,0)) AS active_orders "
        "FROM (specialist_profiles AS sp LEFT JOIN users AS u ON sp.user_id = u.id) "
        "LEFT JOIN orders AS o ON sp.user_id = o.specialist_id "
        "GROUP BY u.id, u.full_name "
        "ORDER BY Count(o.id) DESC"
    ),
    "Доход специалистов": (
        "SELECT u.id AS specialist_id, u.full_name, "
        "Sum(IIf(o.status='completed',o.agreed_price,0)) AS completed_amount "
        "FROM (specialist_profiles AS sp LEFT JOIN users AS u ON sp.user_id = u.id) "
        "LEFT JOIN orders AS o ON sp.user_id = o.specialist_id "
        "GROUP BY u.id, u.full_name "
        "ORDER BY Sum(IIf(o.status='completed',o.agreed_price,0)) DESC"
    ),
    "Сводка отзывов": (
        "SELECT u.id AS user_id, u.full_name, Count(r.id) AS review_count, "
        "Avg(r.rating) AS average_rating, Min(r.rating) AS minimum_rating, Max(r.rating) AS maximum_rating "
        "FROM users AS u LEFT JOIN reviews AS r ON u.id = r.reviewee_id "
        "GROUP BY u.id, u.full_name "
        "ORDER BY Avg(r.rating) DESC"
    ),
    "Непрочитанные уведомления": (
        "SELECT n.id, n.user_id, u.full_name, n.title, n.body, n.created_at "
        "FROM notifications AS n INNER JOIN users AS u ON n.user_id = u.id "
        "WHERE n.is_read = 0 "
        "ORDER BY n.created_at DESC"
    ),
    "Активные жалобы на модерации": (
        "SELECT r.id, r.status, r.reason, r.admin_comment, r.created_at, "
        "reporter.full_name AS reporter_name, target.full_name AS target_name, t.title AS task_title "
        "FROM ((reports AS r LEFT JOIN users AS reporter ON r.reporter_id = reporter.id) "
        "LEFT JOIN users AS target ON r.target_user_id = target.id) "
        "LEFT JOIN tasks AS t ON r.task_id = t.id "
        "WHERE r.status IN ('new','reviewing') "
        "ORDER BY r.created_at DESC"
    ),
    "Активность заказчиков": (
        "SELECT u.id AS customer_id, u.full_name, u.city, "
        "(SELECT Count(*) FROM tasks AS t WHERE t.customer_id = u.id) AS published_tasks, "
        "(SELECT Count(*) FROM orders AS o WHERE o.customer_id = u.id) AS orders_count "
        "FROM users AS u "
        "WHERE u.role = 'customer' "
        "ORDER BY u.full_name"
    ),
    "Задания без откликов": (
        "SELECT t.id, t.title, t.city, t.budget_min, t.budget_max, t.created_at, "
        "u.full_name AS customer_name "
        "FROM (tasks AS t LEFT JOIN users AS u ON t.customer_id = u.id) "
        "LEFT JOIN proposals AS p ON t.id = p.task_id "
        "WHERE t.status = 'open' AND p.id IS NULL "
        "ORDER BY t.created_at DESC"
    ),
    "Статистика переписки по заказам": (
        "SELECT o.id AS order_id, t.title, Count(m.id) AS messages_count, "
        "Max(m.created_at) AS last_message_at "
        "FROM (orders AS o LEFT JOIN tasks AS t ON o.task_id = t.id) "
        "LEFT JOIN messages AS m ON o.id = m.order_id "
        "GROUP BY o.id, t.title "
        "ORDER BY Max(m.created_at) DESC"
    ),
    "Топ-10 специалистов": (
        "SELECT TOP 10 u.id AS specialist_id, u.full_name, u.city, sp.headline, "
        "Avg(r.rating) AS average_rating, Count(r.id) AS reviews_count "
        "FROM (users AS u INNER JOIN specialist_profiles AS sp ON u.id = sp.user_id) "
        "INNER JOIN reviews AS r ON u.id = r.reviewee_id "
        "GROUP BY u.id, u.full_name, u.city, sp.headline "
        "HAVING Count(r.id) >= 1 "
        "ORDER BY Avg(r.rating) DESC, Count(r.id) DESC"
    ),
    "Цены услуг по категориям": (
        "SELECT c.name AS category_name, "
        "Count(IIf(s.is_active=1,s.id,Null)) AS services_count, "
        "Avg(IIf(s.is_active=1,s.price_from,Null)) AS average_price, "
        "Min(IIf(s.is_active=1,s.price_from,Null)) AS minimum_price, "
        "Max(IIf(s.is_active=1,s.price_from,Null)) AS maximum_price "
        "FROM categories AS c LEFT JOIN services AS s ON c.id = s.category_id "
        "GROUP BY c.name "
        "ORDER BY Count(IIf(s.is_active=1,s.id,Null)) DESC"
    ),
    "Сводка заказов по статусам": (
        "SELECT status, Count(id) AS orders_count, Sum(agreed_price) AS total_amount, "
        "Avg(agreed_price) AS average_amount "
        "FROM orders "
        "GROUP BY status "
        "ORDER BY Count(id) DESC"
    ),
    "Популярные специалисты в избранном": (
        "SELECT u.id AS specialist_id, u.full_name, u.city, Count(f.user_id) AS favorites_count "
        "FROM (specialist_profiles AS sp LEFT JOIN users AS u ON sp.user_id = u.id) "
        "LEFT JOIN favorites AS f ON sp.user_id = f.specialist_id "
        "GROUP BY u.id, u.full_name, u.city "
        "ORDER BY Count(f.user_id) DESC"
    ),
    "Журнал действий администратора": (
        "SELECT a.id, a.[action] AS action_name, a.target_type, a.target_id, "
        "a.details, a.created_at, u.full_name AS admin_name "
        "FROM admin_actions AS a INNER JOIN users AS u ON a.admin_id = u.id "
        "ORDER BY a.created_at DESC"
    ),
    "Конверсия заданий по категориям": (
        "SELECT c.name AS category_name, Count(t.id) AS published_tasks, "
        "Sum(IIf(t.status='completed',1,0)) AS completed_tasks, "
        "Sum(IIf(t.status='cancelled',1,0)) AS cancelled_tasks "
        "FROM categories AS c LEFT JOIN tasks AS t ON c.id = t.category_id "
        "GROUP BY c.name "
        "ORDER BY Count(t.id) DESC"
    ),
}

DEFAULT_QUERY_NAME = "Каталог активных услуг"
REPORTS_QUERY_NAME = "Активные жалобы на модерации"


def install_access_queries(database_path: Path) -> int:
    import win32com.client

    errors = []
    engine = None
    for progid in ("DAO.DBEngine.120", "DAO.DBEngine.160"):
        try:
            engine = win32com.client.Dispatch(progid)
            break
        except Exception as exc:
            errors.append(str(exc))
    if engine is None:
        raise RuntimeError(
            "Не удалось подключить DAO для создания сохранённых запросов Access: " + "; ".join(errors)
        )

    database = engine.OpenDatabase(str(database_path.resolve()))
    try:
        existing = {str(item.Name).lower(): str(item.Name) for item in database.QueryDefs}
        for legacy_name in LEGACY_QUERY_NAMES:
            actual = existing.pop(legacy_name.lower(), None)
            if actual:
                database.QueryDefs.Delete(actual)

        for name, sql in QUERIES.items():
            actual = existing.pop(name.lower(), None)
            if actual:
                database.QueryDefs.Delete(actual)
            try:
                query_def = database.CreateQueryDef(name, sql)
                recordset = query_def.OpenRecordset()
                recordset.Close()
            except Exception as exc:
                compact_sql = " ".join(sql.split())
                raise RuntimeError(
                    f"Не удалось создать или проверить запрос Access '{name}'. "
                    f"Ошибка DAO: {exc}. SQL: {compact_sql}"
                ) from exc
        database.QueryDefs.Refresh()
        installed = {str(item.Name).lower() for item in database.QueryDefs}
        missing = {name.lower() for name in QUERIES} - installed
        if missing:
            raise RuntimeError("Не созданы запросы Access: " + ", ".join(sorted(missing)))
    finally:
        database.Close()
    return len(QUERIES)


def export_query_catalog(path: Path) -> None:
    lines = [
        "# Каталог запросов базы данных Microsoft Access",
        "",
        "Все 20 запросов создаются в Microsoft Access как сохранённые объекты QueryDef с понятными русскими названиями. "
        "Администратор может запускать их из веб-панели управления и выгружать результаты в CSV.",
        "",
    ]
    for name, sql in QUERIES.items():
        meta = QUERY_INFO.get(name, {})
        description = meta.get("description", "")
        group = meta.get("group", "")
        lines.extend([f"## {name}", "", f"**Группа:** {group}", "", description, "", "```sql", sql, "```", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


QUERY_INFO = {
    "Каталог активных услуг": {
        "order": 1,
        "title": "Каталог активных услуг",
        "description": "Показывает опубликованные услуги, специалиста, город и категорию.",
        "group": "Каталог",
    },
    "Рейтинг специалистов": {
        "order": 2,
        "title": "Рейтинг специалистов",
        "description": "Считает количество отзывов и среднюю оценку каждого активного специалиста.",
        "group": "Каталог",
    },
    "Открытые задания": {
        "order": 3,
        "title": "Открытые задания",
        "description": "Список заданий, для которых заказчики ещё ищут исполнителя.",
        "group": "Каталог",
    },
    "Сравнение откликов по заданиям": {
        "order": 4,
        "title": "Сравнение откликов по заданиям",
        "description": "Сопоставляет цену, срок и статус отклика по каждому заданию.",
        "group": "Заказы",
    },
    "Подробности заказов": {
        "order": 5,
        "title": "Подробности заказов",
        "description": "Показывает заказчика, специалиста, задание, согласованную цену и статус заказа.",
        "group": "Заказы",
    },
    "Спрос по категориям": {
        "order": 6,
        "title": "Спрос по категориям",
        "description": "Подсчитывает, сколько заданий приходится на каждую категорию.",
        "group": "Аналитика",
    },
    "Загрузка специалистов": {
        "order": 7,
        "title": "Загрузка специалистов",
        "description": "Считает общее количество, активные и завершённые заказы исполнителей.",
        "group": "Аналитика",
    },
    "Доход специалистов": {
        "order": 8,
        "title": "Доход специалистов",
        "description": "Суммирует стоимость завершённых заказов каждого специалиста.",
        "group": "Аналитика",
    },
    "Сводка отзывов": {
        "order": 9,
        "title": "Сводка отзывов",
        "description": "Показывает число отзывов, среднюю, минимальную и максимальную оценку пользователей.",
        "group": "Аналитика",
    },
    "Непрочитанные уведомления": {
        "order": 10,
        "title": "Непрочитанные уведомления",
        "description": "Выводит уведомления, которые пользователи ещё не отметили прочитанными.",
        "group": "Служебные данные",
    },
    "Активные жалобы на модерации": {
        "order": 11,
        "title": "Активные жалобы на модерации",
        "description": "Показывает новые обращения и жалобы, которые находятся на рассмотрении.",
        "group": "Модерация",
    },
    "Активность заказчиков": {
        "order": 12,
        "title": "Активность заказчиков",
        "description": "Считает опубликованные задания и заказы по каждому заказчику без задвоения строк.",
        "group": "Аналитика",
    },
    "Задания без откликов": {
        "order": 13,
        "title": "Задания без откликов",
        "description": "Находит открытые задания, на которые пока не поступило ни одного предложения.",
        "group": "Заказы",
    },
    "Статистика переписки по заказам": {
        "order": 14,
        "title": "Статистика переписки по заказам",
        "description": "Считает количество сообщений в каждом заказе и дату последнего сообщения.",
        "group": "Заказы",
    },
    "Топ-10 специалистов": {
        "order": 15,
        "title": "Топ-10 специалистов",
        "description": "Выбирает лучших специалистов с отзывами и сортирует их по средней оценке.",
        "group": "Аналитика",
    },
    "Цены услуг по категориям": {
        "order": 16,
        "title": "Цены услуг по категориям",
        "description": "Считает количество, среднюю, минимальную и максимальную цену активных услуг.",
        "group": "Аналитика",
    },
    "Сводка заказов по статусам": {
        "order": 17,
        "title": "Сводка заказов по статусам",
        "description": "Сводит количество, общую и среднюю сумму заказов отдельно по каждому статусу.",
        "group": "Аналитика",
    },
    "Популярные специалисты в избранном": {
        "order": 18,
        "title": "Популярные специалисты в избранном",
        "description": "Показывает, сколько раз каждого специалиста добавляли в избранное.",
        "group": "Аналитика",
    },
    "Журнал действий администратора": {
        "order": 19,
        "title": "Журнал действий администратора",
        "description": "История всех управленческих операций администраторов с указанием объекта.",
        "group": "Модерация",
    },
    "Конверсия заданий по категориям": {
        "order": 20,
        "title": "Конверсия заданий по категориям",
        "description": "Сравнивает общее число опубликованных, завершённых и отменённых заданий.",
        "group": "Аналитика",
    },
}
