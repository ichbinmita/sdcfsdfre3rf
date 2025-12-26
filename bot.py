import random
import time
import asyncio
import logging
import sqlite3
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, CommandObject

BOT_TOKEN = "8524073894:AAEuYBUEPphqYmp-8RoCErFP3_jtDNM06jQ"
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Подключаемся к базе данных
conn = sqlite3.connect('bot_database.db', check_same_thread=False)
cursor = conn.cursor()

# Создаем таблицы
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    bot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE,
    username TEXT,
    balance INTEGER DEFAULT 10000,
    last_game INTEGER DEFAULT 0,
    status TEXT DEFAULT 'player',
    created_at INTEGER DEFAULT (strftime('%s', 'now'))
)
''')

cursor.execute('''
CREATE TABLE IF NOT EXISTS crypto_wallets (
    user_id INTEGER,
    btc_amount REAL DEFAULT 0,
    eth_amount REAL DEFAULT 0,
    doge_amount REAL DEFAULT 0,
    PRIMARY KEY (user_id)
)
''')

cursor.execute('''
CREATE TABLE IF NOT EXISTS crypto_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    btc_price REAL,
    eth_price REAL,
    doge_price REAL,
    updated_at INTEGER DEFAULT (strftime('%s', 'now'))
)
''')

cursor.execute('''
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_user_id INTEGER,
    to_user_id INTEGER,
    amount INTEGER,
    timestamp INTEGER DEFAULT (strftime('%s', 'now')),
    FOREIGN KEY (from_user_id) REFERENCES users (user_id),
    FOREIGN KEY (to_user_id) REFERENCES users (user_id)
)
''')

cursor.execute('''
CREATE TABLE IF NOT EXISTS chat_members (
    chat_id INTEGER,
    user_id INTEGER,
    username TEXT,
    joined_at INTEGER DEFAULT (strftime('%s', 'now')),
    PRIMARY KEY (chat_id, user_id)
)
''')

conn.commit()

# Константы
START_BALANCE = 10000
INITIAL_PRICES = {'BTC': 170000.0, 'ETH': 6700.0, 'DOGE': 1.0}
CRYPTO_LIMITS = {'BTC': 1000.0, 'ETH': 100000.0, 'DOGE': None}
CREATOR_USERNAME = "@cxpyuser"
CREATOR_TELEGRAM_ID = 8258660794

# Функции БД
def get_user_by_telegram_id(user_id):
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    return cursor.fetchone()

def get_user_by_bot_id(bot_id):
    cursor.execute('SELECT * FROM users WHERE bot_id = ?', (bot_id,))
    return cursor.fetchone()

def create_user(user_id, username=None):
    status = 'player'
    if user_id == CREATOR_TELEGRAM_ID:
        status = 'creator'
        cursor.execute('INSERT OR REPLACE INTO users (bot_id, user_id, username, balance, status) VALUES (0, ?, ?, ?, ?)', 
                      (user_id, username, START_BALANCE, status))
    else:
        cursor.execute('INSERT INTO users (user_id, username, balance, status) VALUES (?, ?, ?, ?)', 
                      (user_id, username, START_BALANCE, status))
    
    cursor.execute('INSERT OR IGNORE INTO crypto_wallets (user_id) VALUES (?)', (user_id,))
    conn.commit()
    return get_user_by_telegram_id(user_id)

def update_balance(user_id, new_balance):
    cursor.execute('UPDATE users SET balance = ? WHERE user_id = ?', (new_balance, user_id))
    conn.commit()

def update_last_game(user_id, timestamp):
    cursor.execute('UPDATE users SET last_game = ? WHERE user_id = ?', (timestamp, user_id))
    conn.commit()

def get_crypto_wallet(user_id):
    cursor.execute('SELECT * FROM crypto_wallets WHERE user_id = ?', (user_id,))
    wallet = cursor.fetchone()
    if not wallet:
        cursor.execute('INSERT INTO crypto_wallets (user_id) VALUES (?)', (user_id,))
        conn.commit()
        cursor.execute('SELECT * FROM crypto_wallets WHERE user_id = ?', (user_id,))
        wallet = cursor.fetchone()
    return {'btc': wallet[1] or 0.0, 'eth': wallet[2] or 0.0, 'doge': wallet[3] or 0.0}

def update_crypto_wallet(user_id, crypto_type, amount):
    if crypto_type == 'BTC':
        cursor.execute('UPDATE crypto_wallets SET btc_amount = ? WHERE user_id = ?', (amount, user_id))
    elif crypto_type == 'ETH':
        cursor.execute('UPDATE crypto_wallets SET eth_amount = ? WHERE user_id = ?', (amount, user_id))
    elif crypto_type == 'DOGE':
        cursor.execute('UPDATE crypto_wallets SET doge_amount = ? WHERE user_id = ?', (amount, user_id))
    conn.commit()

def get_current_prices():
    cursor.execute('SELECT * FROM crypto_prices ORDER BY id DESC LIMIT 1')
    result = cursor.fetchone()
    if not result:
        cursor.execute('INSERT INTO crypto_prices (btc_price, eth_price, doge_price) VALUES (?, ?, ?)', 
                      (INITIAL_PRICES['BTC'], INITIAL_PRICES['ETH'], INITIAL_PRICES['DOGE']))
        conn.commit()
        return INITIAL_PRICES
    return {'BTC': result[1], 'ETH': result[2], 'DOGE': result[3]}

def update_prices():
    current_prices = get_current_prices()
    new_prices = {}
    for crypto in ['BTC', 'ETH', 'DOGE']:
        change = random.uniform(-30, 30)
        new_price = current_prices[crypto] * (1 + change / 100)
        new_price = max(new_price, 0.01)
        new_prices[crypto] = round(new_price, 2)
    
    cursor.execute('INSERT INTO crypto_prices (btc_price, eth_price, doge_price) VALUES (?, ?, ?)', 
                  (new_prices['BTC'], new_prices['ETH'], new_prices['DOGE']))
    conn.commit()
    return new_prices

def get_top_players():
    cursor.execute('SELECT username, balance FROM users WHERE bot_id > 0 ORDER BY balance DESC LIMIT 5')
    return cursor.fetchall()

def transfer_money(from_user_id, to_user_id, amount):
    """Перевести деньги между пользователями"""
    from_user = get_user_by_telegram_id(from_user_id)
    to_user = get_user_by_telegram_id(to_user_id)
    
    if not from_user or not to_user:
        return False, "Один из пользователей не найден"
    
    if amount <= 0:
        return False, "Сумма должна быть больше 0"
    
    if from_user[3] < amount:
        return False, "Недостаточно средств"
    
    # Совершаем перевод
    new_from_balance = from_user[3] - amount
    new_to_balance = to_user[3] + amount
    
    update_balance(from_user_id, new_from_balance)
    update_balance(to_user_id, new_to_balance)
    
    # Записываем транзакцию
    cursor.execute('INSERT INTO transactions (from_user_id, to_user_id, amount) VALUES (?, ?, ?)',
                  (from_user_id, to_user_id, amount))
    conn.commit()
    
    return True, "Перевод успешен"

def add_chat_member(chat_id, user_id, username=None):
    """Добавить участника чата в базу"""
    cursor.execute('INSERT OR REPLACE INTO chat_members (chat_id, user_id, username) VALUES (?, ?, ?)',
                  (chat_id, user_id, username))
    conn.commit()

def get_chat_members(chat_id):
    """Получить всех участников чата"""
    cursor.execute('SELECT user_id, username FROM chat_members WHERE chat_id = ?', (chat_id,))
    return cursor.fetchall()

# Словарь команд
COMMAND_SYNONYMS = {
    'start': ['старт', 'начать', 'start'],
    'profile': ['профиль', 'profile'],
    'balance': ['баланс', 'balance', 'деньги'],
    'casino': ['казино', 'casino'],
    'game': ['игра', 'game', 'число'],
    'top': ['топ', 'top', 'лидеры'],
    'myid': ['мойид', 'myid', 'айди'],
    'debug': ['дебаг', 'debug'],
    'stats': ['стата', 'stats'],
    'admin_help': ['админ', 'admin'],
    'secret_bonus_admin': ['секрет', 'secret'],
    'crypto': ['крипта', 'crypto', 'курс'],
    'buy': ['купить', 'buy'],
    'sell': ['продать', 'sell'],
    'wallet': ['кошелек', 'wallet'],
    'update_prices': ['обновитьцены', 'updateprices'],
    'transfer': ['перевести', 'transfer', 'отправить'],
    'send': ['отправь', 'send', 'дать'],
    'chat_info': ['чатинфо', 'chatinfo', 'чатинформация'],
}

def normalize_command(text):
    if not text: return None
    if text.startswith('/'): text = text[1:]
    text = text.lower().strip()
    for cmd, syn in COMMAND_SYNONYMS.items():
        if text in syn or text == cmd: return cmd
    return None

# Инициализация
prices = get_current_prices()
print(f"🤖 Бот запущен! Цены: BTC=${prices['BTC']}, ETH=${prices['ETH']}, DOGE=${prices['DOGE']}")

# Обработчик новых участников чата
@dp.message(lambda message: message.new_chat_members is not None)
async def on_new_chat_members(message: types.Message):
    """Когда в чат добавляют бота или новых участников"""
    chat_id = message.chat.id
    
    # Регистрируем бота в чате
    for member in message.new_chat_members:
        if member.id == bot.id:
            await message.answer("👋 Привет! Я cx.Arcade бот! Напишите '/start' для регистрации в игре.")
            # Регистрируем всех текущих участников чата
            try:
                chat_members = await bot.get_chat_administrators(chat_id)
                for admin in chat_members:
                    user_id = admin.user.id
                    username = admin.user.username
                    create_user(user_id, username)  # Создаем пользователя
                    add_chat_member(chat_id, user_id, username)
            except:
                pass
        else:
            # Регистрируем нового участника
            user_id = member.id
            username = member.username
            create_user(user_id, username)
            add_chat_member(chat_id, user_id, username)

# Обработчик всех сообщений
@dp.message()
async def handle_all_messages(message: types.Message):
    # Регистрируем отправителя если его нет
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Если это группа/чат, добавляем в базу участников чата
    if message.chat.type in ['group', 'supergroup']:
        add_chat_member(message.chat.id, user_id, username)
    
    # Создаем пользователя если его нет
    if not get_user_by_telegram_id(user_id):
        create_user(user_id, username)
    
    text = message.text
    if not text:
        return
    
    # Проверяем, является ли это ответом для перевода
    if message.reply_to_message:
        replied_user_id = message.reply_to_message.from_user.id
        replied_username = message.reply_to_message.from_user.username
        
        # Регистрируем того, кому отвечают
        if not get_user_by_telegram_id(replied_user_id):
            create_user(replied_user_id, replied_username)
        
        # Пытаемся распарсить перевод
        words = text.split()
        if len(words) >= 2:
            try:
                amount = int(words[0]) if words[0].isdigit() else None
                if amount and amount > 0:
                    # Это похоже на перевод: "100 @username" или "100"
                    success, msg = transfer_money(user_id, replied_user_id, amount)
                    if success:
                        sender = get_user_by_telegram_id(user_id)
                        receiver = get_user_by_telegram_id(replied_user_id)
                        await message.answer(f"✅ Перевод успешен!\n"
                                           f"📤 От: {sender[2] or f'Игрок {sender[0]}'}\n"
                                           f"📥 Кому: {receiver[2] or f'Игрок {receiver[0]}'}\n"
                                           f"💰 Сумма: ${amount:,}\n"
                                           f"💳 Новый баланс отправителя: ${sender[3]-amount:,}")
                    else:
                        await message.answer(f"❌ Ошибка: {msg}")
                    return
            except:
                pass
    
    # Обработка команд
    cmd = normalize_command(text.split()[0])
    if not cmd:
        # Проверяем, не перевод ли это по ID
        words = text.split()
        if len(words) >= 2:
            # Формат: "перевести 100 123" или "100 123"
            try:
                if words[0].lower() in ['перевести', 'перевод', 'send', 'отправить', 'дать']:
                    if len(words) >= 3:
                        amount = int(words[1])
                        target = words[2]
                        
                        # Определяем получателя
                        to_user = None
                        if target.isdigit():
                            # По ID бота
                            to_user = get_user_by_bot_id(int(target))
                            if to_user:
                                to_user_id = to_user[1]
                            else:
                                await message.answer("❌ Пользователь с таким ID не найден")
                                return
                        else:
                            await message.answer("❌ Используйте ID получателя")
                            return
                        
                        # Совершаем перевод
                        success, msg = transfer_money(user_id, to_user_id, amount)
                        if success:
                            sender = get_user_by_telegram_id(user_id)
                            await message.answer(f"✅ Перевод успешен!\n"
                                               f"💰 Сумма: ${amount:,}\n"
                                               f"👤 Получатель ID: {target}\n"
                                               f"💳 Ваш баланс: ${sender[3]-amount:,}")
                        else:
                            await message.answer(f"❌ Ошибка: {msg}")
                        return
                
                # Формат: "100 123" (сумма ID)
                elif words[0].isdigit() and len(words) == 2 and words[1].isdigit():
                    amount = int(words[0])
                    target_id = int(words[1])
                    
                    to_user = get_user_by_bot_id(target_id)
                    if not to_user:
                        await message.answer("❌ Пользователь с таким ID не найден")
                        return
                    
                    success, msg = transfer_money(user_id, to_user[1], amount)
                    if success:
                        sender = get_user_by_telegram_id(user_id)
                        await message.answer(f"✅ Перевод успешен!\n"
                                           f"💰 ${amount:,} → Игрок {target_id}\n"
                                           f"💳 Ваш баланс: ${sender[3]-amount:,}")
                    else:
                        await message.answer(f"❌ Ошибка: {msg}")
                    return
                    
            except ValueError:
                pass
        
        await message.answer("❓ Напишите 'старт' для списка команд")
        return
    
    handlers = {
        'start': cmd_start,
        'profile': cmd_profile,
        'balance': cmd_balance,
        'casino': cmd_casino,
        'game': cmd_game,
        'top': cmd_top,
        'myid': cmd_myid,
        'debug': cmd_debug,
        'stats': cmd_stats,
        'admin_help': cmd_admin_help,
        'secret_bonus_admin': cmd_secret_bonus_admin,
        'crypto': cmd_crypto,
        'buy': cmd_buy,
        'sell': cmd_sell,
        'wallet': cmd_wallet,
        'update_prices': cmd_update_prices,
        'transfer': cmd_transfer,
        'send': cmd_transfer,
        'chat_info': cmd_chat_info,
    }
    
    if cmd in handlers:
        await handlers[cmd](message)

# Новые команды для переводов и чатов
async def cmd_transfer(message: types.Message):
    """Перевод денег"""
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("""
💸 КАК ПЕРЕВЕСТИ ДЕНЬГИ:

1️⃣ Ответом на сообщение:
   Просто ответьте на сообщение человека цифрой:
   "100" или "5000"

2️⃣ По ID игрока:
   перевод 100 123
   или просто: 100 123

3️⃣ В группах можно отвечать на сообщения

📋 Ваш ID: {user[0]}
        """.format(user=user))
        return
    
    try:
        amount = int(args[1])
        target = args[2]
        
        # Ищем получателя
        to_user = None
        
        if target.isdigit():
            # По ID бота
            to_user = get_user_by_bot_id(int(target))
            if not to_user:
                await message.answer("❌ Игрок с таким ID не найден")
                return
            to_user_id = to_user[1]
        else:
            await message.answer("❌ Введите ID получателя")
            return
        
        # Совершаем перевод
        success, msg = transfer_money(user_id, to_user_id, amount)
        if success:
            sender_name = user[2] or f"Игрок {user[0]}"
            receiver_name = to_user[2] or f"Игрок {to_user[0]}"
            
            await message.answer(f"""
✅ ПЕРЕВОД УСПЕШЕН!

📤 От: {sender_name}
📥 Кому: {receiver_name}
💰 Сумма: ${amount:,}
💳 Ваш новый баланс: ${user[3]-amount:,}
🆔 ID получателя: {to_user[0]}
            """)
        else:
            await message.answer(f"❌ {msg}")
            
    except ValueError:
        await message.answer("❌ Неверный формат. Используйте: перевод <сумма> <ID_игрока>")

async def cmd_chat_info(message: types.Message):
    """Информация о чате"""
    if message.chat.type not in ['group', 'supergroup']:
        await message.answer("ℹ️ Эта команда работает только в группах/чатах")
        return
    
    chat_id = message.chat.id
    members = get_chat_members(chat_id)
    
    if not members:
        await message.answer("📊 В чате пока нет зарегистрированных игроков")
        return
    
    # Получаем топ-5 игроков из этого чата
    cursor.execute('''
    SELECT u.username, u.balance, u.bot_id 
    FROM users u 
    JOIN chat_members cm ON u.user_id = cm.user_id 
    WHERE cm.chat_id = ? 
    ORDER BY u.balance DESC 
    LIMIT 5
    ''', (chat_id,))
    
    top_chat = cursor.fetchall()
    
    text = f"👥 ИНФОРМАЦИЯ О ЧАТЕ\n\n"
    text += f"📊 Зарегистрировано игроков: {len(members)}\n\n"
    text += f"🏆 ТОП ЧАТА:\n"
    
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    for i, (username, balance, bot_id) in enumerate(top_chat):
        name = username or f"Игрок {bot_id}"
        if len(name) > 15: name = name[:12] + "..."
        text += f"{medals[i]} {name}\n   💰 ${balance:,} | 🆔 {bot_id}\n"
    
    await message.answer(text)

# Обновленная команда старт
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username
    
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, username)
        bot_id = user[0]
        await message.answer(f"🎮 Welcome to cx.Arcade Casino!\n📋 Your Game ID: {bot_id}")
    else:
        bot_id = user[0]
    
    # Если это группа
    if message.chat.type in ['group', 'supergroup']:
        add_chat_member(message.chat.id, user_id, username)
        await message.answer(f"""
Добро пожаловать в cx.Arcade!

ВАШ ПРОФИЛЬ:
• Идентификатор игры: `{bot_id}` (используется для переводов)
• Баланс: "${пользователь[3]:,}`

💸 ДЕНЕЖНЫЕ ПЕРЕВОДЫ:
1️⃣ Ответить на сообщение с суммой: "500"
2️⃣ По игровому идентификатору: "/перевести 500 {bot_id}"
3️⃣ Короткий формат: "500 {bot_id}"

ИГРЫ И ЭКОНОМИКА:
Казино (вероятность выигрыша 50%, множитель от 2 до 10 раз)
Угадайте число (вероятность 1/6, множитель в 10 раз)
💰 Торговля криптовалютой (BTC/ETH/DOGE с ежедневными изменениями цен)

📊 КОМАНДЫ:
/balance - Проверка баланса
/profile - Ваш профиль
/casino <сумма> - Играйте в казино
/game <сумма> <1-6> - Угадайте число
/top - Таблица лидеров
/myid - Ваши идентификаторы

💰 РЫНОК КРИПТОВАЛЮТ:
/crypto - Цены на криптовалюты
/wallet - Ваш криптовалютный кошелек
/buy <BTC/ETH/DOGE> <сумма> - Купить криптовалюту
/sell <BTC/ETH/DOGE> <сумма> - Продать криптовалюту

👥 ФУНКЦИИ ЧАТА:
• Переводы через ответы
• Таблица лидеров чата: /chat_info
        """, parse_mode="Markdown")
    else:
        # Личные сообщения
        await message.answer(f"""
Добро пожаловать в cx.Arcade!

ВАШ ПРОФИЛЬ:
• Идентификатор игры: `{bot_id}` (используется для переводов)
• Баланс: "${user[3]:,}`

💸 ДЕНЕЖНЫЕ ПЕРЕВОДЫ:
1️⃣ Ответить на сообщение с суммой: "500"
2️⃣ По игровому идентификатору: "/перевести 500 {bot_id}"
3️⃣ Короткий формат: "500 {bot_id}"

ИГРЫ И ЭКОНОМИКА:
Казино (вероятность выигрыша 50%, множитель от 2 до 10 раз)
Угадайте число (вероятность 1/6, множитель в 10 раз)
💰 Торговля криптовалютой (BTC/ETH/DOGE с ежедневными изменениями цен)

📊 КОМАНДЫ:
/balance - Проверка баланса
/profile - Ваш профиль
/casino <сумма> - Играйте в казино
/game <сумма> <1-6> - Угадайте число
/top - Таблица лидеров
/myid - Ваши идентификаторы

💰 РЫНОК КРИПТОВАЛЮТ:
/crypto - Цены на криптовалюты
/wallet - Ваш криптовалютный кошелек
/buy <BTC/ETH/DOGE> <сумма> - Купить криптовалюту
/sell <BTC/ETH/DOGE> <сумма> - Продать криптовалюту

👥 ФУНКЦИИ ЧАТА:
• Переводы через ответы
• Таблица лидеров чата: /chat_info
        """, parse_mode="Markdown")

# Обновленная команда профиль
async def cmd_profile(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    wallet = get_crypto_wallet(user_id)
    prices = get_current_prices()
    
    crypto_value = sum(wallet[c] * prices[c.upper()] for c in ['btc', 'eth', 'doge'])
    total = user[3] + crypto_value
    
    level = "🌱 БОМЖАРА"
    if total >= 10000000: level = "🐋 КИТ"
    elif total >= 1000000: level = "🦈 МИЛЛИОНЕР"
    elif total >= 100000: level = "💰 БОГАЧ"
    elif total >= 10000: level = "🎮 ИГРОК"
    elif total >= 1000: level = "🎯 БОМЖ"
    
    text = f"""📋 ПРОФИЛЬ
🆔 ID: {user[0]}
💰 Баланс: ${user[3]:,}
💼 Крипта: ${crypto_value:,.2f}
⭐ Статус: {user[5]}
🏅 Уровень: {level}
💵 Всего: ${total:,.2f}"""
    
    if message.from_user.username:
        text += f"\n📱 @{message.from_user.username}"
    
    text += f"\n\n💸 Ваш ID для переводов: {user[0]}"
    
    await message.answer(text)

# Обновленная команда myid
async def cmd_myid(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    bot_id = user[0] if user else "?"
    
    await message.answer(f"""
📱 ВАШИ ID:
🔢 Telegram ID: {user_id}
📋 ID в боте: {bot_id}

💸 Для переводов используйте ID в боте
Пример: "перевод 100 {bot_id}"
Или ответьте на сообщение цифрой
    """)

# Остальные команды остаются без изменений (casino, game, crypto, buy, sell, wallet, update_prices, top, debug, stats, admin_help, secret_bonus_admin)
async def cmd_balance(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    await message.answer(f"💰 Ваш баланс: ${user[3]:,}")

async def cmd_casino(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("Используйте: казино <сумма>")
        return
    
    try: amount = int(args[1])
    except: 
        await message.answer("Введите число!")
        return
    
    if amount <= 0:
        await message.answer("Сумма > 0!")
        return
    
    if amount > user[3]:
        await message.answer(f"Недостаточно! Баланс: ${user[3]:,}")
        return
    
    await message.answer(f"✅ Ставка ${amount:,} принята!")
    await asyncio.sleep(1)
    
    koef = random.randint(2, 10)
    await message.answer(f"🎰 Коэффициент: x{koef}")
    await asyncio.sleep(1)
    
    if random.random() >= 0.5:
        win = amount * (koef - 1)
        new_balance = user[3] + win
        update_balance(user_id, new_balance)
        await message.answer(f"🎉 ПОБЕДА! +${win:,}")
    else:
        new_balance = user[3] - amount
        update_balance(user_id, new_balance)
        await message.answer(f"💔 ПРОИГРЫШ! -${amount:,}")
    
    update_last_game(user_id, int(time.time()))
    await message.answer(f"💰 Новый баланс: ${new_balance:,}")

async def cmd_game(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Используйте: игра <сумма> <1-6>")
        return
    
    try:
        amount = int(args[1])
        number = int(args[2])
    except:
        await message.answer("Введите числа!")
        return
    
    if amount <= 0:
        await message.answer("Сумма > 0!")
        return
    
    if not 1 <= number <= 6:
        await message.answer("Число от 1 до 6!")
        return
    
    if amount > user[3]:
        await message.answer(f"Недостаточно! Баланс: ${user[3]:,}")
        return
    
    new_balance = user[3] - amount
    update_balance(user_id, new_balance)
    
    await message.answer(f"🎲 Вы выбрали {number}")
    await asyncio.sleep(1)
    
    random_number = random.randint(1, 6)
    await message.answer(f"🎰 Выпало {random_number}")
    await asyncio.sleep(1)
    
    if number == random_number:
        win = amount * 10
        new_balance += win + amount
        update_balance(user_id, new_balance)
        await message.answer(f"🎉 УГАДАЛИ! +${win:,}")
    else:
        await message.answer(f"💔 Не угадали!")
    
    update_last_game(user_id, int(time.time()))
    await message.answer(f"💰 Баланс: ${new_balance:,}")

async def cmd_top(message: types.Message):
    top = get_top_players()
    if not top:
        await message.answer("📊 Пока нет игроков")
        return
    
    text = "🏆 ТОП ИГРОКОВ\n\n"
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    
    for i, (username, balance) in enumerate(top):
        name = username or f"Игрок {i+1}"
        if len(name) > 15: name = name[:12] + "..."
        text += f"{medals[i]} {name}\n   💰 ${balance:,}\n\n"
    
    await message.answer(text)

async def cmd_debug(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        await message.answer("Не зарегистрирован")
        return
    
    await message.answer(f"""
📋 ID: {user[0]}
👤 User ID: {user[1]}
💰 Balance: {user[3]}
🕐 Last game: {user[4]}
⭐ Status: {user[5]}
""")

async def cmd_stats(message: types.Message):
    if message.from_user.id != CREATOR_TELEGRAM_ID:
        await message.answer("❌ Только создатель!")
        return
    
    cursor.execute('SELECT COUNT(*) FROM users WHERE bot_id > 0')
    count = cursor.fetchone()[0]
    cursor.execute('SELECT SUM(balance) FROM users WHERE bot_id > 0')
    total = cursor.fetchone()[0] or 0
    
    await message.answer(f"📊 Статистика\n👥 Игроков: {count}\n💰 Всего денег: ${total:,}")

async def cmd_admin_help(message: types.Message):
    if message.from_user.id != CREATOR_TELEGRAM_ID:
        await message.answer("❌ Только создатель!")
        return
    
    await message.answer("👑 Команды создателя:\nстата, обновитьцены")

async def cmd_secret_bonus_admin(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("секрет money - 1.000.000$\nсекрет user - создатель")
        return
    
    if args[1].lower() == 'money':
        if user[5] != 'creator':
            await message.answer("❌ Только создатель!")
            return
        new = user[3] + 1000000
        update_balance(user_id, new)
        await message.answer(f"🎁 +1.000.000$\n💰 Новый баланс: ${new:,}")
    elif args[1].lower() == 'user':
        await message.answer(f"👑 Создатель: {CREATOR_USERNAME}")
    else:
        await message.answer("Используйте: money или user")

async def cmd_crypto(message: types.Message):
    prices = get_current_prices()
    text = "💰 КУРСЫ КРИПТЫ\n\n"
    for crypto, price in prices.items():
        text += f"• {crypto}: ${price:,.2f}\n"
    text += "\n💼 Ваш портфель: кошелек\n🛒 Купить: купить BTC 0.1\n💸 Продать: продать BTC 0.1"
    await message.answer(text)

async def cmd_wallet(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    wallet = get_crypto_wallet(user_id)
    prices = get_current_prices()
    
    text = "💼 КРИПТОКОШЕЛЕК\n\n"
    total = 0
    
    for crypto in ['BTC', 'ETH', 'DOGE']:
        amount = wallet[crypto.lower()]
        if amount > 0:
            value = amount * prices[crypto]
            total += value
            text += f"• {crypto}: {amount:.8f}\n  💰 ${value:,.2f}\n"
    
    if total == 0:
        text += "📝 Кошелек пуст!\n🛒 Купить: купить BTC 0.01"
    else:
        text += f"\n💵 Всего: ${total:,.2f}"
    
    await message.answer(text)

async def cmd_buy(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("купить BTC 0.1")
        return
    
    crypto = args[1].upper()
    if crypto not in ['BTC', 'ETH', 'DOGE']:
        await message.answer("BTC, ETH или DOGE")
        return
    
    try: amount = float(args[2])
    except: 
        await message.answer("Введите число!")
        return
    
    if amount <= 0:
        await message.answer("Количество > 0!")
        return
    
    # Проверка лимита
    if crypto in CRYPTO_LIMITS and CRYPTO_LIMITS[crypto]:
        wallet = get_crypto_wallet(user_id)
        if wallet[crypto.lower()] + amount > CRYPTO_LIMITS[crypto]:
            await message.answer(f"❌ Лимит {crypto}: {CRYPTO_LIMITS[crypto]}")
            return
    
    prices = get_current_prices()
    cost = amount * prices[crypto]
    
    if cost > user[3]:
        await message.answer(f"❌ Недостаточно! Нужно: ${cost:,.2f}")
        return
    
    # Покупка
    new_balance = user[3] - cost
    update_balance(user_id, new_balance)
    
    wallet = get_crypto_wallet(user_id)
    new_amount = wallet[crypto.lower()] + amount
    update_crypto_wallet(user_id, crypto, new_amount)
    
    await message.answer(f"✅ Куплено {amount} {crypto} за ${cost:,.2f}")
    await message.answer(f"💰 Баланс: ${new_balance:,}")

async def cmd_sell(message: types.Message):
    user_id = message.from_user.id
    user = get_user_by_telegram_id(user_id)
    if not user:
        user = create_user(user_id, message.from_user.username)
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("продать BTC 0.1")
        return
    
    crypto = args[1].upper()
    if crypto not in ['BTC', 'ETH', 'DOGE']:
        await message.answer("BTC, ETH или DOGE")
        return
    
    try: amount = float(args[2])
    except: 
        await message.answer("Введите число!")
        return
    
    if amount <= 0:
        await message.answer("Количество > 0!")
        return
    
    wallet = get_crypto_wallet(user_id)
    if amount > wallet[crypto.lower()]:
        await message.answer(f"❌ Недостаточно {crypto}!")
        return
    
    # Продажа
    prices = get_current_prices()
    income = amount * prices[crypto]
    
    new_balance = user[3] + income
    update_balance(user_id, new_balance)
    
    new_amount = wallet[crypto.lower()] - amount
    update_crypto_wallet(user_id, crypto, new_amount)
    
    await message.answer(f"✅ Продано {amount} {crypto} за ${income:,.2f}")
    await message.answer(f"💰 Баланс: ${new_balance:,}")

async def cmd_update_prices(message: types.Message):
    if message.from_user.id != CREATOR_TELEGRAM_ID:
        await message.answer("❌ Только создатель!")
        return
    
    old = get_current_prices()
    new = update_prices()
    
    text = "🔄 Цены обновлены!\n\n"
    for crypto in ['BTC', 'ETH', 'DOGE']:
        change = ((new[crypto] - old[crypto]) / old[crypto]) * 100
        arrow = "📈" if change > 0 else "📉" if change < 0 else "➡️"
        text += f"• {crypto}: ${new[crypto]:,.2f} {arrow} {change:+.2f}%\n"
    
    await message.answer(text)

# Запуск
async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("🤖 Бот запускается...")
    print("💸 Система переводов готова")
    print("👥 Поддержка чатов активирована")
    update_prices()
    asyncio.run(main())