# -*- coding: utf-8 -*-
"""
================================================================================
  АГЕНТ  —  голосовой и визуальный ПК-ассистент для Windows (аналог Джарвиса)
================================================================================

Один файл, многопоточность (threading), без скачивания моделей и без API-ключей
(общение с нейросетью через локальную библиотеку gpt4all).

Возможности:
  1. Умный разговорный ИИ: локальная модель gpt4all (без сайтов, ключей и интернета).
  2. Активация по двойному хлопку в фоне (sounddevice).
  3. Распознавание лица и жестов через веб-камеру (opencv + mediapipe).
  4. Голосовое управление и синтез речи (SpeechRecognition + pyttsx3).
  5. Тёмный GUI-лаунчер в стиле Джарвиса (tkinter).
  6. Сборка в .exe через PyInstaller.

Установка всех библиотек (ОДНА команда):
  pip install gpt4all pyttsx3 SpeechRecognition sounddevice numpy opencv-python mediapipe pyautogui pyinstaller Pillow

Сборка в Agent.exe (ОДНА команда):
  pyinstaller --onefile --noconsole --collect-all mediapipe --collect-all gpt4all --add-data "README.txt;." agent.py

Примечание: для русской озвучки в Windows должен быть установлен русский голос
(Параметры -> Время и язык -> Речь). Если русского голоса нет, pyttsx3 использует
голос по умолчанию.
================================================================================
"""

import sys
import os
import time
import math
import re
import json
import threading
import queue
import subprocess
import webbrowser
import datetime

import tkinter as tk
from tkinter import ttk, messagebox

# ---------------------------------------------------------------------------
#  ЖУРНАЛ ОШИБОК: файл agent_log.txt рядом с программой.
#  В режиме --noconsole ошибки не видны, поэтому пишем их в файл.
# ---------------------------------------------------------------------------
def _app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

LOG_PATH = os.path.join(_app_dir(), "agent_log.txt")
IMPORT_ERRORS = []   # ошибки загрузки необязательных библиотек

def log(msg):
    line = f"{datetime.datetime.now():%H:%M:%S} {msg}"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    try:
        print(line)
    except Exception:
        pass

# numpy нужен для обработки аудио-буфера
import numpy as np

# --- Библиотеки, которые могут отсутствовать на машине без камеры/мыши ---
try:
    import pyautogui
    pyautogui.FAILSAFE = True   # Ctrl движение мыши в угол — аварийная остановка
    pyautogui.PAUSE = 0.0
    PYAUTOGUI_OK = True
except Exception:
    PYAUTOGUI_OK = False

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except Exception:
    PIL_OK = False

# --- Распознавание речи (только AudioData + recognize_google, PyAudio не нужен) ---
try:
    import speech_recognition as sr
    SR_OK = True
except Exception as e:
    SR_OK = False
    IMPORT_ERRORS.append(f"SpeechRecognition: {e}")

# --- Камера и MediaPipe (опционально) ---
try:
    import cv2
    import mediapipe as mp
    CAMERA_OK = True
except Exception as e:
    CAMERA_OK = False
    IMPORT_ERRORS.append(f"opencv/mediapipe: {e}")

# --- Звук / микрофон через sounddevice (PortAudio встроен в колесо) ---
try:
    import sounddevice as sd
    SD_OK = True
except Exception as e:
    SD_OK = False
    IMPORT_ERRORS.append(f"sounddevice: {e}")


# ============================================================================
#  КОНСТАНТЫ И НАСТРОЙКИ
# ============================================================================

# Системный промпт для нейросети (стиль Джарвиса)
SYSTEM_PROMPT = (
    "Ты — голосовой помощник Агент в стиле Джарвиса. "
    "Обращайся к пользователю \"сэр\". "
    "Отвечай кратко, по делу и дружелюбно на русском языке, "
    "без смайликов и лишней воды."
)

# Локальная нейросеть (gpt4all): работает на этом ПК, без сайтов и без ключей.
# Файл модели лежит в папке models рядом с программой. Если его нет, он
# скачивается один раз; после этого Агент работает полностью офлайн.
LOCAL_MODEL_NAME = "Llama-3.2-1B-Instruct-Q4_0.gguf"
MODEL_DIR = os.path.join(_app_dir(), "models")

# Цвета интерфейса (тёмно-сине-чёрный фон, неоново-голубой текст)
DARK_BG   = "#04060f"
PANEL_BG  = "#0a1430"
BTN_BG    = "#0e1f4a"
BTN_ACTIVE= "#16408f"
NEON      = "#39c6ff"
NEON_DIM  = "#1f7fae"

# ----------------------------------------------------------------------------
#  СЛОВАРЬ ПУТЕЙ К ПРОГРАММАМ  (легко добавляйте свои .exe)
# ----------------------------------------------------------------------------
# Значение None — открыть браузер по умолчанию (главную страницу).
PROGRAMS = {
    "блокнот":   "notepad.exe",
    "notepad":   "notepad.exe",
    "калькулятор": "calc.exe",
    "calc":      "calc.exe",
    "проводник": "explorer.exe",
    "explorer":  "explorer.exe",
    "браузер":   None,                       # откроет стартовую страницу браузера
    "steam":     r"C:\Program Files (x86)\Steam\steam.exe",
    "telegram":  r"C:\Users\%USERNAME%\AppData\Roaming\Telegram Desktop\Telegram.exe",
    "discord":   r"C:\Users\%USERNAME%\AppData\Local\Discord\Update.exe",
    "диспетчер задач": "taskmgr.exe",
    "paint":     "mspaint.exe",
    "калькулятор windows": "calc.exe",
    # Пример добавления своей программы:
    # "моя игра": r"D:\Games\MyGame\game.exe",
}

