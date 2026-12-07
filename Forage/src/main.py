import asyncio
import logging

import flet as ft

from alarm import ThresholdAlarm
from esp32_api import fetch_level


LOG_LEVEL = logging.INFO
logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("app").setLevel(LOG_LEVEL)
log = logging.getLogger(f"app.{__name__}")

BASE_DIAMETER = 260
POLL_INTERVAL_SECONDS = 5
DEFAULT_ENDPOINT = "http://192.168.4.1/niv"


def responsive_sizes(screen_width, screen_height):
    width = screen_width or 360
    height = screen_height or 640
    available_width = max(120, width - 32)
    available_height = max(120, height - 320)
    diameter = min(BASE_DIAMETER, available_width, available_height)
    return int(diameter), int(min(320, available_width))


async def main(page: ft.Page):
    page.title = "Forage"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = ft.Colors.BLUE_GREY_900
    page.scroll = ft.ScrollMode.AUTO
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.vertical_alignment = ft.MainAxisAlignment.CENTER

    gauge_diameter, field_width = responsive_sizes(page.width, page.height)
    scale = gauge_diameter / BASE_DIAMETER

    water = ft.Container(
        left=1,
        right=1,
        bottom=1,
        height=0,
        bgcolor=ft.Colors.LIGHT_BLUE_400,
        animate_size=ft.Animation(duration=1400, curve=ft.AnimationCurve.EASE_IN_OUT),
    )
    wave_back = ft.Container(
        left=-30 * scale,
        top=gauge_diameter,
        width=190 * scale,
        height=18 * scale,
        bgcolor=ft.Colors.LIGHT_BLUE_200,
        border_radius=ft.BorderRadius.all(20 * scale),
        animate_position=ft.Animation(duration=1700, curve=ft.AnimationCurve.EASE_IN_OUT),
        visible=False,
    )
    wave_front = ft.Container(
        left=50 * scale,
        top=gauge_diameter,
        width=180 * scale,
        height=14 * scale,
        bgcolor=ft.Colors.CYAN_300,
        border_radius=ft.BorderRadius.all(20 * scale),
        animate_position=ft.Animation(duration=2100, curve=ft.AnimationCurve.EASE_IN_OUT),
        visible=False,
    )
    value_text = ft.Text(
        "0 %", size=34 * scale, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_900
    )
    white_value_text = ft.Text(
        "0 %", size=34 * scale, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE
    )
    white_value_clip = ft.Container(
        left=0,
        right=0,
        top=gauge_diameter,
        bottom=0,
        alignment=ft.Alignment.CENTER,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        animate_position=ft.Animation(duration=1400, curve=ft.AnimationCurve.EASE_IN_OUT),
        visible=False,
        content=white_value_text,
    )
    current_level = 0
    alarm_lock = asyncio.Lock()
    full_alarm = ThresholdAlarm(
        threshold=85,
        asset="alarme_pleine.mp3",
        repetitions=13,
        when_below=False,
        play_lock=alarm_lock,
        interval_seconds=1,
    )
    empty_alarm = ThresholdAlarm(
        threshold=20,
        asset="alarme_vide.mp3",
        repetitions=5,
        when_below=True,
        play_lock=alarm_lock,
        interval_seconds=1,
    )

    status_text = ft.Text(
        "Connectez-vous au Wi-Fi de l’ESP32",
        size=14,
        width=field_width,
        text_align=ft.TextAlign.CENTER,
    )
    endpoint_field = ft.TextField(
        label="Adresse de l’ESP32",
        value=DEFAULT_ENDPOINT,
        width=field_width,
        keyboard_type=ft.KeyboardType.URL,
    )
    help_text = ft.Text(
        "Connectez-vous au point d’accès Wi-Fi de l’ESP32, puis lancez le suivi.",
        width=field_width,
        text_align=ft.TextAlign.CENTER,
    )
    poll_button = ft.Button(content="Démarrer le suivi")
    polling_task = None

    gauge = ft.Container(
        width=gauge_diameter,
        height=gauge_diameter,
        border_radius=ft.BorderRadius.all(gauge_diameter / 2),
        border=ft.Border.all(2, ft.Colors.BLUE_700),
        bgcolor=ft.Colors.LIGHT_BLUE_50,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.Stack(
            width=gauge_diameter,
            height=gauge_diameter,
            controls=[
                water,
                wave_back,
                wave_front,
                ft.Container(
                    left=0,
                    top=0,
                    right=0,
                    bottom=0,
                    alignment=ft.Alignment.CENTER,
                    content=value_text,
                ),
                white_value_clip,
            ],
        ),
    )

    def display_level(level: int):
        nonlocal current_level
        current_level = level
        full_alarm.observe_level(level)
        empty_alarm.observe_level(level)
        value_text.value = f"{level} %"
        white_value_text.value = f"{level} %"
        water_height = gauge_diameter * level / 100
        water.height = water_height
        white_value_clip.visible = level > 0
        white_value_clip.top = gauge_diameter - water_height
        if water_height > 0:
            white_value_clip.alignment = ft.Alignment(0, 1 - gauge_diameter / water_height)
        else:
            white_value_clip.alignment = ft.Alignment.CENTER
        wave_back.visible = level > 0
        wave_front.visible = level > 0

    async def float_water():
        phase = False
        while True:
            if current_level > 0:
                surface_top = gauge_diameter * (1 - current_level / 100)
                shift = 5 * scale if phase else -5 * scale
                wave_back.left = 18 * scale if phase else -32 * scale
                wave_back.top = max(0, surface_top - 9 * scale + shift)
                wave_front.left = -34 * scale if phase else 46 * scale
                wave_front.top = max(0, surface_top - 6 * scale - shift)
                page.update()
            phase = not phase
            await asyncio.sleep(1.7)

    async def poll_forever(url: str):
        while True:
            try:
                level = await fetch_level(url)
                display_level(level)
                status_text.value = "ESP32 connecté · actualisation toutes les 5 s"
            except Exception as exc:
                log.warning("Lecture de l’ESP32 impossible : %s", exc)
                status_text.value = f"Lecture impossible : {exc}"
            page.update()
            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    async def toggle_polling():
        nonlocal polling_task
        if polling_task is not None and not polling_task.done():
            polling_task.cancel()
            polling_task = None
            endpoint_field.disabled = False
            poll_button.content = "Démarrer le suivi"
            status_text.value = "Suivi arrêté"
            page.update()
            return

        url = (endpoint_field.value or "").strip()
        if not url.startswith(("http://", "https://")):
            status_text.value = "Adresse invalide : indiquez une URL http(s)."
            page.update()
            return

        endpoint_field.disabled = True
        poll_button.content = "Arrêter le suivi"
        status_text.value = "Connexion à l’ESP32…"
        page.update()
        log.info("Démarrage du suivi ESP32 sur %s", url)
        polling_task = asyncio.create_task(poll_forever(url))

    def resize_layout():
        nonlocal gauge_diameter, scale
        new_diameter, new_field_width = responsive_sizes(page.width, page.height)
        if new_diameter == gauge_diameter and new_field_width == endpoint_field.width:
            return

        gauge_diameter = new_diameter
        scale = gauge_diameter / BASE_DIAMETER
        gauge.width = gauge_diameter
        gauge.height = gauge_diameter
        gauge.border_radius = ft.BorderRadius.all(gauge_diameter / 2)
        gauge.content.width = gauge_diameter
        gauge.content.height = gauge_diameter
        endpoint_field.width = new_field_width
        status_text.width = new_field_width
        help_text.width = new_field_width
        value_text.size = 34 * scale
        white_value_text.size = 34 * scale
        wave_back.width = 190 * scale
        wave_back.height = 18 * scale
        wave_back.border_radius = ft.BorderRadius.all(20 * scale)
        wave_front.width = 180 * scale
        wave_front.height = 14 * scale
        wave_front.border_radius = ft.BorderRadius.all(20 * scale)
        display_level(current_level)
        page.update()

    poll_button.on_click = toggle_polling

    page.add(
        ft.Column(
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            controls=[
                ft.Text("Forage", size=30, weight=ft.FontWeight.BOLD),
                ft.Text("Niveau d’eau de la bonbonne", size=16),
                gauge,
                status_text,
                endpoint_field,
                help_text,
                poll_button,
            ],
        )
    )
    page.on_resize = resize_layout
    asyncio.create_task(float_water())


ft.run(main)
