import asyncio
import aiohttp
import json
import logging
import time
from BOT_TOKEN import TOKEN
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('checkpulse_bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Инициализация бота и диспетчера
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Простое хранилище состояния пользователей
user_states = {}

# Клавиатура для выбора типа проверки
def get_check_type_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="HTTP", callback_data="check_http")],
            [InlineKeyboardButton(text="PING", callback_data="check_ping")],
            [InlineKeyboardButton(text="TCP", callback_data="check_tcp")],
            [InlineKeyboardButton(text="TRACEROUTE", callback_data="check_traceroute")],
            [InlineKeyboardButton(text="DNS", callback_data="check_dns")],
            [InlineKeyboardButton(text="FULL", callback_data="check_full")]
        ]
    )
    return keyboard

# Основная клавиатура
def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="/start"), KeyboardButton(text="/check")],
            [KeyboardButton(text="/help"), KeyboardButton(text="/debug")]
        ],
        resize_keyboard=True
    )
    return keyboard

# Функция для исправления кодировки
def fix_encoding(text):
    """Исправляет кодировку текста из CP1251 в UTF-8"""
    if not text:
        return text
    
    try:
        # Пробуем декодировать из CP1251 (Windows-1251)
        return text.encode('cp1251').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            # Если не получается, пробуем другие кодировки
            return text.encode('cp1251').decode('cp866')
        except:
            # Если все равно ошибка, возвращаем как есть
            return text

# Функция для форматирования вывода ping
def format_ping_output(output):
    """Форматирует вывод ping команды в читаемый вид"""
    if not output:
        return "Нет данных"
    
    # Исправляем кодировку
    output = fix_encoding(output)
    
    # Убираем лишние пробелы и форматируем
    lines = output.strip().split('\n')
    formatted_lines = []
    
    for line in lines:
        line = line.strip()
        if line:
            # Заменяем некоторые символы для лучшего отображения
            line = line.replace('ЋЎ¬Ґ­', 'Обмен')
            line = line.replace('Ї ЄҐв ¬Ё', 'пакетами')
            line = line.replace('¤ ­­ле', 'данными')
            line = line.replace('ЋвўҐв', 'Ответ')
            line = line.replace('®в', 'от')
            line = line.replace('зЁб«®', 'число')
            line = line.replace('Ў ©в', 'байт')
            line = line.replace('ўаҐ¬п', 'время')
            line = line.replace('‘в вЁбвЁЄ ', 'Статистика')
            line = line.replace('¤«п', 'для')
            line = line.replace('Џ ЄҐв®ў', 'Пакетов')
            line = line.replace('®вЇа ў«Ґ­®', 'отправлено')
            line = line.replace('Ї®«гзҐ­®', 'получено')
            line = line.replace('Ї®вҐап­®', 'потеряно')
            line = line.replace('Ї®вҐам', 'потерь')
            line = line.replace('ЏаЁЎ«Ё§ЁвҐ«м­®Ґ', 'Приблизительное')
            line = line.replace('ўаҐ¬п', 'время')
            line = line.replace('ЇаЁҐ¬ -ЇҐаҐ¤ зЁ', 'приема-передачи')
            line = line.replace('ЊЁ­Ё¬ «м­®Ґ', 'Минимальное')
            line = line.replace('Њ ЄбЁ¬ «м­®Ґ', 'Максимальное')
            line = line.replace('‘аҐ¤­ҐҐ', 'Среднее')
            line = line.replace('¬бҐЄ', 'мсек')
            line = line.replace('¬б', 'мс')
            
            formatted_lines.append(line)
    
    return '\n'.join(formatted_lines)

# Функция для извлечения порта из target
def parse_target(target):
    """Извлекает хост и порт из строки target"""
    if ':' in target and not target.startswith('['):  # IPv6 адреса игнорируем
        host, port_str = target.rsplit(':', 1)
        if port_str.isdigit():
            return host, int(port_str)
    return target, None

