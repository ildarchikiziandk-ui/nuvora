"""Nuvora 4 foundations: incremental improvements to the existing interface."""
from services.prefs import _p, client_values

PREFS = [
    _p('notification_manual_read', 'notifications', 'Не отмечать уведомления автоматически',
       'Вы сами отмечаете прочитанные уведомления. В режиме «Непрочитанные» автоматическая отметка всегда выключена.',
       False, where='server', group='Чтение'),
    _p('draft_history', 'appearance', 'История черновика на этом устройстве',
       'Последние 10 версий текста, отдельно для каждого аккаунта. Можно восстановить или удалить.',
       True, group='Редактор'),
]
from .perspectives import router

JS = ['packs/v4/tools.js', 'packs/v4/motion.js']
CSS = ['packs/v4/interface.css']
MENU = [('/perspectives', 'layers', 'Ракурсы', 'Разделы')]
SLOTS = {'home_top': 'v4/home_entry.html'}
WHATSNEW = [('Nuvora 4: Ракурсы', 'layers', [('layers', 'Сначала свой ответ, затем чужие взгляды: вопросы без рейтинга популярности'), ('sparkle', 'Бережные анимации: полное, лёгкое и отключённое движение')])]
PREFS.append(_p('motion_level', 'accessibility', 'Движение интерфейса', 'Авто учитывает устройство и экономию трафика. Системное уменьшение движения имеет приоритет.', 'auto', kind='select', options=[('auto', 'Автоматически'), ('full', 'Плавное'), ('light', 'Лёгкое'), ('off', 'Без анимаций')], where='client'))


def account_preferences(user):
    """Storage identity must survive renaming and cannot be supplied by prefs imports."""
    return {**client_values(user), '_account_id': user.id if user else None}


GLOBALS = {'pref_client': account_preferences}