# ----------------------------------------------------------------------------
#  СЛОВАРЬ САЙТОВ (для команд вида "открой youtube")
# ----------------------------------------------------------------------------
SITES = {
    "youtube": "https://youtube.com",
    "ютуб":    "https://youtube.com",
    "google":  "https://google.com",
    "гугл":    "https://google.com",
    "yandex":  "https://yandex.ru",
    "яндекс":  "https://yandex.ru",
    "vk":      "https://vk.com",
    "вконтакте": "https://vk.com",
    "github":  "https://github.com",
    "twitch":  "https://twitch.tv",
}

# Пороги для детекции речи (нормированный RMS 0..1)
SPEECH_ONSET_MIN = 0.03     # минимальный порог начала речи
SPEECH_OFF_RATIO = 0.6      # порог окончания относительно порога начала
SILENCE_END      = 0.7      # секунд тишины до завершения захвата фразы
MAX_PHRASE       = 8.0      # максимальная длительность фразы, сек

# Две настраиваемые кнопки быстрого запуска (ключи из словаря PROGRAMS)
CUSTOM_BUTTONS = ["steam", "telegram"]


# ============================================================================
#  КЛАСС АУДИО-ДВИЖКА: микрофон, хлопки и захват речи в ОДНОМ потоке
#  (используем sounddevice, чтобы не конфликтовать за микрофон с другими библиотеками)
# ============================================================================
class AudioInput:
    def __init__(self):
        self.sr = 16000
        self.blocksize = 1024                     # ~64 мс при 16 кГц
        self.stream = None
        self.running = True

        # адаптивный шумовой порог и огибающая для хлопков
        self.noise_floor = 0.01
        self.env = 0.0
        self.in_peak = False
        self.last_peak_time = 0.0
        self.waiting_clap = False
        self.clap_event = threading.Event()

        # состояние захвата речи
        self.capture_requested = False
        self.capturing = False
        self.silence_frames = 0
        self.rec_buffer = []
        self.captured = None
        self.capture_done = threading.Event()

        self.speaking = False          # True пока Агент сам говорит (чтобы не ловить свой голос)
        self.lock = threading.Lock()

        self.recognizer = sr.Recognizer() if SR_OK else None

        if SD_OK:
            # Пробуем 16 кГц, а если микрофон его не поддерживает — другие частоты
            for rate in (16000, 44100, 48000):
                try:
                    self.sr = rate
                    self.blocksize = int(rate * 0.064)     # ~64 мс блоки
                    self.stream = sd.InputStream(
                        samplerate=rate, channels=1, dtype='int16',
                        blocksize=self.blocksize, callback=self._callback)
                    self.stream.start()
                    log(f"Микрофон открыт, частота {rate} Гц")
                    break
                except Exception as e:
                    log(f"Микрофон не открылся на {rate} Гц: {e}")
                    self.stream = None
            if self.stream is None:
                log("Микрофон не найден: голосовые команды недоступны")

    # ---- вычисление RMS (громкости) из int16-буфера ----
    @staticmethod
    def _rms(data_int16):
        f = data_int16.astype(np.float32) / 32768.0
        return float(np.sqrt(np.mean(f * f) + 1e-12))

    # ---- callback звукового потока (вызывается в отдельном потоке PortAudio) ----
    def _callback(self, indata, frames, time_info, status):
        if not self.running or self.stream is None:
            return
        data = indata.flatten()                      # 1D int16
        level = self._rms(data)

        # адаптивная оценка шума окружения
        self.noise_floor = self.noise_floor * 0.999 + level * 0.001
        # огибающая (peak-hold с затуханием) — нужна для детекции резкого хлопка
        self.env = max(level, self.env * 0.85)

        # ----- ДЕТЕКЦИЯ ДВОЙНОГО ХЛОПКА -----
        clap_thr = max(0.12, self.noise_floor * 6.0)
        if self.waiting_clap and not self.speaking:
            if level > clap_thr and not self.in_peak:
                self.in_peak = True
                now = time.time()
                # два резких пика с интервалом 0.1 – 0.6 сек
                if self.last_peak_time and (0.1 <= (now - self.last_peak_time) <= 0.6):
                    self.clap_event.set()
                self.last_peak_time = now
            elif level < clap_thr * 0.5:
                self.in_peak = False

        # ----- ЗАХВАТ РЕЧИ (VAD на основе энергии) -----
        with self.lock:
            if self.capture_requested and not self.speaking:
                sp_onset = max(SPEECH_ONSET_MIN, self.noise_floor * 4.0)
                sp_off = sp_onset * SPEECH_OFF_RATIO
                if not self.capturing:
                    if level > sp_onset:
                        self.capturing = True
                        self.silence_frames = 0
                if self.capturing:
                    self.rec_buffer.append(data.copy())
                    block_sec = self.blocksize / self.sr
                    if level < sp_off:
                        self.silence_frames += 1
                        if self.silence_frames * block_sec > SILENCE_END:
                            self._finish_capture()
                    else:
                        self.silence_frames = 0
                    if len(self.rec_buffer) * block_sec > MAX_PHRASE:
                        self._finish_capture()

    def _finish_capture(self):
        self.capture_requested = False
        self.capturing = False
        self.captured = b''.join(b.tobytes() for b in self.rec_buffer)
        self.rec_buffer = []
        self.capture_done.set()

    # ---- ожидание двойного хлопка (вызывается из голосового потока) ----
    def wait_clap(self, timeout=1.0):
        with self.lock:
            self.capture_requested = False   # на всякий случай сбрасываем захват речи
        self.waiting_clap = True
        self.clap_event.clear()
        return self.clap_event.wait(timeout=timeout)

    def stop_waiting_clap(self):
        self.waiting_clap = False
        self.clap_event.clear()

    # ---- захват и распознавание одной команды ----
    def listen_command(self, timeout=7.0):
        with self.lock:
            self.rec_buffer = []
            self.capturing = False
            self.silence_frames = 0
            self.captured = None
            self.capture_requested = True
            self.capture_done.clear()
        self.capture_done.wait(timeout=timeout + 2.0)
        with self.lock:
            raw = self.captured
            self.captured = None
        if not raw:
            return None
        if not SR_OK or self.recognizer is None:
            log("Распознавание речи недоступно (нет SpeechRecognition)")
            return None
        audio = sr.AudioData(raw, self.sr, 2)   # 16 бит/2 байта на сэмпл
        try:
            text = self.recognizer.recognize_google(audio, language="ru-RU")
            log(f"Распознано: {text}")
            return text
        except sr.UnknownValueError:
            log("Речь не распознана (тишина или шум)")
            return None
        except sr.RequestError as e:
            log(f"Сервис распознавания недоступен (нужен интернет): {e}")
            return None
        except Exception as e:
            log(f"Ошибка распознавания: {e}")
            return None

    def stop(self):
        self.running = False
        try:
            if self.stream is not None:
                self.stream.stop()
                self.stream.close()
        except Exception:
            pass


