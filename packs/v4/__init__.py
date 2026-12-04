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
JS = ['packs/v4/tools.js']


def account_preferences(user):
    """Storage identity must survive renaming and cannot be supplied by prefs imports."""
    return {**client_values(user), '_account_id': user.id if user else None}


GLOBALS = {'pref_client': account_preferences}
