FARMILA TEST BOT

1. Распакуйте файлы в D:\bot-farmila\farmila-test (с заменой database.py и group_bot.py).
2. Папка data будет создана автоматически.
3. В терминале из папки farmila-test задайте токен только локально:
   $env:TEST_BOT_TOKEN="ВАШ_ТОКЕН"
   Не отправляйте токен в чат и не добавляйте его в GitHub.
4. Запуск:
   python -u group_bot.py

В группе выдайте боту права администратора:
- удаление сообщений;
- блокировка участников;
- ограничение участников;
- закрепление сообщений;
- управление приглашениями/участниками не требуется для базовых команд.

Команды:
 /help — справка
 /ban, /unban, /kick, /mute, /unmute
 /warn, /warnings, /clearwarns
 /purge, /pin
 /welcome, /goodbye
 /antilinks on|off, /antispam on|off
 /filteradd, /filterdel, /filters
 /stats, /top, /id, /dice, /coin, /choose

Модерационные команды нужно отправлять ответом на сообщение участника,
кроме /unban, где указывается Telegram ID.
Настройки, предупреждения и статистика хранятся в data/farmila.db.