# ============================================================================
#  ГЛАВНЫЙ КЛАСС АССИСТЕНТА
# ============================================================================
class Agent:
    def __init__(self):
        self.running = True

        # режимы
        self.camera_mode = False
        self.gesture_mode = False
        self.chat_mode = True
        self.preview_visible = True
        self.window_hidden = False

        # состояние камеры/жестов
        self.face_present = False
        self.last_greet = 0.0
        self.mouse_down = False
        self.latest_frame = None

        # аудио
        self.audio = AudioInput() if SD_OK else None

        # локальная нейросеть (gpt4all)
        self.local_ai = None                 # локальная модель (грузится в фоне)
        self.ai_lock = threading.Lock()      # один запрос к модели за раз

        # очередь синтеза речи
        self.tts_queue = queue.Queue()
        self.tts_thread = None

        # tkinter
        self.root = None
        self.var_camera = None
        self.var_gesture = None
        self.var_chat = None
        self.clock_label = None
        self.date_label = None
        self.status_label = None
        self.preview_label = None
        self.calc_entry = None

        # потоки
        self.voice_thread = None
        self.camera_thread = None

    #  ЛОКАЛЬНАЯ НЕЙРОСЕТЬ (gpt4all): работает на этом ПК
    # ------------------------------------------------------------------
    def load_local_model(self):
        """Загрузка модели в фоновом потоке, чтобы окно не зависало."""
        try:
            from gpt4all import GPT4All
        except Exception as e:
            log(f"gpt4all не установлен: {e}")
            self.set_status("Нейросеть не установлена")
            return
        try:
            os.makedirs(MODEL_DIR, exist_ok=True)
            self.set_status("Загружаю нейросеть...")
            self.local_ai = GPT4All(LOCAL_MODEL_NAME, model_path=MODEL_DIR,
                                    n_threads=os.cpu_count() or 4,
                                    allow_download=True)
            log(f"Локальная модель загружена: {LOCAL_MODEL_NAME}")
        except Exception as e:
            log(f"Не удалось загрузить локальную модель: {e}")
            self.local_ai = None
            self.set_status("Нейросеть недоступна")

    def ask_ai(self, prompt):
        """Ответ локальной модели. Никаких сайтов и внешних сервисов."""
        if self.local_ai is None:
            return ("Сэр, нейросеть ещё загружается или не установлена. "
                    "Подождите немного или проверьте файл agent_log.txt.")
        self.set_status("Думаю...")
        try:
            with self.ai_lock:
                with self.local_ai.chat_session(system_prompt=SYSTEM_PROMPT):
                    ans = self.local_ai.generate(prompt, max_tokens=200, temp=0.7)
            ans = (ans or "").strip()
            return ans if ans else "Сэр, у меня не нашлось ответа на этот вопрос."
        except Exception as e:
            log(f"Ошибка локальной нейросети: {e}")
            return "Сэр, произошла ошибка нейросети. Подробности в журнале."

    # ------------------------------------------------------------------
    #  СИНТЕЗ РЕЧИ (pyttsx3, отдельный поток)
    # ------------------------------------------------------------------
    def speak(self, text):
        if text:
            self.tts_queue.put(str(text))

    def tts_worker(self):
        """Поток озвучки. Сначала пробует pyttsx3 (голоса Windows SAPI5).
        Если движок не запустился, использует встроенный синтезатор Windows
        через PowerShell, поэтому Агент всё равно говорит."""
        engine = None
        try:
            try:
                import comtypes
                comtypes.CoInitialize()   # COM нужен в не главном потоке Windows
            except Exception:
                pass
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty('rate', 165)
            try:
                for v in engine.getProperty('voices'):
                    if any(k in (v.name + v.id).lower() for k in ['russian', 'ru-ru', 'ru_ru', 'рус']):
                        engine.setProperty('voice', v.id)
                        break
            except Exception:
                pass
            log("Движок pyttsx3 запущен")
        except Exception as e:
            log(f"pyttsx3 не запустился, использую голос Windows через PowerShell: {e}")
            engine = None

        while self.running:
            text = self.tts_queue.get()
            if text is None:
                break
            if self.audio:
                self.audio.speaking = True      # не слушать собственный голос
            try:
                if engine is not None:
                    try:
                        engine.say(text)
                        engine.runAndWait()
                    except Exception as e:
                        log(f"Ошибка pyttsx3: {e}")
                        self._speak_powershell(text)
                else:
                    self._speak_powershell(text)
            except Exception as e:
                log(f"Ошибка озвучки: {e}")
            finally:
                time.sleep(0.4)                 # хвост эха
                if self.audio:
                    self.audio.speaking = False
            time.sleep(0.05)

    @staticmethod
    def _speak_powershell(text):
        """Запасная озвучка: System.Speech есть в любой Windows.
        Текст передаётся через переменную окружения, поэтому кавычки не ломают команду."""
        if os.name != "nt":
            print("[АГЕНТ]:", text)
            return
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try { $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet, "
            "[System.Speech.Synthesis.VoiceAge]::NotSet, 0, "
            "(New-Object System.Globalization.CultureInfo('ru-RU'))) } catch {}; "
            "$s.Speak($env:AGENT_TEXT)"
        )
        env = dict(os.environ, AGENT_TEXT=text)
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       env=env, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    # ------------------------------------------------------------------
    #  ГОЛОСОВОЙ ПОТОК: ждёт хлопок ИЛИ слушает команды
    # ------------------------------------------------------------------
    def voice_loop(self):
        while self.running:
            # --- РЕЖИМ ОЖИДАНИЯ ДВОЙНОГО ХЛОПКА (окно свёрнуто) ---
            if self.window_hidden:
                if self.audio is None:
                    time.sleep(1.0)
                    continue
                self.set_status("Жду двойной хлопок...")
                if self.audio.wait_clap(timeout=1.0):
                    self.audio.stop_waiting_clap()
                    self.window_hidden = False
                    self.call_in_gui(self.show_window)
                    self.speak("Здравствуйте, сэр. Чем я могу вам помочь?")
                    time.sleep(0.9)   # пауза, чтобы не поймать собственный голос
                continue

            # --- ОКНО ВИДИМО (не ждём хлопок) ---
            if self.audio:
                self.audio.stop_waiting_clap()

            if not self.chat_mode:
                time.sleep(0.2)
                continue

            # не начинаем слушать, пока сами говорим
            if self.audio and self.audio.speaking:
                time.sleep(0.2)
                continue

            if not self.audio or self.audio.stream is None:
                self.set_status("Микрофон не найден")
                time.sleep(2.0)
                continue
            self.set_status("Слушаю...")
            text = self.audio.listen_command(timeout=7.0)
            if text:
                self.process_command(text)
            time.sleep(0.05)

    # ------------------------------------------------------------------
    #  РАЗБОР И ВЫПОЛНЕНИЕ КОМАНДЫ
    # ------------------------------------------------------------------
    def process_command(self, text):
        t = (text or "").lower()
        if not t:
            return

        self.set_status("Думаю...")

        # --- YouTube / сайты ---
        if "ютуб" in t or "youtube" in t:
            self.open_site("https://youtube.com")
            self.speak("Открываю YouTube, сэр.")
            return
        for key, url in SITES.items():
            if key in t and key not in ("youtube", "ютуб"):
                self.open_site(url)
                self.speak(f"Открываю {key}, сэр.")
                return

        # --- Время ---
        if any(p in t for p in ["который час", "сколько времени", "время сейчас",
                                "скажи время", "текущее время", "время"]):
            self.speak(self._time_phrase())
            return

        # --- Калькулятор (встроенный) ---
        if "калькулятор" in t:
            self.call_in_gui(self.show_calculator)
            self.speak("Калькулятор открыт, сэр.")
            return

        # --- Проводник ---
        if "проводник" in t or "explorer" in t:
            self.launch_program("explorer")
            self.speak("Открываю проводник, сэр.")
            return

        # --- Свернуться / спать ---
        if any(p in t for p in ["свернись", "сверни", "спать", "засни",
                                "скройся", "в сон", "укройся"]):
            self.window_hidden = True
            self.call_in_gui(self._do_hide)
            self.speak("Свернулся, сэр. Жду двойной хлопок.")
            return

        # --- Жесты вкл/выкл ---
        if ("включи" in t and "жест" in t) or "жесты вкл" in t:
            self.set_gesture(True)
            self.speak("Режим жестов включён, сэр.")
            return
        if ("выключи" in t and "жест" in t) or "жесты выкл" in t:
            self.set_gesture(False)
            self.speak("Режим жестов выключен, сэр.")
            return

        # --- Камера вкл/выкл ---
        if ("включи" in t and "камер" in t) or "камеру вкл" in t:
            self.set_camera(True)
            self.speak("Камера включена, сэр.")
            return
        if ("выключи" in t and "камер" in t) or "камеру выкл" in t:
            self.set_camera(False)
            self.speak("Камера выключена, сэр.")
            return

        # --- Режим разговора (ИИ) вкл/выкл ---
        if ("выключи" in t and ("разговор" in t or "ии" in t or "интеллект" in t)):
            self.chat_mode = False
            self.call_in_gui(lambda: self.var_chat.set(0))
            self.speak("Режим разговора выключен, сэр.")
            return
        if ("включи" in t and ("разговор" in t or "ии" in t or "интеллект" in t)):
            self.chat_mode = True
            self.call_in_gui(lambda: self.var_chat.set(1))
            self.speak("Режим разговора включён, сэр.")
            return

        # --- Открыть/запустить программу ---
        if "открой" in t or "открыть" in t or "запусти" in t or "запустить" in t:
            name = t
            for w in ["открой", "открыть", "запусти", "запустить", "пожалуйста",
                      "сэр", "агент", "приложение", "программу", "программа",
                      "windows", "виндовс"]:
                name = name.replace(w, "")
            name = name.strip(" .,!?")
            if name:
                # 1. Программа из словаря или из системы
                if self.launch_program(name):
                    self.speak(f"Запускаю {name}, сэр.")
                    return
                # 2. Сайт: «открой chatgpt» -> https://chatgpt.com
                url = self._guess_url(name)
                if url:
                    self.open_site(url)
                    self.speak(f"Открываю {name}, сэр. Если сайт не загрузится, "
                               f"он может быть недоступен в вашем регионе.")
                else:
                    self.speak(f"Сэр, я не нашёл программу или сайт {name}.")
            return

        # --- ИНАЧЕ: отправляем запрос нейросети и озвучиваем ответ ---
        answer = self.ask_ai(text)
        self.speak(answer)

    # ------------------------------------------------------------------
    #  ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ: программы / сайты / время
    # ------------------------------------------------------------------
    def _run_path(self, path):
        try:
            if path is None:
                webbrowser.open("https://www.google.com")
                return True
            path = os.path.expandvars(os.path.expanduser(path))
            if os.path.exists(path):
                os.startfile(path) if hasattr(os, "startfile") else subprocess.Popen([path])
                return True
            # попытка запустить по имени (если в PATH)
            subprocess.Popen(path, shell=True)
            return True
        except Exception:
            try:
                subprocess.Popen(path, shell=True)
                return True
            except Exception:
                return False

    def launch_program(self, name):
        name = name.strip().lower()
        if not name:
            return False
        # прямое совпадение
        if name in PROGRAMS:
            return self._run_path(PROGRAMS[name])
        # поиск по подстроке среди ключей
        for key, path in PROGRAMS.items():
            if key in name or name in key:
                return self._run_path(path)
        # иначе пробуем запустить как есть
        return self._run_path(name)

    def open_site(self, url):
        try:
            return webbrowser.open(url)
        except Exception:
            return False

    @staticmethod
    def _guess_url(name):
        """Превращает название вида 'chatgpt' или 'example.org' в адрес сайта.
        Для названий на русском вернёт None (сайт не угадывается)."""
        n = name.strip().lower().replace(" ", "")
        if re.fullmatch(r"[a-z0-9-]+", n):
            return f"https://{n}.com"
        if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", n):
            return f"https://{n}"
        return None

    @staticmethod
    def _plural(n, one, few, many):
        n = abs(n) % 100
        if 10 <= n <= 20:
            return many
        if n % 10 == 1:
            return one
        if 2 <= n % 10 <= 4:
            return few
        return many

    def _time_phrase(self):
        now = datetime.datetime.now()
        h, m = now.hour, now.minute
        h_word = self._plural(h, "час", "часа", "часов")
        m_word = self._plural(m, "минута", "минуты", "минут")
        return f"Сейчас {h} {h_word} {m} {m_word}, сэр."

    # ------------------------------------------------------------------
    #  ПЕРЕКЛЮЧАТЕЛИ РЕЖИМОВ (вызываются из потоков и из GUI)
    # ------------------------------------------------------------------
    def set_gesture(self, val):
        self.gesture_mode = val
        # жесты требуют камеру — включаем её автоматически
        if val and CAMERA_OK:
            self.camera_mode = True
            self.call_in_gui(lambda: self.var_camera.set(1))
        self.call_in_gui(lambda: self.var_gesture.set(1 if val else 0))

    def set_camera(self, val):
        self.camera_mode = val
        self.call_in_gui(lambda: self.var_camera.set(1 if val else 0))

    # ------------------------------------------------------------------
    #  КАМЕРА: лицо + жесты (отдельный поток)
    # ------------------------------------------------------------------
    def camera_loop(self):
        if not CAMERA_OK:
            return
        cap = None
        face_det = mp.solutions.face_detection.FaceDetection(min_detection_confidence=0.5)
        hands = mp.solutions.hands.Hands(
            max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.6)

        while self.running:
            active = self.camera_mode or self.gesture_mode
            if not active:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                    cap = None
                time.sleep(0.2)
                continue

            if cap is None or not cap.isOpened():
                cap = cv2.VideoCapture(0)
                if not cap.isOpened():
                    time.sleep(1.0)
                    continue

            ret, frame = cap.read()
            if not ret:
                time.sleep(0.05)
                continue

            frame = cv2.flip(frame, 1)                     # зеркально для естественного управления
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # --- СЛЕЖЕНИЕ ЗА ЛИЦОМ (приветствие при появлении) ---
            if self.camera_mode:
                fres = face_det.process(rgb)
                face_now = bool(fres.detections)
                if face_now and not self.face_present:
                    if self.chat_mode and (time.time() - self.last_greet) > 8:
                        self.last_greet = time.time()
                        self.speak("Здравствуйте, сэр.")
                self.face_present = face_now
                if face_now:
                    for d in fres.detections:
                        bb = d.location_data.relative_bounding_box
                        h, w, _ = frame.shape
                        x = int(bb.xmin * w); y = int(bb.ymin * h)
                        bw = int(bb.width * w); bh = int(bb.height * h)
                        cv2.rectangle(frame, (x, y), (x + bw, y + bh), (0, 200, 255), 2)

            # --- ЖЕСТЫ (щипок = зажать ЛКМ и тащить) ---
            if self.gesture_mode and PYAUTOGUI_OK:
                hres = hands.process(rgb)
                if hres.multi_hand_landmarks:
                    lm = hres.multi_hand_landmarks[0].landmark
                    thumb, index = lm[4], lm[8]
                    dist = math.hypot(thumb.x - index.x, thumb.y - index.y)
                    # рисуем точки большого и указательного пальцев
                    for idx in (4, 8):
                        px = int(lm[idx].x * frame.shape[1])
                        py = int(lm[idx].y * frame.shape[0])
                        cv2.circle(frame, (px, py), 8 if idx == 4 else 6, (0, 255, 200), -1)
                    sw, sh = pyautogui.size()
                    if dist < 0.06:   # щипок
                        mid_x = (thumb.x + index.x) / 2
                        mid_y = (thumb.y + index.y) / 2
                        # зеркальное отображение по X для естественного управления
                        mx = int((1.0 - mid_x) * sw)
                        my = int(mid_y * sh)
                        pyautogui.moveTo(mx, my)
                        if not self.mouse_down:
                            pyautogui.mouseDown()
                            self.mouse_down = True
                    else:
                        if self.mouse_down:
                            pyautogui.mouseUp()
                            self.mouse_down = False
                else:
                    if self.mouse_down:
                        pyautogui.mouseUp()
                        self.mouse_down = False

            if self.preview_visible:
                self.latest_frame = frame.copy()
            time.sleep(0.01)

        try:
            if cap is not None:
                cap.release()
        except Exception:
            pass

    # ==================================================================
    #  ГРАФИЧЕСКИЙ ИНТЕРФЕЙС (tkinter)
    # ==================================================================
    def call_in_gui(self, func, *args):
        """Безопасный вызов Tkinter-кода из других потоков."""
        if self.root:
            self.root.after(0, lambda: func(*args))

    def set_status(self, text):
        if self.root:
            self.root.after(0, lambda: self.status_label.config(text=text))

    def build_gui(self):
        self.root = tk.Tk()
        self.root.title("АГЕНТ — голосовой ассистент")
        self.root.geometry("920x600")
        self.root.configure(bg=DARK_BG)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.var_camera = tk.IntVar(value=0)
        self.var_gesture = tk.IntVar(value=0)
        self.var_chat = tk.IntVar(value=1)

        # --- Верхняя панель: заголовок, часы, дата, статус ---
        top = tk.Frame(self.root, bg=DARK_BG)
        top.pack(fill="x", padx=10, pady=8)

        tk.Label(top, text="◆  А Г Е Н Т  ◆", bg=DARK_BG, fg=NEON,
                 font=("Consolas", 20, "bold")).pack(side="top")

        self.clock_label = tk.Label(top, text="--:--:--", bg=DARK_BG, fg=NEON,
                                    font=("Consolas", 46, "bold"))
        self.clock_label.pack(side="top", pady=(2, 0))

        self.date_label = tk.Label(top, text="--.--.----", bg=DARK_BG, fg=NEON_DIM,
                                   font=("Consolas", 14))
        self.date_label.pack(side="top")

        self.status_label = tk.Label(top, text="Инициализация...", bg=DARK_BG,
                                     fg="#7fe0ff", font=("Consolas", 13, "italic"))
        self.status_label.pack(side="top", pady=(4, 0))

        # --- Основная область: слева управление, справа камера+калькулятор ---
        body = tk.Frame(self.root, bg=DARK_BG)
        body.pack(fill="both", expand=True, padx=10, pady=6)

        left = tk.Frame(body, bg=PANEL_BG, bd=1, relief="groove")
        left.pack(side="left", fill="y", padx=(0, 8), pady=4)

        right = tk.Frame(body, bg=DARK_BG)
        right.pack(side="right", fill="both", expand=True, pady=4)

        self._build_controls(left)
        self._build_right(right)

        # кнопка выхода
        tk.Button(self.root, text="⏻  ВЫХОД", command=self.on_close,
                  bg="#3a0d18", fg="#ff7a8a", activebackground="#5a1322",
                  font=("Consolas", 11), relief="raised").pack(side="bottom", pady=6)

    def _build_controls(self, parent):
        # --- Переключатели режимов ---
        tk.Label(parent, text="РЕЖИМЫ", bg=PANEL_BG, fg=NEON,
                 font=("Consolas", 12, "bold")).pack(anchor="w", padx=10, pady=(8, 2))

        def mk_toggle(text, var, cmd):
            cb = tk.Checkbutton(parent, text=text, variable=var, command=cmd,
                                bg=PANEL_BG, fg=NEON, selectcolor=PANEL_BG,
                                activebackground=PANEL_BG, activeforeground=NEON,
                                font=("Consolas", 11), anchor="w", relief="flat",
                                padx=8, pady=2)
            cb.pack(anchor="w", fill="x", padx=6)
            return cb

        mk_toggle("Камера (слежение за лицом)", self.var_camera, self._on_toggle_camera)
        mk_toggle("Управление жестами", self.var_gesture, self._on_toggle_gesture)
        mk_toggle("Режим разговора (ИИ)", self.var_chat, self._on_toggle_chat)

        # --- Панель быстрого запуска ---
        tk.Label(parent, text="БЫСТРЫЙ ЗАПУСК", bg=PANEL_BG, fg=NEON,
                 font=("Consolas", 12, "bold")).pack(anchor="w", padx=10, pady=(12, 2))

        qf = tk.Frame(parent, bg=PANEL_BG)
        qf.pack(anchor="w", padx=8, pady=2)

        quick = [
            ("YouTube", lambda: (self.open_site("https://youtube.com"), self.speak("Открываю YouTube, сэр."))),
            ("Калькулятор", lambda: (self.call_in_gui(self.show_calculator), self.speak("Калькулятор открыт, сэр."))),
            ("Проводник", lambda: (self.launch_program("explorer"), self.speak("Открываю проводник, сэр."))),
        ]
        for key in CUSTOM_BUTTONS:
            label = key.capitalize()
            quick.append((label, lambda k=key: (self.launch_program(k),
                                                self.speak(f"Запускаю {k}, сэр."))))

        for i, (label, cmd) in enumerate(quick):
            btn = tk.Button(qf, text=label, command=cmd, bg=BTN_BG, fg=NEON,
                            activebackground=BTN_ACTIVE, font=("Consolas", 11),
                            width=16, relief="raised")
            btn.grid(row=i // 2, column=i % 2, padx=4, pady=4, sticky="ew")

    def _build_right(self, parent):
        # --- Превью веб-камеры ---
        cam_frame = tk.Frame(parent, bg=PANEL_BG, bd=1, relief="groove")
        cam_frame.pack(fill="x", pady=(0, 6))

        tk.Label(cam_frame, text="КАМЕРА", bg=PANEL_BG, fg=NEON,
                 font=("Consolas", 11, "bold")).pack(anchor="w", padx=8, pady=(4, 2))

        self.preview_label = tk.Label(cam_frame, bg="#000000",
                                      text="Камера выключена" if CAMERA_OK else "Камера недоступна",
                                      fg=NEON_DIM, font=("Consolas", 11),
                                      width=40, height=15)
        self.preview_label.pack(padx=8, pady=4)

        tk.Button(cam_frame, text="Скрыть/Показать камеру",
                  command=self._toggle_preview, bg=BTN_BG, fg=NEON,
                  activebackground=BTN_ACTIVE, font=("Consolas", 10),
                  relief="raised").pack(padx=8, pady=(0, 6))

        # --- Встроенный компактный калькулятор ---
        self._build_calculator(parent)

    def _build_calculator(self, parent):
        calc_frame = tk.Frame(parent, bg=PANEL_BG, bd=1, relief="groove")
        calc_frame.pack(fill="both", expand=True, pady=(0, 6))

        tk.Label(calc_frame, text="КАЛЬКУЛЯТОР", bg=PANEL_BG, fg=NEON,
                 font=("Consolas", 11, "bold")).pack(anchor="w", padx=8, pady=(4, 2))

        self.calc_entry = tk.Entry(calc_frame, bg="#02101f", fg=NEON,
                                   font=("Consolas", 16), justify="right",
                                   bd=1, relief="sunken")
        self.calc_entry.pack(fill="x", padx=8, pady=4)
        self.calc_entry.insert(0, "0")

        grid = [
            ("7", "8", "9", "/"),
            ("4", "5", "6", "*"),
            ("1", "2", "3", "-"),
            ("0", ".", "=", "+"),
        ]
        bf = tk.Frame(calc_frame, bg=PANEL_BG)
        bf.pack(padx=8, pady=4)
        for r, row in enumerate(grid):
            for c, ch in enumerate(row):
                if ch == "=":
                    cmd = self.calc_eq
                else:
                    cmd = lambda x=ch: self.calc_press(x)
                btn = tk.Button(bf, text=ch, command=cmd, bg=BTN_BG, fg=NEON,
                                activebackground=BTN_ACTIVE, font=("Consolas", 14),
                                width=5, height=1, relief="raised")
                btn.grid(row=r, column=c, padx=3, pady=3)

        clr = tk.Button(bf, text="C", command=self.calc_clear, bg="#3a0d18",
                        fg="#ff7a8a", activebackground="#5a1322",
                        font=("Consolas", 14), width=5, height=1, relief="raised")
        clr.grid(row=4, column=0, columnspan=4, padx=3, pady=3, sticky="ew")

    # --- методы калькулятора ---
    def calc_press(self, ch):
        cur = self.calc_entry.get()
        if cur in ("0", "Ошибка"):
            cur = ""
        self.calc_entry.delete(0, tk.END)
        self.calc_entry.insert(0, cur + ch)

    def calc_eq(self):
        expr = self.calc_entry.get()
        if re.fullmatch(r"[0-9+\-*/%.() ]+", expr):
            try:
                res = eval(expr, {"__builtins__": {}}, {})
                self.calc_entry.delete(0, tk.END)
                self.calc_entry.insert(0, str(res))
                return
            except Exception:
                pass
        self.calc_entry.delete(0, tk.END)
        self.calc_entry.insert(0, "Ошибка")

    def calc_clear(self):
        self.calc_entry.delete(0, tk.END)
        self.calc_entry.insert(0, "0")

    # --- переключатели из GUI ---
    def _on_toggle_camera(self):
        self.camera_mode = bool(self.var_camera.get())

    def _on_toggle_gesture(self):
        self.gesture_mode = bool(self.var_gesture.get())
        if self.gesture_mode and CAMERA_OK:
            self.camera_mode = True
            self.var_camera.set(1)

    def _on_toggle_chat(self):
        self.chat_mode = bool(self.var_chat.get())

    # --- показать/спрятать превью ---
    def _toggle_preview(self):
        self.preview_visible = not self.preview_visible
        if not self.preview_visible:
            self.call_in_gui(lambda: self.preview_label.config(image="", text="Скрыто"))

    # --- показать/спрятать окно ---
    def show_window(self):
        try:
            self.root.deiconify()
            self.root.attributes('-topmost', True)
            self.root.lift()
            self.root.focus_force()
            self.root.after(1500, lambda: self.root.attributes('-topmost', False))
        except Exception:
            pass
        self.window_hidden = False

    def _do_hide(self):
        try:
            self.root.iconify()
        except Exception:
            pass

    def show_calculator(self):
        # поднимаем окно и фокусируем поле калькулятора
        try:
            self.root.deiconify()
            self.root.lift()
            self.calc_entry.focus_set()
        except Exception:
            pass

    # --- обновление часов и превью (в главном потоке Tk) ---
    def update_clock(self):
        now = datetime.datetime.now()
        self.clock_label.config(text=now.strftime("%H:%M:%S"))
        self.date_label.config(text=now.strftime("%d.%m.%Y"))
        self.root.after(1000, self.update_clock)

    def update_preview(self):
        if PIL_OK and self.preview_visible and self.latest_frame is not None:
            try:
                img = cv2.cvtColor(self.latest_frame, cv2.COLOR_BGR2RGB)
                img = cv2.resize(img, (320, 240))
                im = Image.fromarray(img)
                ph = ImageTk.PhotoImage(im)
                self.preview_label.config(image=ph, text="")
                self.preview_label.image = ph   # сохраняем ссылку
            except Exception:
                pass
        self.root.after(80, self.update_preview)

    # ------------------------------------------------------------------
    #  ЗАПУСК И ЗАВЕРШЕНИЕ
    # ------------------------------------------------------------------
    def run(self):
        # чёткость интерфейса на экранах с высоким DPI (Windows)
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

        for err in IMPORT_ERRORS:
            log("Не загружена библиотека: " + err)
        log("Агент запущен")
        self.build_gui()

        # поток синтеза речи
        self.tts_thread = threading.Thread(target=self.tts_worker, daemon=True)
        self.tts_thread.start()

        # загрузка локальной нейросети в фоне
        threading.Thread(target=self.load_local_model, daemon=True).start()

        # голосовой поток (команды / хлопок)
        self.voice_thread = threading.Thread(target=self.voice_loop, daemon=True)
        self.voice_thread.start()

        # поток камеры (если доступна)
        if CAMERA_OK:
            self.camera_thread = threading.Thread(target=self.camera_loop, daemon=True)
            self.camera_thread.start()

        # приветствие при запуске
        self.root.after(1500, lambda: self.speak(
            "Система Агент запущена. Я к вашим услугам, сэр."))

        self.update_clock()
        self.update_preview()
        self.root.mainloop()

    def on_close(self):
        self.running = False
        if self.audio:
            self.audio.stop()
        self.tts_queue.put(None)
        try:
            self.root.destroy()
        except Exception:
            pass


# ============================================================================
#  ТОЧКА ВХОДА
# ============================================================================
if __name__ == "__main__":
    # При запуске из скомпилированного .exe (PyInstaller) ресурсы (в т.ч. модели
    # mediapipe) извлекаются во временную папку sys._MEIPASS. Сборка с ключом
    # --collect-all mediapipe гарантирует, что файлы моделей попадут внутрь exe.
    if getattr(sys, 'frozen', False):
        os.environ.setdefault('MEDIAPIPE_RESOURCE_ROOT', sys._MEIPASS)

    Agent().run()