# Функция для отправки начального запроса к API checkpulse.ru
async def create_check_task(target, check_type):
    """Создает задачу проверки и возвращает ID задачи"""
    url = "https://checkpulse.ru/api/checks"
    
    # Парсим target для извлечения порта
    host, port = parse_target(target)
    
    # Формируем payload согласно документации
    payload = {
        "target": host,
        "type": check_type
    }
    
    # Добавляем порт если указан и нужен для данного типа проверки
    if port and check_type in ['tcp', 'http']:
        payload["port"] = port
    
    # Для DNS проверки добавляем тип записи
    if check_type == 'dns':
        payload["record_type"] = "A"  # По умолчанию A-запись
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "TelegramBot/1.0"
    }
    
    # Логируем начало запроса
    logger.info(f"🔄 Создание задачи проверки: {url}")
    logger.info(f"📤 Target: {host}, Type: {check_type}, Port: {port}")
    logger.debug(f"📤 Payload: {json.dumps(payload, ensure_ascii=False)}")
    
    try:
        async with aiohttp.ClientSession() as session:
            start_time = datetime.now()
            
            logger.info(f"🚀 Выполняем POST запрос к {url}")
            
            async with session.post(url, json=payload, headers=headers, timeout=30) as response:
                response_time = (datetime.now() - start_time).total_seconds()
                
                logger.info(f"📥 Получен ответ: Status={response.status}, Time={response_time:.2f}s")
                
                response_text = await response.text()
                logger.info(f"📥 Длина ответа: {len(response_text)} символов")
                logger.debug(f"📥 Response body: {response_text}")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        logger.info(f"✅ Успешный парсинг JSON")
                        
                        # Извлекаем ID задачи
                        task_id = data.get("id")
                        status = data.get("status", "unknown")
                        
                        if task_id:
                            logger.info(f"📝 Создана задача: ID={task_id}, Status={status}")
                            return {
                                "success": True,
                                "task_id": task_id,
                                "status": status,
                                "initial_data": data,
                                "raw_json": response_text,
                                "response_time": response_time,
                                "status_code": response.status
                            }
                        else:
                            logger.error("❌ ID задачи не найден в ответе")
                            return {
                                "success": False,
                                "error": "Task ID not found in response",
                                "raw_response": response_text,
                                "response_time": response_time,
                                "status_code": response.status
                            }
                            
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ Ошибка парсинга JSON: {e}")
                        return {
                            "success": False,
                            "error": f"JSON parse error: {str(e)}",
                            "raw_response": response_text,
                            "response_time": response_time,
                            "status_code": response.status
                        }
                else:
                    logger.error(f"❌ HTTP ошибка: {response.status}")
                    return {
                        "success": False,
                        "error": f"HTTP error: {response.status}",
                        "status_code": response.status,
                        "raw_response": response_text,
                        "response_time": response_time
                    }
                    
    except asyncio.TimeoutError:
        logger.error("⏰ Таймаут при подключении к API (30 секунд)")
        return {
            "success": False,
            "error": "Timeout: API не ответил за 30 секунд"
        }
        
    except aiohttp.ClientConnectorError as e:
        logger.error(f"🔌 Ошибка подключения: {str(e)}")
        return {
            "success": False,
            "error": f"Connection error: {str(e)}"
        }
        
    except Exception as e:
        logger.error(f"💥 Неожиданная ошибка: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Unexpected error: {str(e)}"
        }

