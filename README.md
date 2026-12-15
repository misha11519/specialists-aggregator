# Дело рядом

Сайт для поиска специалистов, публикации заданий и ведения заказов.

## Запуск

Для Windows нужны Python 3.11+ и Microsoft Access или Access Runtime с драйвером ACE той же разрядности, что и Python.

Один раз установите зависимости из папки проекта.

```shell
python -m pip install -r requirements.txt
```

Запустите сайт и откройте [127.0.0.1:5000](http://127.0.0.1:5000).

```shell
python run.py
```

При первом запуске приложение создаст `instance/marketplace.accdb`, если файла ещё нет.

Для создания администратора выполните `python -m flask --app run create-admin`.
