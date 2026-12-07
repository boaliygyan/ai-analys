
"""Локальный классификатор обращений в поддержку (без внешних API и ключей)."""

from __future__ import annotations

import re

ENGINE = "rule-based-v1"

CATEGORIES: dict[str, dict[str, int]] = {
    "Оплата и списания": {
        "оплат": 3, "списал": 4, "платеж": 3, "карт": 2, "счет": 2,
        "чек": 2, "двойн": 4, "банк": 2, "деньги": 2, "промокод": 1,
    },
    "Доставка и сроки": {
        "доставк": 3, "курьер": 3, "посылк": 2, "задерж": 3,
        "не приех": 3, "отслеж": 2, "пункт выдачи": 3, "срок": 1,
    },
    "Техническая проблема": {
        "ошибк": 3, "не работает": 4, "не открыв": 3, "падает": 3,
        "зависа": 3, "баг": 3, "не загруж": 3, "приложение": 1, "сайт": 1,
    },
    "Возврат и обмен": {
        "возврат": 3, "обмен": 3, "вернуть товар": 4,
        "не подош": 2, "гаранти": 2, "верните": 2,
    },
    "Аккаунт и доступ": {
        "войти": 3, "логин": 3, "пароль": 3, "аккаунт": 3,
        "регистрац": 3, "код подтверждения": 3, "взлом": 4, "смс": 2,
    },
    "Другое": {},
}

NEGATIVE = ("ужас", "отвратительн", "плохо", "недоволен", "разочаров",
            "обман", "хамств", "грубо", "жалоб", "суд", "безобраз",
            "не работает", "ошибк", "задерж", "списал", "верните")
POSITIVE = ("спасибо", "отлично", "супер", "доволен", "быстро",
            "понравил", "рекомендую", "класс", "хорош", "удобно")
URGENT = ("срочно", "немедленно", "второй день", "неделю", "суд",
          "роспотреб", "двойн", "взлом", "не могу войти")

SLA = {"высокий": 15, "средний": 60, "низкий": 240}

REPLIES = {
    "Оплата и списания": "Проверяем транзакцию, при двойном списании оформляем возврат в течение 3 рабочих дней.",
    "Доставка и сроки": "Уточняем статус отправления у службы доставки и сообщаем новую дату.",
    "Техническая проблема": "Передаём обращение в техническую поддержку, приложите скриншот ошибки.",
    "Возврат и обмен": "Оформляем заявку на возврат/обмен, отправим инструкцию и номер заявки.",
    "Аккаунт и доступ": "Поможем восстановить доступ: сброс пароля и проверка входа.",
    "Качество товара": "Оформляем претензию по качеству, предложим обмен или возврат средств.",
    "Другое": "Обращение принято, оператор уточнит детали в течение суток.",
}


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


def _hits(text: str, words) -> list[str]:
    return [w for w in words if w in text]


def analyze(text: str) -> dict:
    t = normalize(text)
    scores, matched = {}, {}
    for category, keywords in CATEGORIES.items():
        hits = _hits(t, keywords)
        scores[category] = sum(keywords[w] for w in hits)
        matched[category] = hits

    best = max(scores, key=scores.get)
    if scores[best] == 0:
        category, confidence, keywords = "Другое", 0.0, []
    else:
        category = best
        confidence = round(scores[best] / sum(scores.values()), 2)
        keywords = matched[best]

    neg, pos = _hits(t, NEGATIVE), _hits(t, POSITIVE)
    delta = len(pos) - len(neg)
    sentiment = "негативный" if delta < 0 else "позитивный" if delta > 0 else "нейтральный"
    urgent = _hits(t, URGENT)

    if sentiment == "негативный" and (urgent or len(neg) >= 2):
        priority = "высокий"
    elif sentiment == "негативный" or category == "Техническая проблема":
        priority = "средний"
    else:
        priority = "низкий"

    return {
        "category": category, "confidence": confidence, "sentiment": sentiment,
        "priority": priority, "sla_minutes": SLA[priority],
        "matched_keywords": keywords, "urgent_markers": urgent,
        "suggested_reply": REPLIES.get(category, REPLIES["Другое"]), "engine": ENGINE,
    }