# Функция для получения статуса задачи
async def get_check_status(task_id):
    """Получает статус задачи по ID"""
    url = f"https://checkpulse.ru/api/checks/{task_id}"
    
    headers = {
        "User-Agent": "TelegramBot/1.0"
    }
    
    logger.info(f"🔄 Запрос статуса задачи: {task_id}")
    
    try:
        async with aiohttp.ClientSession() as session:
            start_time = datetime.now()
            
            logger.info(f"🚀 Выполняем GET запрос к {url}")
            
            async with session.get(url, headers=headers, timeout=30) as response:
                response_time = (datetime.now() - start_time).total_seconds()
                
                logger.info(f"📥 Получен ответ: Status={response.status}, Time={response_time:.2f}s")
                
                response_text = await response.text()
                logger.info(f"📥 Длина ответа: {len(response_text)} символов")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        logger.info(f"✅ Успешный парсинг JSON статуса")
                        return {
                            "success": True,
                            "data": data,
                            "raw_json": response_text,
                            "response_time": response_time,
                            "status_code": response.status
                        }
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ Ошибка парсинга JSON: {e}")
                        return {
                            "success": False,
                            "error": f"JSON parse error: {str(e)}",
                            "raw_response": response_text,
                            "response_time": response_time,
                            "status_code": response.status
                        }
                else:
                    logger.error(f"❌ HTTP ошибка при запросе статуса: {response.status}")
                    return {
                        "success": False,
                        "error": f"HTTP error: {response.status}",
                        "status_code": response.status,
                        "raw_response": response_text,
                        "response_time": response_time
                    }
                    
    except asyncio.TimeoutError:
        logger.error("⏰ Таймаут при запросе статуса (30 секунд)")
        return {
            "success": False,
            "error": "Timeout: API не ответил за 30 секунд"
        }
        
    except aiohttp.ClientConnectorError as e:
        logger.error(f"🔌 Ошибка подключения при запросе статуса: {str(e)}")
        return {
            "success": False,
            "error": f"Connection error: {str(e)}"
        }
        
    except Exception as e:
        logger.error(f"💥 Неожиданная ошибка при запросе статуса: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Unexpected error: {str(e)}"
        }

# Функция для опроса статуса задачи до завершения
async def poll_check_status(task_id, max_attempts=30, delay=2):
    """Опросит статус задачи до завершения или достижения максимального количества попыток"""
    logger.info(f"🔍 Начинаем опрос задачи {task_id} (макс. {max_attempts} попыток)")
    
    for attempt in range(1, max_attempts + 1):
        logger.info(f"📡 Попытка {attempt}/{max_attempts} для задачи {task_id}")
        
        status_result = await get_check_status(task_id)
        
        if not status_result["success"]:
            return status_result
        
        status_data = status_result["data"]
        current_status = status_data.get("status", "unknown")
        
        logger.info(f"📊 Статус задачи {task_id}: {current_status} (попытка {attempt})")
        
        # Исправляем логику завершения - статусы "ok" и "fail" означают завершение
        if current_status in ["ok", "fail"]:
            logger.info(f"✅ Задача {task_id} завершена со статусом: {current_status}")
            return status_result
        
        # Если статус "queued" или "processing", продолжаем опрос
        if current_status in ["queued", "processing"]:
            logger.info(f"⏳ Задача {task_id} все еще выполняется ({current_status}), ждем {delay} сек...")
            if attempt < max_attempts:
                await asyncio.sleep(delay)
            continue
        
        # Для неизвестных статусов тоже продолжаем опрос
        logger.info(f"❓ Неизвестный статус {current_status}, ждем {delay} сек...")
        if attempt < max_attempts:
            await asyncio.sleep(delay)
    
    # Если достигнуто максимальное количество попыток
    logger.warning(f"⏰ Достигнут лимит попыток для задачи {task_id}")
    last_status_result = await get_check_status(task_id)
    if last_status_result["success"]:
        last_status_result["timeout"] = True
        last_status_result["message"] = f"Достигнут лимит ожидания ({max_attempts * delay} сек)"
    return last_status_result

# Обработчик команды /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    logger.info(f"👤 Пользователь {message.from_user.id} запустил бота")
    welcome_text = """
🤖 Добро пожаловать в бот CheckPulse!

Я помогу проверить доступность ваших доменов и серверов через checkpulse.ru

📊 Бот создает задачу проверки и отслеживает ее статус до завершения.

Доступные команды:
/start - начать работу
/check - запустить проверку
/help - справка
/debug - диагностика

Выберите команду /check чтобы начать проверку!
    """
    await message.answer(welcome_text, reply_markup=get_main_keyboard())

# Обработчик команды /help
@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer("""
📋 Справка по боту CheckPulse

Доступные типы проверок:
• HTTP - проверка HTTP/HTTPS доступности
• PING - проверка доступности через ICMP ping
• TCP - проверка TCP портов
• TRACEROUTE - трассировка маршрута
• DNS - проверка DNS записей
• FULL - комплексная проверка

🔄 Процесс проверки:
1. Создается задача проверки
2. Бот получает ID задачи
3. Автоматически отслеживается статус
4. Показываются результаты

Примеры целей для проверки:
google.com
8.8.8.8
yandex.ru:80
example.com:443
    """)

