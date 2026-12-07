"""
botyaraclick - main.py
Entry point.

Run:
    python main.py

Requirements:
    - Python 3.8+
    - pygame 2.0+

Author: dimasbotyara
License: MIT
"""

import os
import sys

# При запуске из исходников добавляем корень проекта в sys.path,
# не меняя рабочую директорию и не создавая файлы рядом со скриптом.
if not getattr(sys, "frozen", False):
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    if _SCRIPT_DIR not in sys.path:
        sys.path.insert(0, _SCRIPT_DIR)


def _run_self_check() -> int:
    """
    Быстрая проверка ресурсов, локализаций, шрифтов и папки конфигов ОС.
    Используется в CI для проверки собранных бинарников.
    """
    import pygame

    from config import APP_VERSION, FONTS_DIR, LOCALES_DIR, RESOURCE_DIR, get_config_dir
    from core.save_manager import SaveManager
    from data.themes import THEME_FONTS
    from locales.locale_manager import LocaleManager
    from ui.fonts import EMOJI_FONT_FILE, get_font

    pygame.init()
    try:
        # 1. Все шрифты тем + эмодзи присутствуют в ресурсах
        required_fonts = {"Montserrat-Regular.ttf", "Montserrat-Bold.ttf", EMOJI_FONT_FILE}
        for info in THEME_FONTS.values():
            required_fonts.add(info["regular"])
            required_fonts.add(info["bold"])

        missing_fonts = sorted(
            name for name in required_fonts
            if not os.path.isfile(os.path.join(FONTS_DIR, name))
        )
        if missing_fonts:
            print(f"CHECK FAILED: missing fonts in {FONTS_DIR}: {missing_fonts}")
            return 1

        # 2. Шрифт реально рендерит кириллицу и эмодзи
        surf = get_font(20).render("Привет 🚀 Hello", True, (255, 255, 255))
        if surf.get_width() <= 0 or surf.get_height() <= 0:
            print("CHECK FAILED: font render produced empty surface")
            return 1

        # 3. Локализации находятся и загружаются
        lm = LocaleManager()
        langs = sorted(code for code, _ in lm.get_available_languages())
        if "en" not in langs or "ru" not in langs:
            print(f"CHECK FAILED: expected en/ru locales in {LOCALES_DIR}, got {langs}")
            return 1
        for code in langs:
            if not lm.load_locale(code) or not lm.get("menu.play").strip():
                print(f"CHECK FAILED: failed to load locale '{code}'")
                return 1

        # 4. Конфиги и сохранения пишутся в папку конфигов ОС (не в RESOURCE_DIR)
        cfg_dir = get_config_dir()
        sm = SaveManager()
        sm.save_global()
        if not os.path.isfile(os.path.join(cfg_dir, "global.json")):
            print(f"CHECK FAILED: global.json was not written to {cfg_dir}")
            return 1

        print(
            f"CHECK OK: botyaraclick {APP_VERSION} | "
            f"resources={RESOURCE_DIR} | config={cfg_dir} | "
            f"fonts={len(required_fonts)} | locales={','.join(langs)}"
        )
        return 0
    finally:
        pygame.quit()


def main():
    """Main entry point."""
    try:
        import pygame
    except ImportError:
        print("=" * 50)
        print("ERROR: pygame is not installed!")
        print("Install it with: pip install -r requirements.txt")
        print("=" * 50)
        sys.exit(1)

    # Check pygame version
    try:
        pygame_version = tuple(int(x) for x in pygame.version.ver.split('.')[:2])
        if pygame_version < (2, 0):
            print(f"WARNING: pygame {pygame.version.ver} detected.")
            print("botyaraclick works best with pygame 2.0+")
            print("Update with: pip install --upgrade pygame")
    except (ValueError, AttributeError):
        pass

    from config import APP_VERSION, LOCALES_DIR, get_config_dir

    if "--version" in sys.argv:
        print(f"botyaraclick {APP_VERSION}")
        return

    if "--check" in sys.argv:
        sys.exit(_run_self_check())

    # Создаём только пользовательские директории в папке конфигов ОС
    config_dir = get_config_dir()
    saves_dir = os.path.join(config_dir, "saves")
    os.makedirs(saves_dir, exist_ok=True)

    # Check bundled locales (read-only)
    from locales.locale_manager import locale
    langs = [code for code, _ in locale.get_available_languages()]
    if not langs:
        print(f"ERROR: No language files found in {LOCALES_DIR}")
        print("Need at least lang_en.py or lang_ru.py")
        sys.exit(1)

    print(
        f"botyaraclick {APP_VERSION} starting... "
        f"({len(langs)} language(s): {', '.join(langs)}; config: {config_dir})"
    )

    # Run game
    game = None
    try:
        from game import Game
        game = Game()
        game.run()
    except KeyboardInterrupt:
        print("\nGame interrupted by user.")
    except Exception as e:
        print(f"\n{'=' * 50}")
        print(f"FATAL ERROR: {e}")
        print(f"{'=' * 50}")
        import traceback
        traceback.print_exc()

        # Try to save before crash
        try:
            if game and hasattr(game, 'save_manager'):
                if game.save_manager.save_data:
                    game.save_manager.save_current()
                game.save_manager.save_global()
                print("\nGame progress saved before crash.")
        except Exception:
            pass

        sys.exit(1)
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


if __name__ == "__main__":
    main()
