
import logging
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import (
    Request,
    HTTPCookieProcessor,
    build_opener,
)

BASE_URL = "https://starfurshetvtb.of.by"
PRODUCT_ID = "6d288985e8f7"

TEST_PHONE = "+375 (00) 000-00-00"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s: %(message)s",
)


class FormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.current_form = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "form":
            self.current_form = {
                "id": attrs.get("id", ""),
                "action": attrs.get("action", ""),
                "inputs": {},
            }
            self.forms.append(self.current_form)

        elif tag == "input" and self.current_form is not None:
            name = attrs.get("name")
            if name:
                self.current_form["inputs"][name] = attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.current_form = None


def get_page(opener):
    request = Request(
        BASE_URL + "/",
        headers={"User-Agent": "StarFurshet-Daily-Test/1.0"},
    )

    with opener.open(request, timeout=20) as response:
        return response.status, response.read().decode(
            "utf-8", errors="replace"
        )


def send_post(opener, path, data):
    request = Request(
        urljoin(BASE_URL, path),
        data=urlencode(data).encode("utf-8"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "StarFurshet-Daily-Test/1.0",
        },
        method="POST",
    )

    try:
        with opener.open(request, timeout=30) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, response.geturl(), body

    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        return error.code, error.geturl(), body


def main():
    opener = build_opener(HTTPCookieProcessor())

    logging.info("Начало ежедневной проверки сайта")

    # Получаем страницу, сессию и CSRF-токены обеих форм.
    try:
        status, html = get_page(opener)

        if status != 200:
            raise RuntimeError(f"Главная страница вернула HTTP {status}")

    except Exception:
        logging.exception("Не удалось открыть главную страницу")
        return 1

    parser = FormParser()
    parser.feed(html)

    order_form = next(
        (form for form in parser.forms if form["id"] == "order-form"),
        None,
    )

    catering_form = next(
        (
            form for form in parser.forms
            if urlsplit(form["action"]).path == "/catering-request"
        ),
        None,
    )

    if not order_form or not order_form["inputs"].get("csrf_token"):
        logging.error("Не найдена форма заказа или её CSRF-токен")
        return 1

    if not catering_form or not catering_form["inputs"].get("csrf_token"):
        logging.error("Не найдена форма мероприятия или её CSRF-токен")
        return 1

    if f"qty_{PRODUCT_ID}" not in order_form["inputs"]:
        logging.error("Тестовый товар отсутствует в каталоге")
        return 1

    order_ok = False
    catering_ok = False

    # Тест 1. Оформление заказа.
    logging.info("Начинаем тест оформления заказа")

    order_data = {
        "csrf_token": order_form["inputs"]["csrf_token"],
        "website": "",
        "customer_name": "SYSTEM TEST",
        "phone": TEST_PHONE,
        "address": "",
        "delivery_method": "pickup",
        "comment": "AUTOMATIC DAILY TEST - ORDER",
        f"qty_{PRODUCT_ID}": "1",
    }

    try:
        status, final_url, body = send_post(
            opener, "/order", order_data
        )

        order_ok = (
            status == 200
            and urlsplit(final_url).path.rstrip("/") == "/order"
        )

        if order_ok:
            logging.info("ТЕСТ ЗАКАЗА: УСПЕШНО")
        else:
            logging.error(
                "ТЕСТ ЗАКАЗА: ОШИБКА. HTTP %s, URL %s",
                status, final_url
            )

    except (URLError, TimeoutError, Exception):
        logging.exception("ТЕСТ ЗАКАЗА: ошибка отправки")

    # Тест 2. Заявка на мероприятие.
    logging.info("Начинаем тест заявки на мероприятие")

    catering_data = {
        "csrf_token": catering_form["inputs"]["csrf_token"],
        "website": "",
        "phone": TEST_PHONE,
    }

    try:
        status, final_url, body = send_post(
            opener, "/catering-request", catering_data
        )

        catering_ok = (
            status == 200
            and "Заявка отправлена." in body
        )

        if catering_ok:
            logging.info("ТЕСТ МЕРОПРИЯТИЯ: УСПЕШНО")
        else:
            logging.error(
                "ТЕСТ МЕРОПРИЯТИЯ: ОШИБКА. HTTP %s, URL %s",
                status, final_url
            )

    except (URLError, TimeoutError, Exception):
        logging.exception("ТЕСТ МЕРОПРИЯТИЯ: ошибка отправки")

    # Общий результат.
    if order_ok and catering_ok:
        logging.info("ЕЖЕДНЕВНАЯ ПРОВЕРКА: ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
        return 0

    logging.error("ЕЖЕДНЕВНАЯ ПРОВЕРКА: ЕСТЬ ОШИБКИ")
    return 1


if __name__ == "__main__":
    sys.exit(main())