# Обработчик команды /debug
@dp.message(Command("debug"))
async def cmd_debug(message: types.Message):
    user_id = message.from_user.id
    user_state = user_states.get(user_id, {})
    
    debug_info = f"""
🔧 Диагностическая информация:

👤 User ID: {user_id}
🎯 Сохраненная цель: {user_state.get('target', 'не установлена')}
🔄 Состояние: {user_state}

📊 Всего пользователей в памяти: {len(user_states)}
📝 Логи пишутся в файл: checkpulse_bot.log
🛠 Endpoint: https://checkpulse.ru/api/checks
    """
    
    await message.answer(debug_info)

# Обработчик команды /check
@dp.message(Command("check"))
async def cmd_check(message: types.Message):
    user_id = message.from_user.id
    user_states[user_id] = {"waiting_for_target": True}
    
    logger.info(f"🔍 Пользователь {user_id} начал новую проверку")
    
    await message.answer(
        "🔍 Введите домен или IP адрес для проверки:\n\n"
        "Примеры:\n"
        "• google.com\n"
        "• 8.8.8.8\n"
        "• yandex.ru:443\n"
        "• 192.168.1.1:8080",
        reply_markup=types.ForceReply(selective=True)
    )

# Обработчик ввода домена/IP
@dp.message()
async def process_target(message: types.Message):
    user_id = message.from_user.id
    
    if user_id in user_states and user_states[user_id].get("waiting_for_target"):
        target = message.text.strip()
        
        logger.info(f"🎯 Пользователь {user_id} ввел цель: {target}")
        
        # Сохраняем цель пользователя
        user_states[user_id] = {
            "waiting_for_target": False,
            "target": target,
            "timestamp": datetime.now().isoformat()
        }
        
        await message.answer(
            f"🎯 Цель для проверки: <code>{target}</code>\n\n"
            "📊 Теперь выберите тип проверки:",
            reply_markup=get_check_type_keyboard(),
            parse_mode="HTML"
        )
        
    else:
        # Если сообщение не связано с вводом цели, показываем подсказку
        await message.answer(
            "Используйте команду /check чтобы начать новую проверку\n"
            "Или /help для справки",
            reply_markup=get_main_keyboard()
        )

# Обработчик выбора типа проверки
@dp.callback_query()
async def process_check_type(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    check_type = callback.data.replace("check_", "")
    
    # Получаем цель из состояния пользователя
    if user_id in user_states and "target" in user_states[user_id]:
        target = user_states[user_id]["target"]
    else:
        await callback.answer("❌ Сначала введите цель для проверки через /check")
        return
    
    logger.info(f"🔧 Пользователь {user_id} выбрал проверку {check_type} для {target}")
    
    await callback.answer(f"Запускаем {check_type.upper()} проверку...")
    
    # Показываем сообщение о начале проверки
    status_message = await callback.message.answer(
        f"⏳ Создаю задачу <b>{check_type.upper()}</b> проверки для <code>{target}</code>...",
        parse_mode="HTML"
    )
    
    # Создаем задачу проверки
    task_result = await create_check_task(target, check_type)
    
    if not task_result["success"]:
        # Ошибка при создании задачи
        error_text = format_error_result(task_result, check_type, target)
        await status_message.edit_text(error_text, parse_mode="HTML")
        return
    
    # Получаем ID задачи
    task_id = task_result["task_id"]
    initial_status = task_result["status"]
    
    # Обновляем сообщение - задача создана, ожидаем выполнения
    await status_message.edit_text(
        f"✅ <b>Задача создана!</b>\n\n"
        f"🎯 Цель: <code>{target}</code>\n"
        f"📊 Тип: <b>{check_type.upper()}</b>\n"
        f"🆔 ID задачи: <code>{task_id}</code>\n"
        f"📈 Статус: <b>{initial_status}</b>\n\n"
        f"⏳ Ожидаем завершения проверки...",
        parse_mode="HTML"
    )
    
    # Опрашиваем статус задачи до завершения
    logger.info(f"🔍 Начинаем опрос задачи {task_id}")
    poll_result = await poll_check_status(task_id)
    
    # Форматируем финальный результат
    final_text = format_final_result(task_result, poll_result, check_type, target, task_id)
    
    # Отправляем результат
    await send_long_message(callback.message, final_text)

# Функция для отправки длинных сообщений с разбивкой
async def send_long_message(message, text, max_length=4096):
    """Разбивает длинное сообщение на части"""
    if len(text) <= max_length:
        await message.answer(text, parse_mode="HTML")
    else:
        # Разбиваем текст на части
        parts = []
        while text:
            if len(text) > max_length:
                # Ищем место для разрыва около max_length
                break_pos = text.rfind('\n', 0, max_length)
                if break_pos == -1:
                    break_pos = max_length
                parts.append(text[:break_pos])
                text = text[break_pos:].lstrip()
            else:
                parts.append(text)
                text = ""
        
        for i, part in enumerate(parts):
            await message.answer(part, parse_mode="HTML")

# Функция для форматирования ошибки
def format_error_result(task_result, check_type, target):
    """Форматирует сообщение об ошибке"""
    formatted_text = f"❌ <b>Ошибка при создании задачи</b>\n\n"
    formatted_text += f"🎯 Цель: <code>{target}</code>\n"
    formatted_text += f"📊 Тип: <b>{check_type.upper()}</b>\n"
    formatted_text += f"🚫 Ошибка: {task_result.get('error', 'Unknown error')}\n"
    
    if task_result.get('status_code'):
        formatted_text += f"📡 HTTP код: {task_result['status_code']}\n"
    
    formatted_text += "\n🔍 Попробуйте еще раз с /check"
    
    return formatted_text

# Функция для форматирования финального результата
def format_final_result(task_result, poll_result, check_type, target, task_id):
    """Форматирует финальный результат проверки"""
    
    formatted_text = f"📊 <b>Результаты проверки {check_type.upper()}</b>\n\n"
    formatted_text += f"🎯 Цель: <code>{target}</code>\n"
    formatted_text += f"🆔 ID задачи: <code>{task_id}</code>\n"
    formatted_text += f"🕒 Время завершения: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    
    if poll_result.get("timeout"):
        formatted_text += f"⏰ <b>Внимание:</b> {poll_result['message']}\n\n"
    
    if poll_result["success"]:
        status_data = poll_result["data"]
        current_status = status_data.get("status", "unknown")
        
        # Определяем эмодзи для статуса
        if current_status == "ok":
            status_emoji = "✅"
            status_text = "УСПЕШНО"
        elif current_status == "fail":
            status_emoji = "❌"
            status_text = "НЕУДАЧА"
        else:
            status_emoji = "⚠️"
            status_text = current_status.upper()
        
        formatted_text += f"{status_emoji} <b>Финальный статус:</b> {status_text}\n\n"
        
        # Показываем данные из поля data.output если есть
        if "data" in status_data and status_data["data"]:
            data_output = status_data["data"].get("output")
            if data_output:
                # Форматируем вывод в зависимости от типа проверки
                if check_type == "ping":
                    formatted_output = format_ping_output(data_output)
                else:
                    formatted_output = fix_encoding(data_output)
                
                formatted_text += "📄 <b>Результат проверки:</b>\n"
                formatted_text += f"<code>{formatted_output}</code>\n\n"
        
        # Показываем основные метрики если есть
        response_time = status_data.get("response_time")
        code = status_data.get("code")
        
        if response_time is not None:
            formatted_text += f"⏱ <b>Время ответа:</b> {response_time} мс\n"
        if code is not None:
            formatted_text += f"🔢 <b>Код:</b> {code}\n"
            
    else:
        formatted_text += f"❌ <b>Ошибка при получении статуса:</b> {poll_result.get('error', 'Unknown error')}\n"
    
    formatted_text += "\n🔍 Для новой проверки используйте /check"
    
    return formatted_text

# Обработчик для очистки состояния пользователя
@dp.message(Command("new"))
async def cmd_new(message: types.Message):
    user_id = message.from_user.id
    if user_id in user_states:
        del user_states[user_id]
    await message.answer("✅ Состояние сброшено. Используйте /check для новой проверки.")

# Запуск бота
async def main():
    logger.info("🚀 Бот CheckPulse запускается...")
    print("Бот CheckPulse запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())